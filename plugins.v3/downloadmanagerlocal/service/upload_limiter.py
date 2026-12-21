"""上传限速扫描、分配、持久化与恢复服务。"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Iterable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from typing import Any
from uuid import uuid4

from ..adapter.upload_limit import (
    global_settings_equal,
    global_settings_from_dict,
    list_upload_torrents,
    read_global_upload_settings,
    restore_global_upload_settings,
    restore_torrent_upload_settings,
    settings_from_dict,
    settings_to_dict,
)
from ..model.state import UPLOAD_LIMIT_STATE_KEY
from ..model.upload_limit import (
    UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD,
    UploadPool,
    migrate_upload_limit_state,
    pool_state_key,
)
from ..model.upload_scan import UploadDownloaderContext
from ..storage.reseed_history import safe_text
from ..utils.config import is_upload_limit_active, normalize_upload_limit_config
from .notification_format import Card, DeliveryError, field, retire_telegram, send_card
from .upload_allocator import select_probe_keys
from .upload_limit_apply import apply_torrent_limits, matches_managed_settings
from .upload_limit_plan import (
    allocate_upload_plan,
    next_probe_budget,
    prepare_pool_inputs,
    resolve_pool_demands,
    task_upload_rates,
)
from .upload_limit_scan import classify_upload_tasks, scan_downloader
from .upload_limit_scan import downloader_type as _downloader_type
from .upload_limit_summary import (
    build_downloader_only_summary as _build_downloader_only_summary,
)
from .upload_limit_summary import build_site_summary

logger = logging.getLogger(__name__)
_LOCK_GUARD = threading.RLock()
_CURRENT_CYCLE = ContextVar("downloadmanager_upload_cycle", default=None)
_CURRENT_NOTIFICATIONS = ContextVar("downloadmanager_upload_notifications", default=None)


class UploadCycleStopped(RuntimeError):
    """上传限速轮次所属代次已停止。"""


def _cycle_checkpoint() -> None:
    """拒绝旧代次后续读写，重新启用不能复活已经停止的轮次。"""
    current = _CURRENT_CYCLE.get()
    if current is None:
        return
    plugin, generation, stop_event = current
    if (generation != int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
            or (stop_event is not None and stop_event.is_set())
            or not is_upload_limit_active(plugin)):
        raise UploadCycleStopped("上传限速轮次已停止")


def _cycle_stopped() -> bool:
    """供通知渠道在每次外部投递前核对调用轮次是否仍有效。"""
    current = _CURRENT_CYCLE.get()
    if current is None:
        return False
    plugin, generation, stop_event = current
    return (generation != int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
            or (stop_event is not None and stop_event.is_set())
            or not is_upload_limit_active(plugin))


def _cancellable_cycle(callback):
    """绑定轮次的停止信号并将正常取消转换为状态回执。"""
    @wraps(callback)
    def run(plugin, *args, **kwargs):
        """执行一个能够在外部调用之间停止的限速轮次。"""
        token = _CURRENT_CYCLE.set((
            plugin,
            int(getattr(plugin, "_transfer_stop_generation", 0) or 0),
            getattr(plugin, "_upload_limit_stop_event", None),
        ))
        queue = []
        notification_token = _CURRENT_NOTIFICATIONS.set(queue)
        try:
            result = callback(plugin, *args, **kwargs)
            _deliver_upload_limit_notifications(plugin, queue)
            return result
        except UploadCycleStopped:
            return {**get_upload_limit_status(plugin), "service_status": "stopped"}
        finally:
            _CURRENT_NOTIFICATIONS.reset(notification_token)
            _CURRENT_CYCLE.reset(token)
    return run


@contextmanager
def _active_cycle_lock(plugin):
    """等锁期间响应停止，获得锁后再次核对代次。"""
    lock = _cycle_lock(plugin)
    while True:
        _cycle_checkpoint()
        if lock.acquire(timeout=0.1):
            break
    try:
        _cycle_checkpoint()
        yield
    finally:
        lock.release()


def load_upload_limit_state(plugin: Any) -> dict:
    """读取并迁移上传限速运行态，迁移异常时进入安全空状态。"""
    cached = getattr(plugin, "_upload_limit_state", None)
    if isinstance(cached, dict):
        return cached
    raw_value = plugin.get_data(UPLOAD_LIMIT_STATE_KEY)
    try:
        state = migrate_upload_limit_state(raw_value)
        plugin._upload_limit_state_error = ""
    except (TypeError, ValueError) as error:
        state = migrate_upload_limit_state(None)
        plugin._upload_limit_state_error = str(error)
        logger.error("上传限速状态迁移失败：%s", error)
    plugin._upload_limit_state = state
    if raw_value != state and not getattr(plugin, "_upload_limit_state_error", ""):
        plugin.save_data(UPLOAD_LIMIT_STATE_KEY, state)
    return state


def save_upload_limit_state(plugin: Any, state: dict) -> None:
    """保存当前上传限速运行态并更新插件实例缓存。"""
    _cycle_checkpoint()
    state["schema_version"] = 1
    plugin._upload_limit_state = state
    if getattr(plugin, "_upload_limit_state_error", ""):
        logger.error("上传限速状态存在迁移错误，拒绝覆盖原始持久化数据")
        return
    plugin.save_data(UPLOAD_LIMIT_STATE_KEY, state)


@_cancellable_cycle
def run_upload_limit_cycle(
    plugin: Any,
    *,
    now: float | None = None,
    reason: str = "scheduled",
) -> dict:
    """执行一轮全局限速、宽限识别、站点分配与单种限速协调。"""
    timestamp = float(now if now is not None else time.time())
    if not is_upload_limit_active(plugin):
        return get_upload_limit_status(plugin)
    with _active_cycle_lock(plugin):
        if not is_upload_limit_active(plugin):
            return get_upload_limit_status(plugin)
        state = load_upload_limit_state(plugin)
        if getattr(plugin, "_upload_limit_state_error", ""):
            status = get_upload_limit_status(plugin, state=state)
            status["service_status"] = "error"
            status["errors"] = [str(plugin._upload_limit_state_error)]
            return status
        selected = _selected_downloaders(plugin)
        caps = _downloader_caps(plugin, selected)
        site_rules = _site_rules(plugin)
        limited_site_rules = {
            site_name: rule
            for site_name, rule in site_rules.items()
            if int(rule.get("limit_kib") or 0) > 0
        }
        site_policy_enabled = bool(limited_site_rules)
        tag_prefix = str(getattr(plugin, "_tag_siteprefix", "🏠") or "🏠")
        first_activation = not bool(state.get("management_active"))
        if first_activation:
            state["management_active"] = True
            state["activated_at"] = timestamp
        state["cycle"] = int(state.get("cycle") or 0) + 1
        state["last_run_at"] = timestamp
        cycle = int(state["cycle"])
        errors: dict[str, list[str]] = defaultdict(list)
        removed = sorted(set(state.get("downloaders") or {}) - set(selected))
        for downloader_id in removed:
            restore_result = _restore_one_downloader(plugin, state, downloader_id)
            if restore_result["errors"]:
                errors[downloader_id].extend(restore_result["errors"])

        contexts: dict[str, UploadDownloaderContext] = {}
        regular_tasks: dict[str, Any] = {}
        grace_tasks: dict[str, Any] = {}
        transmission_exempt_tasks: dict[str, Any] = {}
        torrent_state = state.setdefault("torrents", {})
        downloader_state = state.setdefault("downloaders", {})

        for downloader_id in selected:
            _cycle_checkpoint()
            try:
                context = scan_downloader(plugin, downloader_id, caps[downloader_id],
                                          downloader_state, timestamp, _cycle_checkpoint)
                contexts[downloader_id] = context
                entry = downloader_state[downloader_id]
                if not site_policy_enabled:
                    release_result = _release_downloader_torrent_limits(
                        state=state, downloader_id=downloader_id,
                        instance=context.service.instance, downloader_type=context.downloader_type,
                        snapshots=context.all_snapshots,
                    )
                    if release_result["errors"]:
                        errors[downloader_id].extend(release_result["errors"])
                    transmission_exempt_tasks.update(
                        _collect_transmission_exemptions(state, downloader_id, context)
                    )
                    # 保留“待重新启用时全量扫描”的标志，避免清空策略期间新增任务获得宽限。
                    entry["initial_scan_complete"] = False
                    entry["per_torrent_management_active"] = False
                    continue
                classify_upload_tasks(
                    plugin, context, torrent_state, limited_site_rules, tag_prefix,
                    timestamp, first_activation, _resolve_limited_site, _release_torrent_record,
                    regular_tasks, grace_tasks, errors[downloader_id],
                )
                transmission_exempt_tasks.update(
                    _collect_transmission_exemptions(state, downloader_id, context)
                )
                entry["initial_scan_complete"] = True
                entry["per_torrent_management_active"] = True
            except UploadCycleStopped:
                raise
            except Exception as error:
                _cycle_checkpoint()
                errors[downloader_id].append(str(error))
                logger.exception("上传限速扫描下载器 %s 失败", downloader_id)

        for task_key in regular_tasks:
            transmission_exempt_tasks.pop(task_key, None)
        if transmission_exempt_tasks:
            exempt_contexts = {
                downloader_id: contexts[downloader_id]
                for downloader_id in {snapshot.downloader_id
                                      for snapshot in transmission_exempt_tasks.values()}
                if downloader_id in contexts
            }
            failed = apply_torrent_limits(
                transmission_exempt_tasks, exempt_contexts, torrent_state,
                {key: caps[snapshot.downloader_id]
                 for key, snapshot in transmission_exempt_tasks.items()},
                timestamp, _cycle_checkpoint, errors,
            )
            for downloader_id in failed:
                errors[downloader_id].append(
                    "Transmission 任务未能加入全局上传限速约束"
                )

        if not site_policy_enabled:
            _queue_pending_upload_retractions(state)
            for downloader_id in selected:
                _settle_downloader_failure(
                    plugin, state, downloader_id, errors.get(downloader_id, []), timestamp,
                )
            summary = _build_downloader_only_summary(
                state=state,
                selected=selected,
                caps=caps,
                contexts=contexts,
                errors=errors,
                reason=reason,
            )
            state["last_summary"] = summary
            save_upload_limit_state(plugin, state)
            return summary

        scan_failed_downloaders = {
            downloader_id for downloader_id in selected
            if downloader_id not in contexts or errors.get(downloader_id)
        }
        reserved_by_site, reserved_by_pool = _failed_allocation_reservations(
            torrent_state, scan_failed_downloaders, limited_site_rules,
        )
        remaining_site_rules = _remaining_site_rules(limited_site_rules, reserved_by_site)
        active_downloaders = [
            downloader_id for downloader_id in selected
            if downloader_id not in scan_failed_downloaders
        ]
        allocation, apply_tasks, task_limits = _build_upload_plan(
            regular_tasks=regular_tasks,
            grace_tasks=grace_tasks,
            torrent_state=torrent_state,
            site_rules=remaining_site_rules,
            downloader_state=downloader_state,
            downloader_caps_kib=caps,
            downloader_ids=active_downloaders,
            cycle=cycle,
        )

        failed_write_downloaders = apply_torrent_limits(
            apply_tasks, contexts, torrent_state, task_limits,
            timestamp, _cycle_checkpoint, errors,
        )
        regular_tasks.update(apply_tasks)
        failed_downloaders = scan_failed_downloaders | failed_write_downloaders
        pending_failures = set(failed_write_downloaders)
        for _ in range(len(selected)):
            if not pending_failures:
                break
            reserved_by_site, reserved_by_pool = _failed_allocation_reservations(
                torrent_state, failed_downloaders, limited_site_rules,
            )
            remaining_site_rules = _remaining_site_rules(limited_site_rules, reserved_by_site)
            active_downloaders = [
                downloader_id for downloader_id in selected
                if downloader_id not in failed_downloaders
            ]
            allocation, apply_tasks, task_limits = _build_upload_plan(
                regular_tasks=regular_tasks,
                grace_tasks=grace_tasks,
                torrent_state=torrent_state,
                site_rules=remaining_site_rules,
                downloader_state=downloader_state,
                downloader_caps_kib=caps,
                downloader_ids=active_downloaders,
                cycle=cycle,
            )
            pending_failures = apply_torrent_limits(
                apply_tasks, contexts, torrent_state, task_limits,
                timestamp, _cycle_checkpoint, errors,
            )
            regular_tasks.update(apply_tasks)
            failed_downloaders.update(pending_failures)

        pool_allocations = _merge_reserved_pool_allocations(
            allocation.pool_allocations, reserved_by_pool,
        )

        for downloader_id in selected:
            _settle_downloader_failure(
                plugin, state, downloader_id, errors.get(downloader_id, []), timestamp,
            )

        summary = _build_summary(
            plugin=plugin,
            state=state,
            selected=selected,
            caps=caps,
            contexts=contexts,
            regular_tasks=regular_tasks,
            grace_tasks=grace_tasks,
            pool_allocations=pool_allocations,
            site_rules=limited_site_rules,
            probing_task_keys=allocation.probing_task_keys,
            errors=errors,
            reason=reason,
        )
        state["last_summary"] = summary
        _queue_pending_upload_retractions(state)
        save_upload_limit_state(plugin, state)
        return summary


def restore_upload_limits(
    plugin: Any,
    downloader_ids: Iterable[str] | None = None,
) -> dict:
    """按 compare-and-set 恢复接管前限速，用户后改值保持不动。"""
    with _cycle_lock(plugin):
        state = load_upload_limit_state(plugin)
        if getattr(plugin, "_upload_limit_state_error", ""):
            return {
                "code": 1,
                "msg": "上传限速状态无法安全恢复，已保留原始数据",
                "downloaders": [],
                "errors": [str(plugin._upload_limit_state_error)],
            }
        available = set((state.get("downloaders") or {}).keys())
        targets = available if downloader_ids is None else {
            str(value or "").strip() for value in downloader_ids
        } & available
        reports = []
        for downloader_id in sorted(targets):
            reports.append(_restore_one_downloader(plugin, state, downloader_id))
        if not (state.get("downloaders") or {}):
            state["management_active"] = False
            state["activated_at"] = 0.0
        errors = [
            f"{item['downloader_id']}: {error}"
            for item in reports
            for error in item["errors"]
        ]
        result = {
            "code": 0 if not errors else 2,
            "msg": "上传限速已恢复" if not errors else "部分限速恢复失败",
            "downloaders": reports,
            "errors": errors,
        }
        state["last_summary"] = {
            **get_upload_limit_status(plugin, state=state),
            "service_status": "disabled" if not errors else "degraded",
            "errors": errors,
        }
        save_upload_limit_state(plugin, state)
        return result


def scan_upload_limit_site_tags(
    plugin: Any,
    downloader_ids: Iterable[str] | None = None,
) -> dict:
    """只读扫描所选下载器中可用于站点规则的唯一前缀标签。"""
    selected = list(downloader_ids or _selected_downloaders(plugin))
    tag_prefix = str(getattr(plugin, "_tag_siteprefix", "🏠") or "🏠")
    sites: dict[str, dict] = {}
    errors = []
    for downloader_id in selected:
        clean_id = str(downloader_id or "").strip()
        if not clean_id:
            continue
        try:
            service = plugin.service_info(clean_id)
            if not service or not getattr(service, "instance", None):
                raise RuntimeError("下载器不可用")
            downloader_type = _downloader_type(service)
            snapshots, poll_error = list_upload_torrents(
                service.instance, clean_id, downloader_type
            )
            if poll_error:
                raise RuntimeError(poll_error)
            for snapshot in snapshots:
                if not snapshot.completed:
                    continue
                for label in snapshot.labels:
                    site_name = _site_name_from_label(label, tag_prefix)
                    if not site_name:
                        continue
                    item = sites.setdefault(site_name, {
                        "name": site_name,
                        "label": f"{tag_prefix}{site_name}",
                        "task_count": 0,
                        "downloaders": set(),
                    })
                    item["task_count"] += 1
                    item["downloaders"].add(clean_id)
        except UploadCycleStopped:
            raise
        except (AttributeError, KeyError, OSError, OverflowError, RuntimeError,
                TypeError, ValueError) as error:
            _cycle_checkpoint()
            errors.append({"downloader": clean_id, "message": str(error)})
    items = []
    for item in sorted(sites.values(), key=lambda value: value["name"].lower()):
        items.append({
            **item,
            "downloaders": sorted(item["downloaders"]),
        })
    return {
        "code": 0 if not errors else (2 if items else 1),
        "msg": "站点标签扫描完成" if items or not errors else "站点标签扫描失败",
        "items": items,
        "errors": errors,
    }


def persist_upload_limit_site_rules(plugin: Any, site_rules: Any) -> dict[str, dict]:
    """立即持久化站点策略并同步当前运行态。"""
    config = dict(plugin.get_config() or {})
    config["upload_limit_site_rules"] = site_rules if isinstance(site_rules, dict) else {}
    normalized = normalize_upload_limit_config(config)
    clean_rules = normalized["upload_limit_site_rules"]
    config["upload_limit_site_rules"] = clean_rules
    if plugin.update_config(config=config) is False:
        raise RuntimeError("站点策略保存失败")
    plugin._upload_limit_site_rules = clean_rules
    if not any(int(rule.get("limit_kib") or 0) > 0 for rule in clean_rules.values()):
        state = load_upload_limit_state(plugin)
        for entry in (state.get("downloaders") or {}).values():
            if not isinstance(entry, dict):
                continue
            entry["initial_scan_complete"] = False
            entry["per_torrent_management_active"] = False
            for key in (
                "auto_probe_count",
                "probe_low_utilization_cycles",
                "probe_reduction_pending",
                "last_probe_keys",
            ):
                entry.pop(key, None)
        save_upload_limit_state(plugin, state)
    return clean_rules


def get_upload_limit_status(plugin: Any, *, state: dict | None = None) -> dict:
    """返回配置页可展示的上传限速持久化状态。"""
    runtime = state if isinstance(state, dict) else load_upload_limit_state(plugin)
    last_summary = runtime.get("last_summary")
    summary = dict(last_summary) if isinstance(last_summary, dict) else {}
    configured = is_upload_limit_active(plugin)
    enabled = bool(getattr(plugin, "_upload_limit_enabled", False))
    selected = _selected_downloaders(plugin) if enabled else []
    empty_metrics = {
        "downloaders": [],
        "sites": [],
        "errors": [],
        "managed_torrents": 0,
        "grace_torrents": 0,
        "uploading_torrents": 0,
        "probing_torrents": 0,
        "protected_torrents": 0,
        "upload_rate_bps": 0,
        "allocated_kib": 0,
    }
    if not summary:
        summary = {
            **empty_metrics,
            "service_status": "starting" if configured else "disabled",
        }
    summary.update({
        "enabled": enabled,
        "active": bool(configured and runtime.get("management_active")),
        "selected_downloaders": selected,
        "cycle": int(runtime.get("cycle") or 0),
        "last_run_at": float(runtime.get("last_run_at") or 0),
        "state_error": str(getattr(plugin, "_upload_limit_state_error", "") or ""),
    })
    if not configured:
        summary.update(empty_metrics)
        summary["service_status"] = "disabled"
    return summary


def _failed_allocation_reservations(
    torrent_state: dict,
    failed_downloaders: set[str],
    site_rules: dict[str, dict],
) -> tuple[dict[str, int], dict[tuple[str, str], int]]:
    """按失败下载器仍在实际任务上生效的上一轮额度预留共享额度。"""
    by_site: dict[str, int] = defaultdict(int)
    by_pool: dict[tuple[str, str], int] = defaultdict(int)
    for record in torrent_state.values():
        if not isinstance(record, dict):
            continue
        downloader_id = str(record.get("downloader_id") or "")
        site_key = str(record.get("site_key") or "")
        if downloader_id not in failed_downloaders or site_key not in site_rules:
            continue
        previous_allocation = max(0, int(record.get("last_allocation_kib") or 0))
        pending = record.get("pending_write_settings")
        pending_bps = int(pending.get("limit_bps") or 0) if isinstance(pending, dict) else 0
        pending_allocation = (max(0, pending_bps) + 1023) // 1024 if pending_bps else 0
        allocation = max(previous_allocation, pending_allocation)
        if allocation <= 0:
            continue
        by_site[site_key] += allocation
        by_pool[(downloader_id, site_key)] += allocation
    return dict(by_site), dict(by_pool)


def _remaining_site_rules(
    site_rules: dict[str, dict],
    reserved_by_site: dict[str, int],
) -> dict[str, dict]:
    """扣除失败实例预留额度，已无剩余额度的站点从本轮池中移除。"""
    remaining = {}
    for site_name, rule in site_rules.items():
        limit_kib = max(0, int(rule.get("limit_kib") or 0))
        available = limit_kib - int(reserved_by_site.get(site_name, 0) or 0)
        if available > 0:
            remaining[site_name] = {**rule, "limit_kib": available}
    return remaining


def _build_upload_plan(
    *,
    regular_tasks: dict[str, Any],
    grace_tasks: dict[str, Any],
    torrent_state: dict,
    site_rules: dict[str, dict],
    downloader_state: dict[str, dict],
    downloader_caps_kib: dict[str, int],
    downloader_ids: list[str],
    cycle: int,
):
    """只为仍可确认的下载器和站点计算计划，其他当前任务降为零额度。"""
    active_ids = set(downloader_ids)
    active_tasks = {
        key: snapshot for key, snapshot in regular_tasks.items()
        if snapshot.downloader_id in active_ids
    }
    pool_tasks = {
        key: snapshot for key, snapshot in active_tasks.items()
        if str((torrent_state.get(key) or {}).get("site_key") or "") in site_rules
    }
    active_grace = {
        key: snapshot for key, snapshot in grace_tasks.items()
        if snapshot.downloader_id in active_ids
    }
    active_caps = {
        downloader_id: downloader_caps_kib[downloader_id]
        for downloader_id in downloader_ids
        if downloader_id in downloader_caps_kib
    }
    upload_rates_bps = task_upload_rates(active_tasks, active_grace, downloader_ids)
    pools, task_demands, probe_keys = _build_pools(
        pool_tasks,
        torrent_state,
        site_rules,
        downloader_state=downloader_state,
        downloader_caps_kib=active_caps,
        upload_rates_bps=upload_rates_bps,
        cycle=cycle,
    )
    allocation = allocate_upload_plan(
        pools, task_demands, probe_keys, active_caps, site_rules, cycle=cycle,
    )
    task_limits = dict(allocation.task_limits)
    for task_key in active_tasks:
        if task_key not in task_limits:
            task_limits[task_key] = 0
    return allocation, active_tasks, task_limits


def _merge_reserved_pool_allocations(
    pool_allocations: dict[str, int],
    reserved_by_pool: dict[tuple[str, str], int],
) -> dict[str, int]:
    """把失败下载器仍在生效的旧额度并入摘要的总池占用。"""
    result = dict(pool_allocations)
    for (downloader_id, site_key), allocation in reserved_by_pool.items():
        key = pool_state_key(downloader_id, site_key)
        result[key] = int(result.get(key, 0) or 0) + int(allocation or 0)
    return result


def _build_pools(
    regular_tasks: dict[str, Any], torrent_state: dict, site_rules: dict[str, dict], *,
    downloader_state: dict[str, dict], downloader_caps_kib: dict[str, int],
    upload_rates_bps: dict[str, int], cycle: int,
) -> tuple[list[UploadPool], dict[str, int | None], set[str]]:
    """协调探测状态的更新顺序，池/额度计算不接触持久化或下载器。"""
    inputs = prepare_pool_inputs(regular_tasks, torrent_state)
    target_counts = {}
    for downloader_id in sorted(downloader_caps_kib):
        entry = downloader_state.setdefault(downloader_id, {})
        budget = next_probe_budget(
            entry, cap_kib=downloader_caps_kib.get(downloader_id, 0),
            candidates=int(inputs.candidate_counts.get(downloader_id, 0)),
            upload_rate_bps=upload_rates_bps.get(downloader_id, 0), cycle=cycle,
        )
        entry["auto_probe_count"] = budget.count
        entry["probe_low_utilization_cycles"] = budget.low_utilization_cycles
        entry["probe_reduction_pending"] = budget.reduction_pending
        target_counts[downloader_id] = budget.count
    probe_keys = select_probe_keys(
        inputs.pools, inputs.probe_candidates, cycle=cycle, target_counts=target_counts,
    )
    for downloader_id in downloader_caps_kib:
        downloader_state.setdefault(downloader_id, {})["last_probe_keys"] = sorted(
            key for key in probe_keys if regular_tasks[key].downloader_id == downloader_id
        )
    return resolve_pool_demands(inputs, probe_keys), inputs.demands, probe_keys




def _build_summary(*, plugin: Any, **inputs) -> dict:
    """兼容旧私有入口；摘要投影不读取插件或下载器。"""
    return build_site_summary(**inputs)


def _release_downloader_torrent_limits(
    *,
    state: dict,
    downloader_id: str,
    instance: Any,
    downloader_type: str,
    snapshots: dict[str, Any],
) -> dict:
    """退出站点策略模式时按 compare-and-set 释放该下载器单种限速。"""
    report = {"restored": 0, "preserved_manual": 0, "errors": []}
    task_records = {
        key: value for key, value in (state.get("torrents") or {}).items()
        if (isinstance(value, dict)
            and value.get("downloader_id") == downloader_id
            and not value.get("transmission_session_exemption"))
    }
    for task_key, record in task_records.items():
        snapshot = snapshots.get(task_key)
        if not snapshot:
            state.get("torrents", {}).pop(task_key, None)
            continue
        original = record.get("original_settings")
        try:
            if original and matches_managed_settings(record, snapshot.upload_settings):
                _cycle_checkpoint()
                restore_torrent_upload_settings(
                    instance,
                    downloader_type,
                    snapshot.torrent_hash,
                    settings_from_dict(original),
                )
                report["restored"] += 1
            else:
                report["preserved_manual"] += 1
            state.get("torrents", {}).pop(task_key, None)
        except UploadCycleStopped:
            raise
        except Exception as error:
            _cycle_checkpoint()
            report["errors"].append(f"{snapshot.torrent_hash}: {error}")
            logger.exception(
                "释放上传限速任务 %s/%s 失败",
                downloader_id,
                snapshot.torrent_hash,
            )
    return report


def _collect_transmission_exemptions(state, downloader_id, context):
    """保留不继承 Session 限速的 TR 任务，并准备可恢复的单种约束。"""
    if str(context.downloader_type or "").lower() != "transmission":
        return {}
    torrent_state = state.setdefault("torrents", {})
    snapshots = context.all_snapshots
    for key, record in list(torrent_state.items()):
        if not isinstance(record, dict) or record.get("downloader_id") != downloader_id:
            continue
        snapshot = snapshots.get(key)
        if snapshot is None:
            if record.get("transmission_session_exemption"):
                torrent_state.pop(key, None)
            continue
        original = record.get("original_settings")
        original_exempt = (
            isinstance(original, dict)
            and original.get("honors_session_limits") is False
        )
        managed = matches_managed_settings(record, snapshot.upload_settings)
        if record.get("transmission_session_exemption"):
            if snapshot.upload_settings.honors_session_limits is False:
                record["original_settings"] = settings_to_dict(snapshot.upload_settings)
            elif snapshot.upload_settings.honors_session_limits is True and not managed:
                record.pop("transmission_session_exemption", None)
        elif original_exempt and managed:
            record["transmission_session_exemption"] = True

    tasks = {}
    for key, snapshot in snapshots.items():
        record = torrent_state.get(key)
        if snapshot.upload_settings.honors_session_limits is not True:
            if not isinstance(record, dict):
                torrent_state[key] = {
                    "downloader_id": downloader_id,
                    "downloader_type": "transmission",
                    "site_key": "",
                    "original_settings": settings_to_dict(snapshot.upload_settings),
                    "transmission_session_exemption": True,
                }
            else:
                record["transmission_session_exemption"] = True
            tasks[key] = snapshot
        elif isinstance(record, dict) and record.get("transmission_session_exemption"):
            tasks[key] = snapshot
    return tasks


def _release_torrent_record(
    *,
    state: dict,
    task_key: str,
    record: dict,
    snapshot: Any,
    instance: Any,
    downloader_type: str,
) -> str:
    """任务退出受限站点时按 compare-and-set 恢复其原始单种设置。"""
    original = record.get("original_settings")
    try:
        if original and matches_managed_settings(record, snapshot.upload_settings):
            _cycle_checkpoint()
            restore_torrent_upload_settings(
                instance,
                downloader_type,
                snapshot.torrent_hash,
                settings_from_dict(original),
            )
        state.get("torrents", {}).pop(task_key, None)
        return ""
    except UploadCycleStopped:
        raise
    except Exception as error:
        _cycle_checkpoint()
        logger.exception(
            "释放上传限速任务 %s/%s 失败",
            snapshot.downloader_id,
            snapshot.torrent_hash,
        )
        return f"{snapshot.torrent_hash}: {error}"


def _restore_one_downloader(plugin: Any, state: dict, downloader_id: str) -> dict:
    """恢复一个下载器及其仍存在任务的接管前上传设置。"""
    entry = (state.get("downloaders") or {}).get(downloader_id)
    report = {
        "downloader_id": downloader_id,
        "global_restored": False,
        "torrent_restored": 0,
        "preserved_manual": 0,
        "errors": [],
    }
    if not isinstance(entry, dict):
        return report
    try:
        service = plugin.service_info(downloader_id)
        if not service or not getattr(service, "instance", None):
            raise RuntimeError("下载器不可用")
        downloader_type = str(entry.get("downloader_type") or _downloader_type(service))
        current_global = read_global_upload_settings(service.instance, downloader_type)
        last_global = entry.get("last_written_global")
        original_global = entry.get("original_global")
        if last_global and original_global and global_settings_equal(
            current_global,
            global_settings_from_dict(last_global, downloader_type),
        ):
            _cycle_checkpoint()
            restore_global_upload_settings(
                service.instance,
                downloader_type,
                global_settings_from_dict(original_global, downloader_type),
            )
            report["global_restored"] = True
        else:
            report["preserved_manual"] += 1

        snapshots, poll_error = list_upload_torrents(
            service.instance, downloader_id, downloader_type
        )
        if poll_error:
            raise RuntimeError(poll_error)
        current = {snapshot.key: snapshot for snapshot in snapshots}
        task_records = {
            key: value for key, value in (state.get("torrents") or {}).items()
            if isinstance(value, dict) and value.get("downloader_id") == downloader_id
        }
        for task_key, record in task_records.items():
            snapshot = current.get(task_key)
            if not snapshot:
                continue
            original = record.get("original_settings")
            if original and matches_managed_settings(record, snapshot.upload_settings):
                _cycle_checkpoint()
                restore_torrent_upload_settings(
                    service.instance,
                    downloader_type,
                    snapshot.torrent_hash,
                    settings_from_dict(original),
                )
                report["torrent_restored"] += 1
            else:
                report["preserved_manual"] += 1
    except UploadCycleStopped:
        raise
    except Exception as error:
        _cycle_checkpoint()
        report["errors"].append(str(error))
        logger.exception("恢复上传限速下载器 %s 失败", downloader_id)
        return report

    state.get("downloaders", {}).pop(downloader_id, None)
    for task_key, record in list((state.get("torrents") or {}).items()):
        if isinstance(record, dict) and record.get("downloader_id") == downloader_id:
            state["torrents"].pop(task_key, None)
    state.get("failures", {}).pop(downloader_id, None)
    return report


def _queue_upload_notification(plugin: Any, state: dict, kind: str, downloader_id: str) -> None:
    """轮次内仅登记通知，退出协调锁后沿用原停止代次投递。"""
    queue = _CURRENT_NOTIFICATIONS.get()
    if queue is None:
        callback = _send_upload_failure_notification if kind == "failure" else _send_upload_recovery_notification
        callback(plugin, state, downloader_id)
        return
    item = state["failures"][downloader_id]
    if not any(entry[1] == downloader_id and entry[2] == kind for entry in queue):
        queue.append((state, downloader_id, kind, item))


def _send_upload_failure_notification(plugin: Any, state: dict, downloader_id: str) -> None:
    """在周期协调锁外发送首次上传限速异常通知。"""
    item = (state.setdefault("failures", {})).get(downloader_id)
    if not isinstance(item, dict) or item.get("notification_pending") != "failure":
        return
    try:
        _cycle_checkpoint()
        item["tg_refs"] = []
        card = Card(
            "🚨 下载中心 · 上传限速异常",
            (f"{field(downloader_id)} · 连续失败 {item['count']} 次",),
            (item["last_error"],),
            notice_type="upload_limit",
            details_title="报错详情",
            fields=(
                ("下载器", field(downloader_id), False),
                ("连续失败", f"{item['count']} 次", False),
                (
                    "限速概览",
                    "全局上限 "
                    + str((getattr(plugin, "_upload_limit_downloader_limits_kib", None) or {}).get(downloader_id, 0))
                    + " KiB/s",
                    True,
                ),
            ),
            variables={
                "status": "alert",
                "downloader": field(downloader_id),
                "failure_count": item["count"],
                "retract_status": "",
            },
        )
        refs = send_card(
            plugin,
            card,
            return_tg_refs=True,
            stopped=lambda: (
                _cycle_stopped()
                or (state.get("failures") or {}).get(downloader_id) is not item
            ),
        )
        _cycle_checkpoint()
        item["tg_refs"] = refs
        item["notified"] = True
    except DeliveryError as delivery_error:
        if delivery_error.uncertain:
            item["notification_uncertain"] = True
            item["notified"] = True
        logger.warning("发送上传限速异常通知失败：%s", delivery_error)
    finally:
        if not _cycle_stopped():
            item.pop("notification_pending", None)


def _send_upload_recovery_notification(plugin: Any, state: dict, downloader_id: str) -> None:
    """在周期协调锁外撤回异常告警并发送恢复通知。"""
    failures = state.setdefault("failures", {})
    item = failures.get(downloader_id)
    if not isinstance(item, dict) or item.get("notification_pending") != "recovery":
        return
    lines = (f"{field(downloader_id)} · 曾连续失败 {int(item.get('count') or 0)} 次",)
    recovered = Card("✅ 下载中心 · 上传限速异常已恢复", lines)
    pending = state.setdefault("pending_retractions", {})
    retry_key = item.get("retraction_key")
    if not retry_key:
        retry_key = downloader_id if downloader_id not in pending else f"{downloader_id}:{uuid4().hex}"
        item["retraction_key"] = retry_key
    work = pending.get(retry_key)
    if not isinstance(work, dict):
        work = {
            "refs": list(item.get("tg_refs") or ()),
            "completed": [],
            "lines": list(lines),
            "count": int(item.get("count") or 0),
            "downloader_id": downloader_id,
            "notification_attempted": False,
        }
        pending[retry_key] = work
    _retract_upload_failure_refs(plugin, work, recovered)
    outcomes = [entry["result"] for entry in work.get("completed", [])]
    result = "、".join(
        f"{label} {outcomes.count(label)} 条"
        for label in dict.fromkeys(outcomes)
    )
    failed_count = sum(
        not any(entry.get("ref") == ref for entry in work.get("completed", []))
        for ref in work.get("refs", [])
    )
    if failed_count:
        result = "、".join(part for part in (result, f"未能更新 {failed_count} 条") if part)
    if not work.get("notification_attempted"):
        _cycle_checkpoint()
        retract_status = result or "无可撤回的消息引用"
        work["notification_attempted"] = True
        save_upload_limit_state(plugin, state)
        try:
            send_card(
                plugin,
                Card(
                    "✅ 下载中心 · 上传限速已恢复",
                    (*lines, "原异常告警" + retract_status),
                    notice_type="upload_limit",
                    fields=(
                        ("下载器", field(downloader_id), False),
                        ("状态", "已恢复", False),
                        ("原告警处置", retract_status, True),
                    ),
                    variables={
                        "status": "recovered",
                        "downloader": field(downloader_id),
                        "failure_count": int(item.get("count") or 0),
                        "retract_status": retract_status,
                    },
                ),
                stopped=lambda: (
                    _cycle_stopped()
                    or (state.get("failures") or {}).get(downloader_id) is not item
                ),
            )
            work["notification_sent"] = True
            _cycle_checkpoint()
        except DeliveryError as error:
            logger.warning("限速恢复通知投递失败：%s", error)
            work["notification_error"] = str(error)
    failures.pop(downloader_id, None)
    if not failed_count:
        pending.pop(retry_key, None)


def _retract_upload_failure_refs(plugin: Any, work: dict, card: Card) -> None:
    """逐项保存已确认回执，只让失败引用进入下一轮重试。"""
    completed = work.setdefault("completed", [])
    for ref in work.get("refs", []):
        if any(entry.get("ref") == ref for entry in completed):
            continue
        result = retire_telegram(plugin, ref, card, _cycle_checkpoint)
        if result != "未能更新":
            completed.append({"ref": ref, "result": result})


def _retry_upload_retractions(plugin: Any, state: dict, downloader_id: str, work: dict) -> None:
    """重试仍未确认的原告警引用，不重复发送恢复通知。"""
    identity = str(work.get("downloader_id") or downloader_id)
    card = Card(
        "✅ 下载中心 · 上传限速异常已恢复",
        tuple(work.get("lines") or (f"{field(identity)} · 上传限速已恢复",)),
    )
    _retract_upload_failure_refs(plugin, work, card)
    completed = work.get("completed", [])
    if all(any(entry.get("ref") == ref for entry in completed) for ref in work.get("refs", [])):
        (state.get("pending_retractions") or {}).pop(downloader_id, None)


def _queue_pending_upload_retractions(state: dict) -> None:
    """把独立保存的引用重试交给通知锁外处理。"""
    queue = _CURRENT_NOTIFICATIONS.get()
    if queue is None:
        return
    for downloader_id, item in (state.get("pending_retractions") or {}).items():
        if isinstance(item, dict) and not any(
            entry[1] == downloader_id and entry[2] == "retraction" for entry in queue
        ):
            queue.append((state, downloader_id, "retraction", item))


def _deliver_upload_limit_notifications(plugin: Any, queue: list) -> None:
    """在周期锁外发送，仅保存仍属于本代次和当前状态的回执。"""
    for state, downloader_id, kind, item in queue:
        guard = getattr(plugin, "_upload_limit_notification_guard", None)
        if guard is None:
            with _LOCK_GUARD:
                guard = getattr(plugin, "_upload_limit_notification_guard", None)
                if guard is None:
                    guard = threading.RLock()
                    plugin._upload_limit_notification_guard = guard
        key = (kind, downloader_id, id(item))
        with guard:
            inflight = getattr(plugin, "_upload_limit_notification_inflight", None)
            if inflight is None:
                inflight = set()
                plugin._upload_limit_notification_inflight = inflight
            if key in inflight:
                continue
            inflight.add(key)
        try:
            _cycle_checkpoint()
            current_item = (
                (state.get("pending_retractions") or {}).get(downloader_id)
                if kind == "retraction"
                else (state.get("failures") or {}).get(downloader_id)
            )
            if current_item is not item:
                continue
            if kind == "retraction":
                _retry_upload_retractions(plugin, state, downloader_id, item)
            else:
                callback = (
                    _send_upload_failure_notification
                    if kind == "failure"
                    else _send_upload_recovery_notification
                )
                callback(plugin, state, downloader_id)
            with _active_cycle_lock(plugin):
                if getattr(plugin, "_upload_limit_state", None) is state:
                    save_upload_limit_state(plugin, state)
        finally:
            with guard:
                plugin._upload_limit_notification_inflight.discard(key)


def _record_downloader_failure(
    plugin: Any,
    state: dict,
    downloader_id: str,
    error: str,
    timestamp: float,
) -> None:
    """累计下载器连续失败，并在首次达到阈值时发送异常通知。"""
    failures = state.setdefault("failures", {})
    item = failures.setdefault(downloader_id, {})
    if "retired" in item:
        item = failures[downloader_id] = {}
    item.setdefault("first_failed_at", item.get("updated_at", timestamp))
    item["count"] = int(item.get("count") or 0) + 1
    item["last_error"] = field(safe_text(error or "未知错误"), 480)
    item["updated_at"] = timestamp
    if (item["count"] < UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD
            or item.get("notified") or item.get("notification_uncertain")
            or item.get("notification_pending")):
        return
    item["notification_pending"] = "failure"
    _queue_upload_notification(plugin, state, "failure", downloader_id)


def _settle_downloader_failure(plugin, state, downloader_id, errors, timestamp):
    """只在本轮结果确定后排队告警，跳过已经恢复的旧待发送失败。"""
    failures = state.setdefault("failures", {})
    item = failures.get(downloader_id)
    if errors:
        if isinstance(item, dict) and item.get("notification_pending") == "recovery":
            item.pop("notification_pending", None)
        _record_downloader_failure(
            plugin, state, downloader_id, "; ".join(errors), timestamp,
        )
        item = failures.get(downloader_id)
        if isinstance(item, dict) and item.get("notification_pending") == "failure":
            if item.get("notified") or item.get("notification_uncertain"):
                item.pop("notification_pending", None)
            else:
                _queue_upload_notification(plugin, state, "failure", downloader_id)
        return
    if isinstance(item, dict) and item.get("notification_pending") == "failure":
        if not item.get("notified") and not item.get("notification_uncertain"):
            failures.pop(downloader_id, None)
            return
        item.pop("notification_pending", None)
    if isinstance(item, dict) and item.get("notification_pending") == "recovery":
        _queue_upload_notification(plugin, state, "recovery", downloader_id)
        return
    _clear_downloader_failure(plugin, state, downloader_id)


def _clear_downloader_failure(plugin, state, downloader_id):
    """未达阈值则静默复位；已提醒过则先处理旧卡，再通知恢复。"""
    failures = state.setdefault("failures", {})
    item = failures.get(downloader_id) or {}
    if item.get("notification_pending"):
        return
    if item.get("notified"):
        if item.get("notification_pending") != "recovery":
            item["notification_pending"] = "recovery"
            _queue_upload_notification(plugin, state, "recovery", downloader_id)
        return
    failures.pop(downloader_id, None)


def _resolve_limited_site(
    labels: Iterable[str],
    site_rules: dict[str, dict],
    prefix: str,
) -> str:
    """仅在恰好一个标签命中正数站点上限时返回站点名。"""
    site_names = [
        site_name for site_name in (
            _site_name_from_label(label, prefix) for label in labels
        ) if site_name
    ]
    if len(site_names) != 1 or site_names[0] not in site_rules:
        return ""
    return site_names[0]


def _site_name_from_label(label: Any, prefix: str) -> str:
    """从标签中提取不含前缀的站点名。"""
    text = str(label or "").strip()
    clean_prefix = str(prefix or "🏠")
    if not text.startswith(clean_prefix):
        return ""
    return text[len(clean_prefix):].strip()


def _selected_downloaders(plugin: Any) -> list[str]:
    """返回去重后的上传限速下载器列表。"""
    result = []
    for value in getattr(plugin, "_upload_limit_downloaders", []) or []:
        clean = str(value or "").strip()
        if clean and clean not in result:
            result.append(clean)
    return result


def _downloader_caps(plugin: Any, selected: Iterable[str]) -> dict[str, int]:
    """读取所选下载器的正整数总上传上限。"""
    values = getattr(plugin, "_upload_limit_downloader_limits_kib", {}) or {}
    return {
        downloader_id: max(1, int(values.get(downloader_id) or 0))
        for downloader_id in selected
    }


def _site_rules(plugin: Any) -> dict[str, dict]:
    """读取并复制当前站点规则，避免协调过程修改配置对象。"""
    values = getattr(plugin, "_upload_limit_site_rules", {}) or {}
    return {
        str(site_name): dict(rule)
        for site_name, rule in values.items()
        if str(site_name or "").strip() and isinstance(rule, dict)
    }


def _cycle_lock(plugin: Any) -> threading.RLock:
    """获取插件实例独享的上传限速协调锁。"""
    lock = getattr(plugin, "_upload_limit_cycle_lock", None)
    if lock is None:
        with _LOCK_GUARD:
            lock = getattr(plugin, "_upload_limit_cycle_lock", None)
            if lock is None:
                lock = threading.RLock()
                plugin._upload_limit_cycle_lock = lock
    return lock


__all__ = (
    "get_upload_limit_status",
    "load_upload_limit_state",
    "restore_upload_limits",
    "run_upload_limit_cycle",
    "save_upload_limit_state",
    "scan_upload_limit_site_tags",
)
