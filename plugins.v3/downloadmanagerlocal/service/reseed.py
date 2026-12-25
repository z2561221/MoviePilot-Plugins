"""辅助铺种后台任务、来源路由及分批执行。"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections import Counter
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from app.sdk.logging import logger
from sqlalchemy.exc import SQLAlchemyError
from transmission_rpc import TransmissionError

from ..adapter.auto_delete import binding_of
from ..adapter.moviepilot import (
    SiteDownloadError,
    check_site,
    export_qb_completed_torrent,
    get_downloader_services,
    list_site_dicts,
    pieces_hash_url,
    request_pieces_torrent,
)
from ..adapter.reseed import verify_data_files
from ..model.reseed_outcome import capture
from ..storage import reseed_history
from ..utils.config import is_iyuu_active
from ..utils.operation_errors import OPERATION_ERRORS
from ..utils.reseed_diagnostics import CAUSES, fields
from ..utils.torrent_adapter import normalize_torrent
from . import iyuu, pieces
from .iyuu_cache import failure_entry, forget_failure, remember_failure
from .notification_format import field
from .reseed_notification import notify_reseed_result
from .reseed_results import history_counts, page_results, project_row
from .reseed_state import task_lock as _lock

TASK_KEY = "reseed_task"
LIMITS_KEY = "reseed_site_limits"
REQUESTS_KEY = "reseed_requests"
PROGRESS_KEY = "reseed_scan_progress"
PAGE_SIZE = 100
QUERY_ATTEMPTS = 3
QUERY_RETRY_DELAYS = (6, 15)
ACTIVE = {"queued", "running", "cancelling"}
_STATE_WRITE_ERRORS = (OSError, RuntimeError, TypeError, ValueError, KeyError, SQLAlchemyError)


class _TorrentFileUnavailable(ValueError):
    """Transmission 查询暂未提供种子文件字段，不能缓存为 Pieces 失败。"""


def _load(plugin, key):
    """读取轻量状态，拒绝覆盖格式损坏的数据。"""
    value = plugin.get_data(key)
    failed = getattr(plugin, "_reseed_registration_failure", None)
    if value is None:
        return deepcopy(failed) if key == TASK_KEY and isinstance(failed, dict) else {}
    if not isinstance(value, dict):
        raise TypeError("辅种状态数据格式错误")
    if (key == TASK_KEY and isinstance(failed, dict) and value.get("status") == "queued"
            and value.get("task_id") == failed.get("task_id")):
        return deepcopy(failed)
    return value


def _request_snapshot(plugin, remembered):
    """按 request_id 对应任务读取当前或归档状态，避免返回登记时快照。"""
    task_id = remembered.get("task_id")
    current = _load(plugin, TASK_KEY)
    if current.get("task_id") == task_id:
        return status(plugin)
    archived = next((item for item in reseed_history.index(plugin)
                     if item.get("task_id") == task_id), None)
    if archived is not None:
        if archived.get("result_count"):
            counts, causes = history_counts(plugin, archived, True, {})
            archived.update(counts, cause_counts=causes)
        return deepcopy(archived)
    stale = deepcopy(remembered)
    stale.update(status="expired", phase="记录已失效", message="任务已超出历史保留范围，请重新运行")
    return stale


def _mark_registration_failed(plugin, task, message):
    """登记阶段失败时立即落失败态，阻断僵尸 queued 任务。"""
    task.update(status="failed", phase="登记失败", message=message, updated_at=time.time())
    plugin._reseed_registration_failure = deepcopy(task)
    try:
        plugin.save_data(TASK_KEY, task)
    except _STATE_WRITE_ERRORS as error:
        logger.error(f"辅种：登记失败态保存失败（{type(error).__name__}）")
        delete = getattr(plugin, "del_data", None)
        if callable(delete):
            try:
                persisted = plugin.get_data(TASK_KEY)
                if (isinstance(persisted, dict) and persisted.get("task_id") == task.get("task_id")
                        and persisted.get("status") == "queued"):
                    delete(TASK_KEY)
            except _STATE_WRITE_ERRORS as cleanup_error:
                logger.error(f"辅种：失败任务清理未完成（{type(cleanup_error).__name__}）")
    return task


def start(plugin, request_id="", preview=False, *,
          addition_limit=None, source_limit=None):
    """登记任务并立即返回编号，调度和手动操作共用此入口。"""
    from app.sdk.scheduler import add_plugin_once_job

    if not getattr(plugin, "_enabled", False):
        raise ValueError("请先启用下载中心")
    if not getattr(plugin, "_iyuu_token", ""):
        raise ValueError("请填写 IYUU Token")
    if not is_iyuu_active(plugin):
        raise ValueError("请启用 IYUU 并选择辅种下载器")
    mode = "auto" if getattr(plugin, "_pieces_site_keys", "").strip() else "iyuu"
    configured_limit = int(getattr(plugin, "_reseed_max_additions", 20))
    addition_limit = min(configured_limit, int(addition_limit or configured_limit))
    source_limit = int(source_limit or 0)
    if addition_limit < 1 or source_limit < 0:
        raise ValueError("任务数量限制无效")
    request_id = request_id or uuid4().hex
    with _lock(plugin):
        event = getattr(plugin, "_event", None)
        if not is_iyuu_active(plugin) or (event is not None and event.is_set()):
            raise ValueError("IYUU 辅种已停止或配置发生变化")
        remembered = _load(plugin, REQUESTS_KEY)
        previous = remembered.get(request_id)
        if previous:
            if (previous["mode"], previous["preview"], previous.get("addition_limit", configured_limit),
                    previous.get("source_limit", 0)) != (mode, preview, addition_limit, source_limit):
                raise ValueError("请求标识已用于另一项任务")
            return _request_snapshot(plugin, previous)
        current = _load(plugin, TASK_KEY)
        if current.get("status") in ACTIVE or getattr(plugin, "_reseed_worker", None) is not None:
            return status(plugin)
        archived_current = current if current.get("task_id") else None
        if current.get("task_id"):
            previous_rows = _result_rows(plugin, current)
            reseed_history.archive(plugin, current, previous_rows)
        task_id = uuid4().hex
        task = {"task_id": task_id, "mode": mode, "preview": preview, "status": "queued",
                "phase": "等待执行", "scanned": 0, "matched": 0, "added": 0,
                "failed": 0, "pending": 0, "skipped": 0, "result_count": 0, "message": "任务已提交",
                "submission_count": 0, "addition_limit": addition_limit, "source_limit": source_limit,
                "created_at": time.time(), "updated_at": time.time()}
        plugin._reseed_cancel = threading.Event()
        remembered[request_id] = dict(task)
        accepted = False
        try:
            plugin.save_data(TASK_KEY, task)
            plugin._reseed_registration_failure = None
            if archived_current:
                reseed_history.clear_active_pages(plugin, archived_current)
            plugin.save_data(REQUESTS_KEY, dict(list(remembered.items())[-20:]))
        except _STATE_WRITE_ERRORS as error:
            _mark_registration_failed(plugin, task, "请求登记保存失败，请重试")
            logger.error(f"辅种：请求登记保存失败（{type(error).__name__}）")
        else:
            try:
                accepted = add_plugin_once_job(
                    plugin.__class__.__name__, "auxiliary_reseed", plugin._run_reseed_task,
                    "IYUU 辅种", delay_seconds=0, func_kwargs={"task_id": task_id},
                )
            except _STATE_WRITE_ERRORS as error:
                logger.warning(f"辅种：后台调度器登记异常（{type(error).__name__}）")
                accepted = False
        if not accepted:
            if task["status"] == "queued":
                _mark_registration_failed(plugin, task, "后台调度器未接受任务")
            remembered[request_id] = dict(task)
            try:
                plugin.save_data(REQUESTS_KEY, dict(list(remembered.items())[-20:]))
            except _STATE_WRITE_ERRORS as error:
                logger.warning(f"辅种：失败任务台账更新未完成（{type(error).__name__}）")
    if not accepted:
        _notify_task(plugin, task)
    return task


def status(plugin):
    """读取持久化进度，状态轮询不请求站点或下载器。"""
    with _lock(plugin):
        task = deepcopy(_load(plugin, TASK_KEY))
        if task.get("result_count"):
            _, _, counts, causes, _, _ = page_results(plugin, task, False, 0, 0, "all",
                                                _load(plugin, "reseed_verification"))
            task.update(counts, cause_counts=causes)
    return task or {"status": "idle", "phase": "尚未运行"}


def history(plugin, offset=0, limit=20):
    """先截取摘要页，结果结算不占用任务锁。"""
    with _lock(plugin):
        current = deepcopy(_load(plugin, TASK_KEY))
        items = reseed_history.index(plugin)
        if current.get("task_id"):
            items = [current, *[item for item in items if item["task_id"] != current["task_id"]]]
        total = len(items)
        items = items[offset:offset + limit]
        verifications = (deepcopy(_load(plugin, "reseed_verification"))
                         if any(item["task_id"] == current.get("task_id") for item in items) else {})
    for item in items:
        if item.get("result_count"):
            archived = item["task_id"] != current.get("task_id")
            counts, causes = history_counts(plugin, item, archived, {} if archived else verifications)
            item.update(counts, cause_counts=causes)
        item.setdefault("cause_counts", {})
        item.setdefault("filter_summary", {})
        for key in ("phase", "message"):
            item[key] = reseed_history.safe_text(item.get(key, ""))
    return {"items": items, "total": total,
            "retention_days": reseed_history.RETENTION_DAYS, "max_runs": reseed_history.MAX_RUNS}


def _result_rows(plugin, task, archived=False):
    """脱敏旧数据，合并原轮次的后续回执，不猜测旧布尔结果。"""
    rows = reseed_history.rows(plugin, task, archived)
    receipts = reseed_history.receipts(plugin, task["task_id"])
    verifications = {} if archived else _load(plugin, "reseed_verification")
    return [project_row(row, task, receipts, verifications, position) for position, row in enumerate(rows)]


def results(plugin, task_id, offset=0, limit=100, state="all", cause="all", *,
            site="", keyword="", reason="", order="asc", reason_label="", retry_tier=""):
    """先按整个轮次筛选，再分页；不请求站点或下载器。"""
    if state not in {"all", "important", "added", "failed", "pending", "skipped"}:
        raise ValueError("辅种结果筛选无效")
    if cause not in {*CAUSES, "all", "actionable"}:
        raise ValueError("辅种归因筛选无效")
    if order not in {"asc", "desc"} or max(len(site), len(reason), len(keyword), len(reason_label), len(retry_tier)) > 500:
        raise ValueError("辅种记录筛选条件无效")
    with _lock(plugin):
        current = deepcopy(_load(plugin, TASK_KEY))
        archived = current.get("task_id") != task_id
        task = next((item for item in reseed_history.index(plugin) if item["task_id"] == task_id), None) if archived else current
        if not task:
            raise ValueError("辅种轮次不存在或已超出保留范围，请刷新")
        offset, limit = max(0, int(offset)), min(PAGE_SIZE, max(1, int(limit)))
        verifications = {} if archived else _load(plugin, "reseed_verification")
        facets = {}
        selected, total, counts, causes, sites, reasons = page_results(
            plugin, task, archived, offset, limit, state, verifications, cause,
            site=site, keyword=keyword, reason=reason, order=order,
            reason_label=reason_label, retry_tier=retry_tier, facets=facets,
        )
        for key in ("phase", "message"):
            task[key] = reseed_history.safe_text(task.get(key, ""))
        task.update(counts, cause_counts=causes)
        return {"task_id": task_id, "items": selected, "total": total,
                "sites": sites, "reason_groups": reasons, **facets,
                "task": task, "counts": counts, "cause_counts": causes,
                "filter_summary": task.get("filter_summary", {})}


def stop(plugin, task_id=None):
    """取消待执行调度并停止当前任务后续请求与写入。"""
    from app.sdk.scheduler import remove_plugin_once_job

    with _lock(plugin):
        task = _load(plugin, TASK_KEY)
        if task_id and task.get("task_id") != task_id:
            raise ValueError("任务已更新，请刷新后再停止")
        cancel = getattr(plugin, "_reseed_cancel", None)
        if cancel is not None:
            cancel.set()
        if task.get("status") in ACTIVE:
            try:
                remove_plugin_once_job(plugin.__class__.__name__, "auxiliary_reseed")
            except RuntimeError:
                logger.warning("辅种：宿主调度器未初始化，已设置任务停止信号")
        if task.get("status") in ACTIVE:
            task.update(status="cancelled" if task["status"] == "queued" else "cancelling", message="已请求停止")
            plugin.save_data(TASK_KEY, task)
        return task or {"status": "idle"}


def _restore_unflushed_results(plugin, task):
    """在归档前补回中断时尚在内存页中的提交；后续验证回执仍按同一身份投影。"""
    task_id = task.get("task_id")
    if not task_id:
        return
    receipts = reseed_history.receipts(plugin, task_id)
    pending = [item for item in iyuu._load_iyuu_pending(plugin).values()
               if isinstance(item, dict) and item.get("reseed_task_id") == task_id]
    identities = dict.fromkeys(receipts)
    for item in pending:
        identities[f"{item['downloader']}::{item['expected_hash']}"] = item
    if not identities:
        return
    rows = reseed_history.rows(plugin, task)
    for row in rows:
        if row.get("state") not in {"failed", "skipped"}:
            identities.pop(f"{row.get('downloader')}::{row.get('target_hash')}", None)
    first = len(rows)
    for identity, item in identities.items():
        downloader, _, target = identity.rpartition("::")
        if not downloader or not target:
            continue
        rows.append({"state": "pending", "message": "提交时任务中断，等待回查", "downloader": downloader,
                     "target_hash": target, "source_hash": (item or {}).get("source_hash", ""),
                     "stage": "submission", "reason_code": "submission_unknown", "result_id": uuid4().hex})
    if first == len(rows):
        return
    for offset in range(first // PAGE_SIZE * PAGE_SIZE, len(rows), PAGE_SIZE):
        plugin.save_data(f"reseed_result_{offset // PAGE_SIZE}", {"task_id": task_id, "items": rows[offset:offset + PAGE_SIZE]})
    task["result_count"] = len(rows)
    plugin._reseed_result_index = None


def recover(plugin):
    """重载后标记中断任务，保留已提交目标的公共待办记录。"""
    with _lock(plugin):
        task = _load(plugin, TASK_KEY)
        if task.get("status") in ACTIVE:
            _restore_unflushed_results(plugin, task)
            task.update(status="interrupted", phase="已中断", message="插件已重载，可重新运行并核对已添加任务")
            plugin.save_data(TASK_KEY, task)


class ReseedRun:
    """保存单次运行快照及有限结果缓冲。"""

    def __init__(self, plugin, task):
        """捕获任务、停止代次及当前实例取消事件。"""
        self.plugin = plugin
        self.task = task
        self.generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
        self.cancel = plugin._reseed_cancel
        self.buffer = []
        self.page = 0
        self.counts = {}
        self.failure_reasons = {}
        self.retry_counts = Counter()
        self.added_sites = {}
        self.providers = set()
        self.seen = {}
        self.filtered_sites = {}
        self.task.setdefault("cause_counts", {})
        self.task.setdefault("filter_summary", {})
        self.existing_targets = {}
        self.iyuu_site_directory = None
        self.metadata = _load(plugin, "reseed_metadata_cache")
        self.empty_matches = {key: expiry for key, expiry in _load(plugin, "reseed_empty_matches").items()
                              if isinstance(expiry, (int, float)) and expiry > time.time()}

    def stopped(self):
        """每个外部回包和写入阶段再次检查任务是否仍有效。"""
        return self.cancel.is_set() or iyuu._transfer_stopped(self.plugin, self.generation)

    def limit_reached(self):
        """未知提交也占用本轮名额，防止回执或后处理失败后超过上限。"""
        return not self.task["preview"] and self.task.get("submission_count", 0) >= self.task["addition_limit"]

    def save(self, phase=None):
        """按当前任务身份写回轻量进度。"""
        with _lock(self.plugin):
            current = _load(self.plugin, TASK_KEY)
            if current.get("task_id") != self.task["task_id"] or current.get("status") == "interrupted":
                return
            if current.get("status") == "cancelling" and self.task.get("status") not in {"cancelled", "failed"}:
                self.task["status"] = "cancelling"
            if phase:
                self.task["phase"] = phase
            self.task["updated_at"] = time.time()
            self.plugin.save_data(TASK_KEY, self.task)

    def record(self, state, message, source=None, site=None, target_hash="", downloader="", *,
               stage="", reason_code="", provider="iyuu", defer_flush=False, **diagnostics):
        """缓冲脱敏结果，完整页落盘并更新进度。"""
        self.task[state] = self.task.get(state, 0) + 1
        message = reseed_history.safe_text(message)
        site_name = reseed_history.safe_text((site or {}).get("name", ""))
        self.providers.add(provider)
        if state == "failed":
            reason = field(message, 140) or "原因未知"
            label = f"{field(site_name, 30)}：{reason}" if site_name else reason
            if label in self.failure_reasons or len(self.failure_reasons) < 5:
                self.failure_reasons[label] = self.failure_reasons.get(label, 0) + 1
        if state == "added" and site_name:
            self.added_sites[site_name] = self.added_sites.get(site_name, 0) + 1
        row = {"state": state, "message": message,
                            "source_hash": (source or {}).get("hash", ""),
                            "site": site_name, "target_hash": target_hash,
                            "downloader": reseed_history.safe_text(downloader), "source_name": reseed_history.safe_text((source or {}).get("source_name", "")),
                            "source_downloader": reseed_history.safe_text((source or {}).get("source_downloader", "")),
                            "recorded_at": time.time(), "stage": stage or self.task.get("phase", ""),
                            "reason_code": reason_code, "provider": provider,
                            "result_id": uuid4().hex, **diagnostics}
        row.update(fields(row))
        row["action_hint"] = reseed_history.safe_text(row["action_hint"])
        self.buffer.append(row)
        category = row["cause_category"]
        self.task["cause_counts"][category] = self.task["cause_counts"].get(category, 0) + 1
        if len(self.buffer) == PAGE_SIZE and not defer_flush:
            self.flush()
        return row

    def filtered(self, kind, site_key=None):
        """前置过滤只累计安全计数，不记录未配置站点 URL。"""
        summary = self.task["filter_summary"]
        summary[kind + "_items"] = summary.get(kind + "_items", 0) + 1
        if site_key is not None:
            self.filtered_sites.setdefault(kind, set()).add(str(site_key))
            summary[kind + "_sites"] = len(self.filtered_sites[kind])

    def flush(self):
        """把当前页持久化，状态读取只返回已落盘的记录数。"""
        with _lock(self.plugin):
            current = _load(self.plugin, TASK_KEY)
            if current.get("task_id") != self.task["task_id"] or current.get("status") == "interrupted":
                return
            if self.buffer:
                self.plugin.save_data(f"reseed_result_{self.page}", {"task_id": self.task["task_id"], "items": self.buffer})
                self.task["result_count"] = self.page * PAGE_SIZE + len(self.buffer)
                if len(self.buffer) == PAGE_SIZE:
                    self.retry_counts.update(row["retry_state"] for row in self.buffer if row.get("retry_state"))
                    self.page += 1
                    self.buffer = []
            self.save()

    def pieces_failure(self, message, source=None, site=None, **diagnostics):
        """仅将正式 Pieces 查询或候选处理的明确失败计入独立统计。"""
        cause = fields({"message": message, **diagnostics})["cause_category"]
        if cause != "not_applicable" and not self.task["preview"] and not self.stopped():
            pieces.count_result(self.plugin, success=False)
        return self.record("skipped" if cause == "not_applicable" else "failed", message,
                           source, site, provider="pieces", defer_flush=True, **diagnostics)

    def wait_budget(self, key, interval):
        """在请求前保存下次允许时间，重载与手动运行共享限额。"""
        limits = _load(self.plugin, LIMITS_KEY)
        delay = max(0, float(limits.get(key, 0)) - time.time())
        if delay > max(interval, 30):
            return False
        if self.cancel.wait(delay) or self.stopped():
            return False
        limits[key] = time.time() + interval
        self.plugin.save_data(LIMITS_KEY, limits)
        return True

    def cooldown(self, key, seconds):
        """保存站点冷却期，失败不会被记录成空命中。"""
        limits = _load(self.plugin, LIMITS_KEY)
        limits[key] = max(float(limits.get(key, 0)), time.time() + seconds)
        self.plugin.save_data(LIMITS_KEY, limits)


def _notify_task(plugin, task, execution=None):
    """从本轮跨页计数构造摘要，不为通知回读全部历史结果。"""
    details = ()
    retry_counts = Counter()
    source = "IYUU / Pieces" if task.get("mode") == "auto" else "IYUU"
    if execution is not None:
        retry_counts.update(execution.retry_counts)
        retry_counts.update(row["retry_state"] for row in execution.buffer if row.get("retry_state"))
        source = " / ".join(name for key, name in (("iyuu", "IYUU"), ("pieces", "Pieces"))
                            if key in execution.providers) or source
        groups = execution.failure_reasons or execution.added_sites
        details = tuple(f"{field(reason, 160)} × {count}" for reason, count in list(groups.items())[:5])
        hidden = task["failed"] - sum(execution.failure_reasons.values())
        if hidden > 0:
            details += (f"另有 {hidden} 条失败记录未展开",)
    if not details and task["status"] == "failed":
        details = (reseed_history.safe_text(task.get("message", "")),)
    notify_reseed_result(plugin, status=task["status"], added=task["added"], failed=task["failed"],
                         skipped=task["skipped"], source=source, details=details, scanned=task.get('scanned'),
                         pending=task.get("pending", 0), cause_counts=task.get("cause_counts", {}),
                         matched=task.get("matched"), retry_counts=retry_counts,
                         scan_pending=bool(task.get("scan_pending")), addition_limit=task.get("addition_limit"),
                         submission_count=task.get("submission_count", 0))


def run(plugin, task_id):
    """由宿主后台调度执行整轮任务，页面请求只负责登记。"""
    execution = None
    worker = threading.current_thread()
    with _lock(plugin):
        task = _load(plugin, TASK_KEY)
        if task.get("task_id") != task_id or task.get("status") != "queued":
            return
        plugin._reseed_worker = worker
        task.update(status="running", phase="扫描下载器", message="正在运行")
    try:
        with _lock(plugin):
            execution = ReseedRun(plugin, task)
            plugin._reseed_execution = execution
            execution.save()
        _run_sources(execution)
        task.update(status="cancelled" if execution.stopped() else "completed",
                    phase="已停止" if execution.stopped() else "本轮完成",
                    message="已添加任务由校验队列继续处理" if task["added"] else "本轮任务结束")
        if (task["failed"] or task.get("pending")) and task["status"] == "completed":
            task["status"] = "partial"
        if task.get("scan_pending") and not execution.stopped():
            task.update(phase="本轮结束，扫描未完成", message="已保留扫描断点，下轮继续未完成批次")
    except OPERATION_ERRORS as error:
        message = str(error) if isinstance(error, ValueError) else f"任务执行失败（{type(error).__name__}）"
        message = reseed_history.safe_text(message)
        if execution is not None:
            execution.record("failed", message, stage="run", reason_code="run_failed")
        task.update(status="failed", phase="运行失败", message=message)
        logger.error(f"辅种：{message}")
    finally:
        try:
            if execution is not None:
                execution.flush()
                if not execution.stopped():
                    plugin.save_data("reseed_metadata_cache", execution.metadata)
                    plugin.save_data("reseed_empty_matches", dict(list(execution.empty_matches.items())[-10000:]))
            else:
                with _lock(plugin):
                    current = _load(plugin, TASK_KEY)
                    if current.get("task_id") == task_id and current.get("status") != "interrupted":
                        plugin.save_data(TASK_KEY, task)
            current = _load(plugin, TASK_KEY)
            if current.get("task_id") == task_id and current.get("status") == task["status"]:
                _notify_task(plugin, task, execution)
        finally:
            with _lock(plugin):
                if getattr(plugin, "_reseed_worker", None) is worker:
                    plugin._reseed_worker = None
                    plugin._reseed_execution = None


def _completed_sources(service):
    """读取完整任务列表并保留已暂停但数据完整的来源。"""
    if service.type == "transmission":
        fields_requested = getattr(service.instance, "_trarg", None)
        if isinstance(fields_requested, (list, tuple)) and "torrentFile" not in fields_requested:
            service.instance._trarg = [*fields_requested, "torrentFile"]
    rows, error = service.instance.get_torrents()
    if error or rows is None:
        raise ValueError("读取下载器任务失败")
    return [row for row in rows if iyuu.complete_source(row, service.type)]


def _scan_progress(execution, services, sites):
    """按配置与下载器绑定隔离断点，预览和小范围试验不推进正式扫描。"""
    if execution.task["preview"] or execution.task.get("source_limit"):
        return None
    plugin = execution.plugin
    fields = ("iyuu_token", "iyuu_sites", "iyuu_auto_downloader", "iyuu_nolabels",
              "iyuu_nopaths", "iyuu_size", "pieces_site_keys", "pieces_torrent_paths")
    context = {name: getattr(plugin, "_" + name, None) for name in fields}
    context["services"] = [(service.name, binding_of(service)) for service in services]
    target_name = getattr(plugin, "_iyuu_auto_downloader", "")
    target = plugin.service_info(target_name) if target_name else None
    context["target"] = binding_of(target) if target else None
    context["sites"] = [(site["id"], site["url"]) for site in sites]
    signature = hashlib.sha256(json.dumps(context, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    progress = _load(plugin, PROGRESS_KEY)
    if progress.get("context") != signature:
        progress = {"context": signature, "services": {}}
    if not isinstance(progress.get("services"), dict):
        raise ValueError("辅种扫描断点格式错误")  # noqa: TRY004 持久数据损坏属于可展示的业务错误。
    return progress


def _save_scan_progress(execution, progress, name, after="", done=False):
    """仅在当前任务仍有效时保存已处理批次，未完成批次保持可重查。"""
    if progress is None:
        return
    with _lock(execution.plugin):
        current = _load(execution.plugin, TASK_KEY)
        if execution.stopped() or current.get("task_id") != execution.task["task_id"]:
            return
        progress["services"][name] = {"after": after, "done": done}
        execution.plugin.save_data(PROGRESS_KEY, progress)
        execution.task["scan_pending"] = True


def _run_sources(execution):
    """自动枚举全部合格下载器，按百颗来源批次查询。"""
    plugin = execution.plugin
    task = execution.task
    sites = pieces.parse_site_keys(plugin._pieces_site_keys, list_site_dicts()) if task["mode"] != "iyuu" else []
    services = get_downloader_services(name_filters=plugin._iyuu_downloaders or None) or {}
    if not services:
        raise ValueError("没有可用的辅种下载器")
    services = sorted(services.values(), key=lambda service: service.name)
    progress = _scan_progress(execution, services, sites)
    if progress and progress["services"]:
        task["scan_pending"] = True
    try:
        iyuu._reset_iyuu_run_counters(plugin)
        if not task["preview"]:
            iyuu._prepare_iyuu_caches(plugin, execution.generation)
            iyuu._resume_iyuu_postprocess(plugin, execution.generation)
        from ..iyuu_helper import IyuuHelper

        budget_key = "iyuu_" + hashlib.sha256(plugin._iyuu_token.encode()).hexdigest()
        if float(_load(plugin, LIMITS_KEY).get(budget_key, 0)) > time.time():
            execution.record("skipped", "IYUU 正在冷却，本轮等待")
            return
        plugin.iyuu_helper = plugin.iyuu_helper or IyuuHelper(plugin._iyuu_token)
        if isinstance(plugin.iyuu_helper, IyuuHelper):
            plugin.iyuu_helper.refresh_sites()
        ready, _ = plugin.iyuu_helper.ensure_ready()
        if not ready:
            execution.cooldown(budget_key, max(60, getattr(plugin.iyuu_helper, "retry_after", 300) or 300))
            raise ValueError("IYUU 预检失败，请检查 Token、绑定站点或冷却状态")
        for service in services:
            if execution.stopped() or execution.limit_reached():
                return
            cursor = progress["services"].get(service.name, {}) if progress else {}
            if not isinstance(cursor, dict) or not isinstance(cursor.get("after", ""), str):
                raise ValueError("辅种扫描断点格式错误")  # noqa: TRY004 保持持久数据校验的业务错误语义。
            if cursor.get("done"):
                task["resumed"] = True
                continue
            try:
                inactive = service.instance.is_inactive()
            except (OSError, RuntimeError, TypeError, ValueError, AttributeError, TransmissionError) as error:
                execution.record("failed", "下载器状态检查失败", stage="scan", reason_code="downloader_status_failed")
                logger.warning(f"辅种：下载器状态检查异常（{type(error).__name__}）")
                continue
            if inactive:
                execution.record("failed", f"下载器 {service.name} 未连接")
                continue
            execution.save(f"扫描 {service.name}")
            try:
                torrents = _completed_sources(service)
                sources = iyuu._iyuu_candidates(plugin, service, torrents, execution.generation,
                                                ignore_caches=task["mode"] != "iyuu") or []
                sources.sort(key=lambda source: source["hash"])
                if cursor.get("after"):
                    sources = [source for source in sources if source["hash"] > cursor["after"]]
                    execution.task["resumed"] = True
                source_rows = {plugin.get_hash(row, service.type): row for row in torrents}
                execution.existing_targets[service.name] = set(source_rows)
            except OPERATION_ERRORS:
                execution.record("failed", f"读取下载器 {service.name} 失败")
                continue
            _save_scan_progress(execution, progress, service.name, cursor.get("after", ""))
            for offset in range(0, len(sources), PAGE_SIZE):
                if execution.stopped() or execution.limit_reached():
                    return
                chunk = sources[offset:offset + PAGE_SIZE]
                if task.get("source_limit"):
                    remaining = task["source_limit"] - task["scanned"]
                    if remaining <= 0:
                        return
                    chunk = chunk[:remaining]
                task["scanned"] += len(chunk)
                matched_sites = {}
                if not _query_iyuu(execution, service, chunk, matched_sites):
                    return
                if sites:
                    _query_pieces(execution, service, chunk, source_rows, sites, matched_sites)
                execution.flush()
                if execution.stopped() or execution.limit_reached():
                    return
                _save_scan_progress(execution, progress, service.name, chunk[-1]["hash"])
            _save_scan_progress(execution, progress, service.name, done=True)
        if (progress is not None and not execution.stopped()
                and all(progress["services"].get(service.name, {}).get("done") for service in services)):
            with _lock(plugin):
                if not execution.stopped() and _load(plugin, TASK_KEY).get("task_id") == task["task_id"]:
                    plugin.save_data(PROGRESS_KEY, {})
                    task["scan_pending"] = False
    finally:
        if not task["preview"]:
            if not execution.stopped():
                iyuu._save_batch_caches(plugin, execution.generation)
            iyuu._flush_iyuu_stats(plugin)


def _query_iyuu(execution, service, sources, matched_sites):
    """只对成功的 IYUU 响应补缺，错误保留为本轮失败。"""
    plugin = execution.plugin
    key = "iyuu_" + hashlib.sha256(plugin._iyuu_token.encode()).hexdigest()
    if not execution.wait_budget(key, 6):
        execution.record("skipped", "IYUU 正在冷却")
        return False
    execution.save("查询 IYUU")

    def accept(seed, source, source_service, site):
        """统一记录 IYUU 候选并尊重本轮新增限额。"""
        execution.task["matched"] += 1
        if execution.task["preview"]:
            execution.record("skipped", "IYUU 命中，预览未添加", source, site, seed["info_hash"])
            return
        source = {**source, "source_downloader": source_service.name}
        if not _allow_candidate(execution, site, seed.get("torrent_id"), source):
            return
        try:
            target_name = getattr(plugin, "_iyuu_auto_downloader", "") or source_service.name
            if seed["info_hash"] in execution.existing_targets.get(target_name, set()):
                row = execution.record("skipped", "目标任务已存在", source, site, seed["info_hash"],
                                       reason_code="already_exists")
                execution.filtered("already_present")
                _remember_candidate(execution, site, seed.get("torrent_id"), source, row)
                return
            target, target_path = _target_service(plugin, source_service, source)
            if target_path != source["save_path"]:
                raise ValueError("IYUU 跨下载器路径不同，等待路径映射适配")
            download_options = {}
            if iyuu.is_hddolby_iyuu_site(site):
                site_budget = f"iyuu_hddolby:{site['id']}"
                download_options = {
                    "source_name": source.get("source_name", ""),
                    "wait_for_hddolby": lambda: execution.wait_budget(site_budget, 1),
                    "cooldown_hddolby": lambda seconds: execution.cooldown(site_budget, seconds),
                }
            with capture() as outcome:
                accepted = iyuu.iyuu_download_torrent(
                    plugin, seed, target, target_path, source.get("category"), source["hash"], site,
                    execution.generation, source_service, source["source_added_at"], source["source_binding"],
                    **download_options,
                )
            row = _record_submission(execution, accepted, outcome, source, site, seed["info_hash"], target.name)
            _remember_candidate(execution, site, seed.get("torrent_id"), source, row)
            if accepted:
                execution.counts[str(site["id"])] = execution.counts.get(str(site["id"]), 0) + 1
        except OPERATION_ERRORS as error:
            message = str(error) if isinstance(error, ValueError) else "IYUU 候选添加失败"
            execution.record("failed", message, source, site, seed["info_hash"],
                             getattr(plugin, "_iyuu_auto_downloader", "") or source_service.name,
                             stage="prepare", reason_code="candidate_failed", cause_category="configuration",
                             action_hint="核对目标下载器任务与路径映射")

    for attempt in range(QUERY_ATTEMPTS):
        error = iyuu.iyuu_seed_torrents(plugin, sources, service, execution.generation,
                                      matched_sites=matched_sites, candidate_handler=accept)
        if execution.stopped():
            return False
        if not error:
            return True
        limited = any(word in error.lower() for word in ("429", "限流", "频率", "too many requests"))
        transient = (iyuu._is_iyuu_transient_error(error)
                     or bool(re.search(r"(?:HTTP|状态码[:：]?)\s*(?:408|5\d\d)\b", error, re.IGNORECASE))
                     or error == "IYUU 响应格式无效")
        if limited or iyuu._is_iyuu_config_error(error) or not transient or attempt + 1 == QUERY_ATTEMPTS:
            execution.cooldown(key, max(60, int(getattr(plugin.iyuu_helper, "retry_after", 300) or 300)))
            message = ("IYUU 查询失败，本轮停止补查" if execution.task["preview"] or execution.task.get("source_limit")
                       else "IYUU 查询失败，保留断点等待下轮续扫")
            execution.record("failed", message)
            return False
        delay = QUERY_RETRY_DELAYS[attempt]
        execution.cooldown(key, delay)
        execution.save(f"IYUU 暂时失败，等待第 {attempt + 2} 次查询")
        if not execution.wait_budget(key, max(delay, 6)):
            return False
        execution.task["query_retries"] = execution.task.get("query_retries", 0) + 1
        execution.save("重试 IYUU 查询")
    return False


def _transmission_torrent_file(row):
    """安全读取 TR 的两种字段拼写，缺失或异常视为可重试字段缺失。"""
    for field_name in ("torrent_file", "torrentFile"):
        try:
            value = row.get(field_name, "") if isinstance(row, dict) else getattr(row, field_name, "")
        except (AttributeError, KeyError, TypeError):
            continue
        if isinstance(value, str) and value.strip():
            return value
    raise _TorrentFileUnavailable("Transmission 未返回种子文件字段")


def _source_metadata(execution, service, source, row):
    """按下载器绑定与源 hash 缓存元数据，TR 仅使用已配置的可读目录。"""
    key = source["source_binding"] + ":" + source["hash"]
    if key in execution.metadata:
        return execution.metadata[key]
    if service.type == "qbittorrent":
        _, content = export_qb_completed_torrent(service.name, source["hash"])
    elif service.type == "transmission":
        roots = {}
        for line in getattr(execution.plugin, "_pieces_torrent_paths", "").splitlines():
            if "=" in line:
                name, directory = line.split("=", 1)
                roots[name.strip()] = directory.strip()
        directory = roots.get(service.name)
        if not directory or not Path(directory).is_absolute():
            raise SiteDownloadError("Transmission 尚未配置可读的种子绝对目录", 0,
                                    reason_code="source_directory_unconfigured", cause_category="configuration",
                                    action_hint="配置 Transmission 可读种子绝对目录")
        root = Path(directory).resolve(strict=True)
        remote = _transmission_torrent_file(row)
        filename = remote.replace("\\", "/").rsplit("/", 1)[-1]
        if not filename:
            raise _TorrentFileUnavailable("Transmission 种子文件字段无效")
        candidate = (root / filename).resolve(strict=True)
        if not filename or not candidate.is_relative_to(root) or candidate.stat().st_size > pieces.MAX_TORRENT_BYTES:
            raise ValueError("Transmission 种子路径无效")
        content = candidate.read_bytes()
    else:
        raise ValueError("下载器不支持读取种子元数据")
    metadata = pieces.torrent_metadata(content)
    if metadata["hash"] != source["hash"].lower():
        raise ValueError("导出元数据与来源种子 hash 不符")
    if len(execution.metadata) >= 128:
        execution.metadata.pop(next(iter(execution.metadata)))
    if len(json.dumps(metadata, ensure_ascii=False).encode()) <= 8192:
        execution.metadata[key] = metadata
    return metadata


def _fingerprint_keys(values):
    """从结构化结果中只接收有限容器的指纹键。"""
    if isinstance(values, dict):
        return set(values)
    if isinstance(values, (set, frozenset, list, tuple)):
        return set(values)
    return set()


def _query_pieces(execution, service, sources, source_rows, sites, matched_sites):
    """按配置站点补查来源指纹，单站请求串行并持续保存冷却。"""
    if execution.stopped() or execution.limit_reached():
        return
    fingerprints = {}
    execution.save(f"读取 {service.name} 种子元数据")
    for source in sources:
        if execution.stopped() or execution.limit_reached():
            return
        if all(str(site["id"]) in matched_sites.get(source["hash"], set()) for site in sites):
            continue
        source_site = {"url": source["source_binding"],
                       "token": getattr(execution.plugin, "_pieces_torrent_paths", "")}
        source_key = "pieces::source::" + source["hash"] + "::" + hashlib.sha256(
            source["source_binding"].encode()).hexdigest()[:16]
        if _pieces_cached(execution, source_key, source, source_site):
            continue
        try:
            metadata = _source_metadata(execution, service, source, source_rows[source["hash"]])
            _pieces_recovered(execution, source_key)
            fingerprints.setdefault(metadata["pieces_hash"], []).append((source, metadata))
        except OPERATION_ERRORS as error:
            message = str(error) if isinstance(error, ValueError) else "来源元数据读取失败"
            diagnostics = {"reason_code": error.reason_code, **error.diagnostics} if isinstance(error, SiteDownloadError) else {}
            row = execution.record("skipped", message, source, provider="pieces", defer_flush=True, **diagnostics)
            if not isinstance(error, _TorrentFileUnavailable):
                _cache_pieces_failure(execution, source_key, source_site, row)
    for site in sites:
        if execution.stopped() or execution.limit_reached():
            return
        eligible = {}
        for fingerprint, entries in fingerprints.items():
            eligible[fingerprint] = [
                (source, meta) for source, meta in entries
                if str(site["id"]) not in matched_sites.get(source["hash"], set())
                and not _pieces_cached(execution, _pieces_key(site, source), source, site)
            ]
        requested = [fingerprint for fingerprint, entries in eligible.items() if entries]
        cache_prefix = hashlib.sha256(f"{site['id']}:{pieces_hash_url(site)}:{site['passkey']}".encode()).hexdigest()
        requested = [fingerprint for fingerprint in requested
                     if execution.empty_matches.get(cache_prefix + fingerprint, 0) <= time.time()]
        if not requested:
            continue
        current = next((item for item in list_site_dicts() if str(item.get("id")) == str(site["id"])), None)
        if not current or str(current.get("url") or current.get("domain") or "").rstrip("/") != site["url"].rstrip("/") or current.get("is_active") is False:
            execution.pieces_failure("站点绑定已变化，请重新运行", site=site)
            continue
        key = f"pieces_{site['id']}_{hashlib.sha256(site['url'].encode()).hexdigest()}"
        if not execution.wait_budget(key, site["interval"]):
            execution.record("skipped", "站点正在冷却", site=site, provider="pieces", reason_code="site_wait")
            continue
        execution.save(f"查询 {site['name']}")
        with capture() as query_outcome:
            matches, cooldown, error = pieces.query_site(site, requested)
        if hasattr(matches, "empty_fingerprints") or hasattr(matches, "failed_fingerprints"):
            empty_fingerprints = _fingerprint_keys(getattr(matches, "empty_fingerprints", ()))
            raw_failures = getattr(matches, "failed_fingerprints", ())
            failed_fingerprints = _fingerprint_keys(raw_failures)
            failure_details = (getattr(matches, "failure_diagnostics", None)
                               or getattr(matches, "failed_details", None)
                               or getattr(matches, "errors", None)
                               or getattr(matches, "failures", None)
                               or (raw_failures if isinstance(raw_failures, dict) else {}))
        else:
            empty_fingerprints = set() if error else set(requested) - set(matches)
            failed_fingerprints = set()
            failure_details = {}
        if execution.stopped():
            return
        if error and not failed_fingerprints:
            execution.cooldown(key, cooldown)
            diagnostics = {key: value for key, value in query_outcome.items() if key not in {"state", "message", "stage"}}
            row = execution.pieces_failure(error, site=site, **diagnostics)
            for fingerprint in requested:
                for source, _ in eligible[fingerprint]:
                    _cache_pieces_failure(execution, _pieces_key(site, source), site, row)
            continue
        if failed_fingerprints and cooldown:
            execution.cooldown(key, cooldown)
        for fingerprint in (set(matches) | empty_fingerprints) - failed_fingerprints:
            for source, _ in eligible.get(fingerprint, []):
                _pieces_recovered(execution, _pieces_key(site, source))
        for fingerprint in empty_fingerprints - failed_fingerprints:
            if fingerprint in requested and fingerprint not in matches:
                execution.empty_matches[cache_prefix + fingerprint] = time.time() + 900
        for fingerprint in failed_fingerprints:
            if fingerprint not in requested:
                continue
            detail = failure_details.get(fingerprint, {}) if isinstance(failure_details, dict) else {}
            if isinstance(detail, SiteDownloadError):
                detail = {
                    "reason_code": detail.reason_code,
                    "cause_category": detail.cause_category,
                    "http_status": detail.http_status,
                    "response_kind": detail.response_kind,
                    **detail.diagnostics,
                }
            diagnostics = {name: query_outcome[name] for name in (
                "reason_code", "cause_category", "http_status", "response_kind", "business_code",
            ) if name in query_outcome}
            diagnostics.update({name: detail[name] for name in (
                "reason_code", "cause_category", "http_status", "response_kind", "business_code",
            ) if isinstance(detail, dict) and name in detail})
            diagnostics.setdefault("reason_code", "site_business_error")
            diagnostics.setdefault("http_status", 200)
            diagnostics.setdefault("response_kind", "json_error")
            message = detail.get("message") if isinstance(detail, dict) else ""
            message = reseed_history.safe_text(message or error or "站点接口部分查询失败，等待重试")
            for source, _ in eligible[fingerprint]:
                row = execution.pieces_failure(message, source, site, **diagnostics)
                _cache_pieces_failure(execution, _pieces_key(site, source), site, row)
        for fingerprint, torrent_ids in matches.items():
            if fingerprint in failed_fingerprints or fingerprint not in eligible:
                continue
            if execution.stopped() or execution.limit_reached():
                return
            entries = eligible[fingerprint]
            candidates = torrent_ids if isinstance(torrent_ids, list) else [torrent_ids]
            for torrent_id in candidates:
                if execution.stopped() or execution.limit_reached():
                    return
                execution.task["matched"] += 1
                for source, metadata in entries:
                    source = {**source, "source_downloader": service.name}
                    if not _allow_candidate(execution, site, torrent_id, source, provider="pieces"):
                        continue
                    if _pieces_candidate(execution, service, source, metadata, site, torrent_id, key):
                        break


def _record_submission(execution, accepted, outcome, source, site, target_hash, downloader, provider="iyuu"):
    """记录明确回执；旧调用方没有原因时保留待核实，不伪装成跳过。"""
    if accepted:
        message = "已添加，已提交后处理" if provider == "iyuu" else "已暂停添加并提交校验"
        outcome = {"state": "added", "message": message, "stage": "postprocess", "reason_code": "accepted"}
    elif not outcome:
        outcome = {"state": "pending", "message": "未取得明确处理回执，请核对目标任务",
                   "stage": "submission", "reason_code": "unknown"}
    diagnostics = {key: value for key, value in outcome.items() if key not in {"state", "message", "stage", "reason_code"}}
    return execution.record(outcome["state"], outcome["message"], source, site, target_hash, downloader,
                            stage=outcome["stage"], reason_code=outcome["reason_code"], provider=provider, **diagnostics)


def _allow_candidate(execution, site, torrent_id, source=None, *, provider="iyuu"):
    """按站点种子去重并限制本轮实际新增总数。"""
    target = getattr(execution.plugin, "_iyuu_auto_downloader", "") or (source or {}).get("source_downloader", "")
    identity = (str(site["id"]), str(torrent_id), target)
    if identity in execution.seen:
        original = execution.seen[identity]
        category = "already_present" if original["cause_category"] in {"success", "already_present"} else original["cause_category"]
        execution.record("skipped", "同轮候选重复，关联原处理结果", source, site, provider=provider,
                         reason_code="duplicate", cause_category=category, related_result_id=original["result_id"])
        return False
    if execution.limit_reached():
        execution.record("skipped", "达到本轮新增上限", source, site, reason_code="limit", provider=provider)
        return False
    return True


def _remember_candidate(execution, site, torrent_id, source, row):
    """来源校验失败允许换合格来源；只记目标级失败或已提交的候选。"""
    if row["cause_category"] not in {"success", "already_present"} and row.get("stage") not in {"fetch", "submission"}:
        return
    target = getattr(execution.plugin, "_iyuu_auto_downloader", "") or (source or {}).get("source_downloader", "")
    execution.seen[(str(site["id"]), str(torrent_id), target)] = row


def _target_service(plugin, source_service, source):
    """主辅分离通过目标已有完整源任务确认数据和真实保存路径。"""
    target_name = getattr(plugin, "_iyuu_auto_downloader", "")
    if not target_name or target_name == source_service.name:
        return source_service, source["save_path"]
    target = plugin.service_info(target_name)
    if not target or target.instance.is_inactive():
        raise ValueError("主辅分离下载器不可用")
    rows, error = target.instance.get_torrents(ids=[source["hash"]])
    if error or not rows or len(rows) != 1:
        raise ValueError("目标下载器缺少可核验的完整来源任务，无法确认数据路径")
    row = rows[0]
    snapshot = normalize_torrent(row, target.name, target.type)
    if not iyuu.complete_source(row, target.type) or not snapshot.save_path or snapshot.torrent_hash != source["hash"]:
        raise ValueError("目标下载器来源数据未完成")
    return target, snapshot.save_path


def _pieces_candidate(execution, service, source, metadata, site, torrent_id, budget_key):
    """取回目标元数据复核后调用公共添加流程，预览只记录验证结果。"""
    plugin = execution.plugin
    cache_key = _pieces_key(site, source, torrent_id)
    if _pieces_cached(execution, cache_key, source, site):
        return False
    stage = "fetch"
    try:
        blocked, _ = check_site(site["url"])
        if blocked:
            raise ValueError("站点暂时不可访问")
        if not execution.wait_budget(budget_key, site["interval"]):
            execution.record("skipped", "站点正在冷却", source, site, provider="pieces", reason_code="site_wait")
            return False
        execution.save(f"核验 {site['name']} 候选")
        content = request_pieces_torrent(site, torrent_id)
        if execution.stopped():
            return False
        target_meta = pieces.torrent_metadata(content)
        stage = "layout"
        pieces.verify_target(metadata, target_meta)
        verify_data_files(service, source["hash"], metadata)
        target, target_path = _target_service(plugin, service, source)
        if target.name != service.name:
            verify_data_files(target, source["hash"], metadata)
        rows, error = target.instance.get_torrents(ids=[target_meta["hash"]])
        if error or rows is None:
            raise ValueError("无法核对目标下载器是否已有该种子")
        _pieces_recovered(execution, cache_key)
        if rows:
            row = execution.record("skipped", "目标任务已存在", source, site, target_meta["hash"],
                                   provider="pieces", reason_code="already_exists")
            execution.filtered("already_present")
            _remember_candidate(execution, site, torrent_id, source, row)
            return True
        if execution.task["preview"]:
            execution.record("skipped", "匹配与文件布局核验通过，可添加", source, site, target_meta["hash"],
                             provider="pieces", reason_code="preview")
            return True
        if execution.stopped():
            return False
        execution.save(f"添加 {site['name']} 候选")
        with capture() as outcome:
            accepted = iyuu.submit_verified_torrent(
                plugin, content, target_meta["hash"], target, target_path, source.get("category"), site,
                source["hash"], service, source["source_added_at"], source["source_binding"],
                execution.generation, provider="pieces", source_path=source["save_path"],
                verified_metadata=metadata,
            )
        row = _record_submission(execution, accepted, outcome, {**source, "source_downloader": service.name},
                                 site, target_meta["hash"], target.name, "pieces")
        _remember_candidate(execution, site, torrent_id, source, row)
        if accepted:
            execution.counts[str(site["id"])] = execution.counts.get(str(site["id"]), 0) + 1
        return accepted or row["cause_category"] == "already_present" or row.get("stage") == "submission"
    except OPERATION_ERRORS as error:
        if isinstance(error, SiteDownloadError):
            execution.cooldown(budget_key, error.cooldown)
        message = str(error) if isinstance(error, ValueError) else f"候选处理失败（{type(error).__name__}）"
        diagnostics = {"reason_code": error.reason_code, **error.diagnostics} if isinstance(error, SiteDownloadError) else {}
        row = execution.pieces_failure(message, source, site, stage=stage, **diagnostics)
        _cache_pieces_failure(execution, cache_key, site, row)
        _remember_candidate(execution, site, torrent_id, source, row)
        return False


def _pieces_key(site, source, torrent_id="query"):
    """站点与来源隔离，布局不符不会封禁另一合格来源。"""
    target = hashlib.sha256((str(torrent_id) + "::" + str(source.get("source_binding", ""))).encode()).hexdigest()[:16]
    return f"pieces::{site['id']}::{source['hash']}::{target}"


def _pieces_recovered(execution, key):
    if key not in getattr(execution.plugin, "_iyuu_failure_cache_times", {}).get("details", {}):
        return
    if execution.task["preview"] or execution.stopped():
        return
    with _lock(execution.plugin):
        if not execution.stopped():
            forget_failure(execution.plugin, key)


def _pieces_cached(execution, key, source, site):
    if execution.task["preview"]:
        return False
    with _lock(execution.plugin):
        cached = failure_entry(execution.plugin, key, site)
    if cached:
        execution.filtered("failure_cache")
        execution.record("skipped", "命中失败冷却，保留原归因", source, site, provider="pieces",
                         reason_code="failure_cache", **cached)
    return bool(cached)


def _cache_pieces_failure(execution, key, site, row):
    if execution.task["preview"] or execution.stopped():
        if len(execution.buffer) >= PAGE_SIZE:
            execution.flush()
        return
    with _lock(execution.plugin):
        cached = remember_failure(execution.plugin, key, site=site, diagnostics=row)
    if cached:
        row.update({name: cached[name] for name in ("retry_at", "retry_state", "failure_count")})
    if len(execution.buffer) >= PAGE_SIZE:
        execution.flush()
