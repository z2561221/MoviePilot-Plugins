"""Emby 同步删除编排：读取本实例关系，逐目标执行，保留失败与重试证据。

流程参考 DDSRem-Dev/SaMediaSyncDel 与 p115strmhelper 的媒体同步删除功能；
这里使用下载中心自己的转种/辅种记录，不依赖独立 TorrentTransfer/IYUUAutoSeed。
"""

from __future__ import annotations

from copy import deepcopy
from queue import Empty, Full, Queue
from threading import Event, RLock, Thread, current_thread
from time import monotonic, time
from uuid import uuid4

from app.sdk.logging import logger

from ..adapter.sync_delete import SyncDeleteAdapter
from ..model.source_paths import SourcePaths
from ..model.sync_delete import (
    BLOCKS_KEY,
    MAX_PENDING,
    PLAN_VERSION,
    TERMINAL_STATES,
    DeleteRejected,
    DeleteRetryable,
    DeleteSkipped,
    config_for,
    event_key,
    event_snapshot,
    fingerprint,
    local_fallback,
    mappings,
    same_deletion,
    text,
    within,
)
from ..model.sync_delete_review import retry_rejection, side_effect_rejection
from ..storage.sync_delete_jobs import DeleteJobStore
from .activity import observed
from .coordination import (
    coordinated,
    operation_lock,
    operation_stopped,
    task_blocked,
)
from .notification_format import Card, field, send_card
from .sync_delete_executor import (
    DeleteExecutor,
    _log_result,
    _log_target,
    retire_relations,
)
from .sync_delete_planner import (
    _snapshot_file,
    build_plan,
    check_source_download_references,
    related_nodes,
    relation_records,
)

__all__ = (
    "DeleteRuntime",
    "_log_result",
    "_log_target",
    "_snapshot_file",
    "build_plan",
    "check_source_download_references",
    "coordinated",
    "dismiss_all",
    "operation_lock",
    "operation_stopped",
    "receive_webhook",
    "related_nodes",
    "relation_records",
    "retire_relations",
    "start_runtime",
    "stop_runtime",
    "task_blocked",
)

_INIT_LOCK = RLock()
AUTO_RETRY_DELAYS = (15, 45, 120)
DEDUP_SECONDS = 120


def _result_card(job, *, needs_review=False):
    """展示已确认处置，不将计划项或原已缺失的文件算作成功删除。"""
    plan = job.get("plan") or {}
    event = job.get("event") or {}
    title = {"completed": "✅ 下载中心 · 同步删除完成", "failed": "❌ 下载中心 · 同步删除失败",
             "skipped": "ℹ️ 下载中心 · 同步删除无需处理"}.get(
                 "review" if needs_review else job.get("state"), "⚠️ 下载中心 · 同步删除待处理")
    lines = [field(event.get("name") or "媒体", 96)]
    file_counts = []
    deleted_counts = []
    missing = []
    paths = dict.fromkeys(event.get("paths") or ())
    for key, label in (("cloud_files", "网盘"), ("source_files", "源文件")):
        targets = plan.get(key, ())
        deleted = sum(item.get("status") == "deleted" for item in targets)
        deleted_counts.append(deleted)
        absent = sum(item.get("status") == "absent" for item in targets)
        if absent:
            missing.append(f"{label}原已不存在 {absent} 个")
        file_counts.append(f"{label}删除 {deleted}" + (f"（原已不存在 {absent}）" if absent else ""))
        paths.update(dict.fromkeys(item["path"] for item in targets if item.get("path")))
    lines.append(" · ".join(file_counts))
    tasks = plan.get("tasks", ())
    removed = sum(item.get("status") == "removed" for item in tasks)
    paused = sum(item.get("status") == "paused" for item in tasks)
    records = len(job.get("records_done", ()))
    marked = len(job.get("download_records_done", ()))
    lines.extend((f"种子移除 {removed} · 保留并暂停 {paused}", f"整理记录清理 {records} · 下载记录标记 {marked}"))
    reasons = [field(reason, 200) for reason in (job.get("error"), job.get("skip_reason") or plan.get("skip_reason")) if reason]
    details = [f"路径：{field(path, 200)}" for path in list(paths)[:5]]
    if len(paths) > 5:
        details.append(f"另有 {len(paths) - 5} 条路径未展开")
    media_name = field(event.get('name') or '媒体', 96)
    return Card(title, tuple(lines), (*reasons, *details), notice_type='sync_delete', details_title='涉及路径',
                rich_details=tuple(details),
                blocks=(("处理原因", " · ".join(reasons), False), ("缺失文件", " · ".join(missing), False)),
                fields=(('媒体名称', media_name, True), ('网盘文件删除', deleted_counts[0], False),
                        ('源文件删除', deleted_counts[1], False), ('种子移除', removed, False),
                        ('保留暂停', paused, False), ('整理记录清理', records, False), ('下载记录标记', marked, False)),
                variables={"status": 'review' if needs_review else job.get('state'), "media_name": media_name,
                               "cloud_deleted": deleted_counts[0], "source_deleted": deleted_counts[1],
                               "torrents_removed": removed, "torrents_paused": paused, "records_cleaned": records,
                               "records_marked": marked})


class DeleteRuntime:
    """单实例串行执行队列；重启后的未决任务保留为待重试，不自动重放。"""

    def __init__(self, plugin, *, retry_delays=AUTO_RETRY_DELAYS, settle_delay=2):
        """创建当前实例专属的锁、停止信号与有界队列。"""
        self.plugin = plugin
        self.store = DeleteJobStore(plugin)
        self.lock = RLock()
        self.stop = Event()
        self.queue = Queue(MAX_PENDING)
        self.thread = None
        self.retry_thread = None
        self.retry_delays = tuple(max(0.0, float(delay)) for delay in retry_delays)
        self.settle_delay = max(0.0, float(settle_delay))
        self.retry_due = {}
        self.known_jobs = {}
        # 只缓存通知快照，不在每次 webhook 到达时逐条读取历史执行清单。
        self.webhooks = {}
        self.waiting_native = set()
        self.merged_queue_items = set()

    def jobs(self):
        """读取持久任务，损坏的数据不解释为空历史。"""
        return self.store.all()

    def save(self, job, *, new_task=False):
        """持久化任务；存储失败立即关闭准入，避免连续产生未索引详情。"""
        with self.lock:
            try:
                self.store.save(job, new_task=new_task)
            except Exception:
                self.stop.set()
                raise
            if job.get("state") in TERMINAL_STATES or job.get("state") == "failed":
                self.known_jobs.pop(job["id"], None)
            else:
                self.known_jobs[job["id"]] = deepcopy(job)
            if job["state"] != "queued":
                self.waiting_native.discard(job["id"])

    def check(self, config):
        """写入前确认当前实例、开关和执行配置仍然有效。"""
        if (self.stop.is_set() or not getattr(self.plugin, "_enabled", False)
                or not getattr(self.plugin, "_sync_delete_enabled", False)
                or fingerprint(config_for(self.plugin)) != fingerprint(config)):
            raise DeleteRejected("同步删除已停止或配置发生变化")

    def _duplicate(self, jobs, event, key):
        """在队列锁内合并同次删除；已开始、失败或重试中的任务不再换源。"""
        now = time()
        pending = []
        for job_id in self.webhooks.keys() - jobs.keys():
            del self.webhooks[job_id]
        for job_id, row in jobs.items():
            if row["state"] in TERMINAL_STATES and now - row["updated_at"] >= DEDUP_SECONDS:
                continue
            previous = self.webhooks.get(job_id)
            if previous is None or event.get("channel") != "emby":
                if row["event_key"] == key:
                    return job_id
                continue
            if not same_deletion(previous, event):
                continue
            if previous.get("event") == event.get("event"):
                if row["event_key"] == key or now - row["updated_at"] < DEDUP_SECONDS:
                    return job_id
                continue
            if event.get("event") != "deep.delete" or job_id not in self.waiting_native:
                return job_id
            pending.append(job_id)
        if not pending:
            return None

        return self._promote_pending(pending, event, key, now)

    def _promote_pending(self, pending, event, key, now):
        """一份神医版本清单可能覆盖多个排队项，按入队时间选择主任务。"""
        pending.sort(key=lambda job_id: self.known_jobs[job_id]["created_at"])
        primary = pending[0]
        for job_id in pending:
            job = deepcopy(self.known_jobs[job_id])
            if job_id == primary:
                job.update(event=event, event_key=key, updated_at=now)
            else:
                job.update(state="skipped", skip_reason=f"已合并到神医深度删除 {primary}", updated_at=now)
            self.save(job)
            self.waiting_native.discard(job_id)
            if job_id != primary:
                self.merged_queue_items.add(job_id)
        self.webhooks[primary] = event
        logger.info(f"同步删除已采用神医深度删除 [{primary}]：路径 {len(event['paths'])} 项")
        return primary

    def submit(self, event, *, job_id=None, plan=None):
        """先记录删除意图，再将新事件或可重试任务加入队列。"""
        with self.lock:
            config = config_for(self.plugin)
            self.check(config)
            jobs = self.store.summaries()
            if job_id:
                job = self.store.get(job_id)
                reason = retry_rejection(job, config)
                if reason:
                    raise DeleteRejected(reason)
            else:
                event = dict(event)
                event.setdefault("plan_version", PLAN_VERSION)
                event.setdefault("config_fingerprint", fingerprint(config))
                if (event["plan_version"] != PLAN_VERSION or event["config_fingerprint"] != fingerprint(config)
                        or (plan and plan.get("config_fingerprint") != fingerprint(config))):
                    raise DeleteRejected("事件受理期间配置或计划版本发生变化")
                key = event_key(event)
                duplicate = self._duplicate(jobs, event, key)
                if duplicate:
                    return duplicate
                if sum(row["state"] not in TERMINAL_STATES for row in jobs.values()) >= MAX_PENDING:
                    raise DeleteRejected("未完成记录已达上限，请先处理失败任务")
                job = {"id": uuid4().hex, "event_key": key, "event": event, "plan": deepcopy(plan),
                       "created_at": time(), "records_done": [], "sources_marked": []}
            job.update(state="queued", error="", updated_at=time(), needs_review=False,
                       auto_retry_count=0, auto_retry_limit=len(self.retry_delays))
            job.pop("auto_retry_at", None)
            job.pop("skip_reason", None)
            self.save(job, new_task=not bool(job_id))
            if not job_id and event.get("channel") == "emby" and event.get("event") in {"deep.delete", "library.deleted"}:
                self.webhooks[job["id"]] = event
                if event["event"] == "library.deleted":
                    self.waiting_native.add(job["id"])
            try:
                self.queue.put_nowait(job["id"])
            except Full as error:
                job.update(state="failed", error="执行队列已满")
                self.save(job)
                raise DeleteRejected("执行队列已满") from error
            action = "重试已受理" if job_id else "已受理"
            logger.info(f"同步删除{action} {_log_target(job)}：路径 {len(job['event']['paths'])} 项，等待执行")
            return job["id"]

    @observed("sync_delete", runtime=True)
    def execute(self, job, adapter=None):
        """把已受理任务交给分阶段执行器，队列层保留失败结算职责。"""
        config = config_for(self.plugin)
        adapter = adapter or SyncDeleteAdapter(self.plugin, config)
        return DeleteExecutor(self, job, config, adapter, build_plan, logger).run()

    def _side_effect_rejection(self, job):
        """保护读取失败也保留人工处理，绝不把未知解释为空。"""
        try:
            blocks = self.plugin.get_data(BLOCKS_KEY)
            return side_effect_rejection(job, {} if blocks is None else blocks)
        except Exception:  # noqa: BLE001 -- 保护状态未知必须阻止自动结案和重放。
            return "任务保护读取失败，请人工核验执行明细"

    def _schedule_retry(self, job, reason):
        """在操作锁释放后登记等待，单个可取消调度线程处理全部到期任务。"""
        if self._side_effect_rejection(job):
            return False
        count = job.get("auto_retry_count", 0)
        job.update(auto_retry_limit=len(self.retry_delays), auto_retry_reason=reason)
        if count >= len(self.retry_delays):
            return False
        delay = self.retry_delays[count]
        job.update(state="retry_wait", error=reason, needs_review=False,
                   auto_retry_count=count + 1, auto_retry_at=time() + delay, updated_at=time())
        self.save(job)
        with self.lock:
            if self.stop.is_set():
                return True
            self.retry_due[job["id"]] = monotonic() + delay
            if self.retry_thread is None or not self.retry_thread.is_alive():
                self.retry_thread = Thread(target=self._retry_loop,
                                           name=f"{self.plugin.__class__.__name__}-sync-delete-retry", daemon=True)
                self.retry_thread.start()
        return True

    def _retry_loop(self):
        """等待直接绑定 stop；不持有操作锁，也不在持有队列锁时等待。"""
        try:
            while not self.stop.is_set():
                with self.lock:
                    due = [job_id for job_id, deadline in self.retry_due.items() if deadline <= monotonic()]
                    for job_id in due:
                        job = self.store.get(job_id)
                        if not job or job.get("state") != "retry_wait":
                            self.retry_due.pop(job_id, None)
                            continue
                        if self.stop.is_set():
                            break
                        job.update(state="queued", updated_at=time())
                        job.pop("auto_retry_at", None)
                        self.save(job)
                        try:
                            self.queue.put_nowait(job_id)
                        except Full:
                            job.update(state="retry_wait", updated_at=time())
                            self.save(job)
                            self.retry_due[job_id] = monotonic() + 0.1
                        else:
                            self.retry_due.pop(job_id, None)
                    delay = min((max(0.0, deadline - monotonic()) for deadline in self.retry_due.values()), default=0.1)
                self.stop.wait(min(0.1, delay))
        except Exception as error:  # noqa: BLE001 -- 调度存储失败停止旧运行时，重载人工恢复。
            self.stop.set()
            logger.error(f"同步删除自动重试调度停止：{type(error).__name__}")
        finally:
            with self.lock:
                self.retry_due.clear()

    def run(self):
        """串行消费删除任务并保留故障阶段，停止时退出后续操作。"""
        while not self.stop.is_set():
            try:
                job_id = self.queue.get(timeout=0.5)
            except Empty:
                continue
            job = None
            needs_review = False
            try:
                # 已合并的队列项跳过等待。等待期间仍可收到新的神医通知。
                with self.lock:
                    merged = job_id in self.merged_queue_items
                if not merged and self.stop.wait(self.settle_delay):
                    continue
                guard = operation_lock(self.plugin)
                acquired = False
                while not self.stop.is_set():
                    acquired = guard.acquire(timeout=0.5)
                    if acquired:
                        break
                if not acquired:
                    continue
                try:
                    # 先在准入锁内结束等待，再读持久化快照，避免升级与执行拿到不同事件。
                    with self.lock:
                        if job_id in self.merged_queue_items:
                            self.merged_queue_items.remove(job_id)
                            continue
                        self.waiting_native.discard(job_id)
                    try:
                        job = self.store.get(job_id)
                    except Exception as first_error:  # noqa: BLE001 -- retry one transient detail read before stopping.
                        logger.warning(f"同步删除任务读取失败，短暂重读 [{job_id}]：{type(first_error).__name__}")
                        if self.stop.wait(0.05):
                            continue
                        try:
                            job = self.store.get(job_id)
                        except Exception as second_error:  # retain the unresolved queue and expose runtime failure.
                            known = self.known_jobs.get(job_id)
                            if known is None:
                                raise DeleteRejected(
                                    f"同步删除任务详情持续不可读（{type(second_error).__name__}），保留未决队列"
                                ) from second_error
                            job = deepcopy(known)
                            raise DeleteRejected(
                                f"任务详情持续不可读（{type(second_error).__name__}），保留已确认检查点供复核"
                            ) from second_error
                    if job:
                        if job.get("auto_retry_count"):
                            config = config_for(self.plugin)
                            self.check(config)
                            rejection = retry_rejection(dict(job, state="failed"), config)
                            if rejection:
                                raise DeleteRejected(rejection)
                        self.execute(job)
                finally:
                    guard.release()
            except Exception as error:  # noqa: BLE001 -- 外部适配器故障必须结算为可重试任务。
                if job:
                    message = str(error) if isinstance(error, DeleteRejected) else f"外部操作未完成：{type(error).__name__}"
                    try:
                        if isinstance(error, DeleteSkipped):
                            rejection = self._side_effect_rejection(job)
                            needs_review = bool(rejection)
                            if not rejection:
                                job.update(state="skipped", skip_reason=message, error="",
                                           needs_review=False, updated_at=time())
                                job.pop("auto_retry_at", None)
                                self.save(job)
                                logger.info(f"同步删除无需处理 {_log_target(job)}：{message}")
                            else:
                                message += f"；{rejection}"
                                job.update(state="failed", error=message, needs_review=True, updated_at=time())
                                job.pop("auto_retry_at", None)
                                self.save(job)
                                logger.warning(f"同步删除需人工核验 {_log_target(job)}：{message}")
                        elif (isinstance(error, DeleteRetryable) or not isinstance(error, DeleteRejected)) \
                                and not self.stop.is_set() and self._schedule_retry(job, message):
                            needs_review = False
                            logger.info(f"同步删除等待自动重试 {_log_target(job)}："
                                        f"{job['auto_retry_count']}/{job['auto_retry_limit']}，{message}")
                        else:
                            transient = isinstance(error, DeleteRetryable) or not isinstance(error, DeleteRejected)
                            rejection = self._side_effect_rejection(job)
                            retries_exhausted = bool(job.get("auto_retry_limit", len(self.retry_delays))) and transient \
                                and job.get("auto_retry_count", 0) >= job.get("auto_retry_limit", len(self.retry_delays))
                            needs_review = (not transient) or bool(rejection) or retries_exhausted
                            if rejection:
                                message += f"；{rejection}"
                            if transient:
                                message += f"；已自动重试 {job.get('auto_retry_count', 0)} 次"
                            job.update(state="failed", error=message, needs_review=needs_review, updated_at=time())
                            job.pop("auto_retry_at", None)
                            self.save(job)
                            logger.warning(f"同步删除未完成 {_log_target(job)}：{message}")
                    except Exception as storage_error:  # noqa: BLE001 -- 持久化故障保留原记录并停止 worker。
                        self.stop.set()
                        logger.error(f"同步删除状态保存失败 [{job_id}]：{type(storage_error).__name__}")
                else:
                    self.error = f"同步删除任务详情读取失败，保留未决队列（{type(error).__name__}）"
                    self.stop.set()
                    logger.error(f"同步删除 worker 停止，任务保持未决 [{job_id}]：{type(error).__name__}")
            finally:
                self.queue.task_done()
            if (job and job.get("state") in {"completed", "failed"} and not self.stop.is_set()
                    and getattr(self.plugin, "_sync_delete_notify", False)):
                try:
                    send_card(self.plugin, _result_card(job, needs_review=needs_review), stopped=self.stop.is_set)
                except Exception as error:  # noqa: BLE001 -- 通知失败不改变已核验的删除结果。
                    logger.warning(f"同步删除通知失败：{type(error).__name__}")


def dismiss_all(plugin, expected_revisions, actor):
    """共用 worker 操作锁和运行时锁，批量处理不能与实体执行竞争。"""
    guard = operation_lock(plugin)
    if not guard.acquire(blocking=False):
        raise DeleteRejected("有任务正在处理，请稍后刷新")
    try:
        runtime = getattr(plugin, "_sync_delete_runtime", None)
        if runtime:
            with runtime.lock:
                return runtime.store.dismiss_all(expected_revisions, actor)
        return DeleteJobStore(plugin).dismiss_all(expected_revisions, actor)
    finally:
        guard.release()


def start_runtime(plugin):
    """仅启用时启动一个 worker；旧线程未退出则不创建第二个执行器。"""
    with _INIT_LOCK:
        old = getattr(plugin, "_sync_delete_runtime", None)
        if old and old.thread and old.thread.is_alive():
            raise DeleteRejected("旧同步删除线程尚未退出")
        runtime = DeleteRuntime(plugin)
        for job in runtime.store.reconcile().values():
            if (job.get("event") or {}).get("event") in {"deep.delete", "library.deleted"}:
                runtime.webhooks[job["id"]] = job["event"]
            if job["state"] in {"queued", "running", "retry_wait"}:
                job.update(state="failed", error="重载后保留未决任务，请核验后重试",
                           needs_review=True, updated_at=time())
                runtime.save(job)
        # 历史通知和待核验任务恢复完成后再开放新事件准入。
        plugin._sync_delete_runtime = runtime
        if getattr(plugin, "_enabled", False) and getattr(plugin, "_sync_delete_enabled", False):
            mappings(config_for(plugin))
            SourcePaths(config_for(plugin))
            runtime.thread = Thread(target=runtime.run, name=f"{plugin.__class__.__name__}-sync-delete", daemon=True)
            runtime.thread.start()
            logger.info(f"同步删除执行器已启动：保留 {len(runtime.store.summaries())} 条历史，等待 Emby 删除通知")


def stop_runtime(plugin, join_timeout=5.0):
    """关闭准入，当前操作返回后旧 worker 不再继续下一项删除。"""
    runtime = getattr(plugin, "_sync_delete_runtime", None)
    if runtime:
        runtime.stop.set()
        if runtime.retry_thread and runtime.retry_thread is not current_thread():
            runtime.retry_thread.join(timeout=max(0.0, float(join_timeout)))
        if runtime.thread and runtime.thread is not current_thread():
            runtime.thread.join(timeout=max(0.0, float(join_timeout)))


def receive_webhook(plugin, event):
    """将允许的 Emby 删除通知投递给当前实例的持久队列。"""
    if not getattr(plugin, "_enabled", False) or not getattr(plugin, "_sync_delete_enabled", False):
        return {"accepted": False, "reason": "disabled"}
    try:
        data = getattr(event, "event_data", None) or {}
        event_type = text(data.get("event") if isinstance(data, dict) else getattr(data, "event", "")).lower()
        if event_type not in {"deep.delete", "library.deleted"}:
            return {"accepted": False, "reason": "event_not_selected"}
        config = config_for(plugin)
        if event_type == "library.deleted" and not text(config["sync_delete_local_paths"]):
            return {"accepted": False, "reason": "local_only"}
        snapshot = event_snapshot(data)
        if snapshot["channel"] != "emby":
            return {"accepted": False, "reason": "not_emby"}
        configured = mappings(config)
        if not any(within(path, item["emby"]) for path in snapshot["paths"] for item in configured):
            return {"accepted": False, "reason": "path_not_mapped"}
        if event_type == "library.deleted" and not local_fallback(snapshot, config):
            return {"accepted": False, "reason": "local_only"}
        snapshot["config_fingerprint"] = fingerprint(config)
        runtime = getattr(plugin, "_sync_delete_runtime", None)
        if runtime is None or runtime.stop.is_set():
            raise DeleteRejected("同步删除执行器未运行")
        return {"accepted": True, "job_id": runtime.submit(snapshot)}
    except DeleteRejected as error:
        logger.warning(f"同步删除未受理：{error}")
        return {"accepted": False, "reason": str(error)}
