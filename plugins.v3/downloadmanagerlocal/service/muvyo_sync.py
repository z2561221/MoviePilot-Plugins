"""Muvyo 联动：重整仅处理旧 MV 资源，神医删除仅核验外部结果。"""

import hashlib
from pathlib import PurePosixPath
from time import time

from app.sdk.logging import logger

from ..adapter.muvyo import Muvyo
from ..adapter.sync_delete import SyncDeleteAdapter, library_histories
from ..model.source_paths import SourcePaths
from ..model.sync_delete import (
    MAX_PENDING,
    MEDIA_EXTENSIONS,
    PLAN_VERSION,
    DeleteRejected,
    DeleteRetryable,
    fingerprint,
    mapped_scope,
    mappings,
    text,
    within,
)
from ..utils.operation_errors import STORAGE_ERRORS

WAIT_SECONDS = 120
RETRY_DELAYS = (2, 4, 8, 15, 20, 25, 30, 30)


def _field(value, key):
    """兼容宿主事件模型和字典。"""
    return value.get(key) if isinstance(value, dict) else getattr(value, key, None)


def _paths(target, config):
    """只由唯一四段映射反推双路径，复用原排除目录校验。"""
    source_paths = SourcePaths(config)
    target = PurePosixPath(source_paths.checked_library(target))
    if target.suffix.lower() not in MEDIA_EXTENSIONS - {".strm"}:
        return None
    roots = [m for m in mappings(config) if m["library"] and within(target, m["library"], strict=True)]
    if not roots:
        return None
    if len(roots) != 1:
        raise DeleteRejected("本地整理目录对应多个 MV 映射")
    mapping = roots[0]
    relative = target.relative_to(mapping["library"])
    scope = mapped_scope(str(PurePosixPath(mapping["emby"]) / relative), config)
    if scope.get("library_path") != str(target):
        raise DeleteRejected("MV 整理目标映射冲突")
    strm = mapped_scope(str(PurePosixPath(scope["emby_path"]).with_suffix(".strm")), config)
    return {"cloud": scope["target_path"], "strm": strm["local_path"], "library": str(target)}


def _record(rows, paths):
    """不按标题或文件名猜版本，必须整条路径一对一对应。"""
    if not rows:
        raise DeleteRetryable("等待 MV 生成新版 STRM")
    row = rows[0]
    if (len(rows) != 1 or row.get("source_path") != paths["cloud"] or row.get("strm_path") != paths["strm"]
            or row.get("storage_type") != "115" or not row.get("storage_slug") or not row.get("pick_code")):
        raise DeleteRejected("MV STRM 归属不唯一或路径冲突")
    return row


def _event(rows, paths, storage):
    """缺失事件可走历史资源分支，存在但无明确归属则拒绝。"""
    if not rows:
        return None
    row = rows[0]
    if (len(rows) != 1 or row.get("storage_slug") != storage or row.get("storage_type") != "115"
            or row.get("dest_path") != paths["cloud"] or row.get("strm_path") != paths["strm"]
            or row.get("status") != "processed" or row.get("is_directory") is not False
            or row.get("mode") not in {"move", "copy"} or row.get("file_path") != paths["library"]):
        raise DeleteRejected("MV 监控事件归属冲突")
    return row["id"]


def _snapshot(mv, paths, *, previous=None):
    """关联云端 ID、取件码摘要、记录和监控事件；不保存原始播放内容。"""
    cloud, strm = paths["cloud"], paths["strm"]
    row = _record(mv.matching(cloud, strm), paths)
    storage = row["storage_slug"]
    status = mv.cloud_status(strm)
    records = status["records"]
    if (status.get("strm_exists") is not True or status.get("matched") is not True
            or len(records) != 1 or records[0].get("id") != row["id"]
            or records[0].get("pick_code") != row["pick_code"] or records[0].get("source_path") != cloud):
        raise DeleteRetryable("等待 MV 的 STRM 文件与记录一致")
    info = mv.file(storage, cloud)
    if not info or info["pick_code"] != row["pick_code"]:
        raise DeleteRetryable("等待 MV 上传完成并核对 115 取件码")
    events = mv.matching(cloud, strm, monitor=True)
    if previous:
        events = [event for event in events if event["id"] != previous["event_id"]]
    return dict(paths, storage=storage, file_id=text(info["file_id"]), size=info.get("size"),
                pick_digest=hashlib.sha256(row["pick_code"].encode()).hexdigest(), record_id=row["id"],
                event_id=_event(events, paths, storage))


def _require_absent(mv, old):
    """已绑定的 115 文件和 STRM 双路径都须为空，错误或新身份绝不视作已删除。"""
    cloud, strm = old["cloud"], old["strm"]
    info = mv.file(old["storage"], cloud)
    if info:
        if text(info["file_id"]) != old["file_id"]:
            raise DeleteRejected("同路径已出现新版 115 文件")
        raise DeleteRetryable("MV 旧 115 文件仍在")
    mv.verify_id_absent(old)
    records = mv.matching(cloud, strm)
    if records:
        row = _record(records, old)
        if row["storage_slug"] != old["storage"] or (old.get("record_id") and row["id"] != old["record_id"]):
            raise DeleteRejected("同路径已出现新版 STRM 记录")
        raise DeleteRetryable("等待 MV 移除旧 STRM 记录")
    status = mv.cloud_status(strm)
    if (status.get("strm_exists") is not False or status.get("matched") is not False
            or status.get("reason") != "not_found" or status["records"]):
        raise DeleteRetryable("MV 尚未确认原 STRM 已消失")


def _new_version(mv, event, config):
    """新版须有独立落地证据，防止将同路径仍可见的旧文件误认作新版。"""
    old = event["old"]
    paths = _paths(event["paths"][0], config)
    if not paths:
        raise DeleteRejected("新版已不在 MV 映射内")
    new = _snapshot(mv, paths, previous=old)
    if new["storage"] != old["storage"]:
        raise DeleteRejected("新旧 MV 存储账号不一致")
    if event.get("size") and new["size"] != event["size"]:
        raise DeleteRetryable("等待新版 115 文件大小与本次整理一致")
    if new["event_id"] and new["event_id"] <= (old["event_id"] or 0):
        raise DeleteRejected("新版监控事件早于旧版，需人工核对")
    if new["record_id"] == old["record_id"] and new["file_id"] == old["file_id"] and not new["event_id"]:
        raise DeleteRetryable("等待新版 115 文件或 STRM 身份变化")
    return new


def _check_transfer(adapter, event, config):
    """旧源必须仍由本次新版独占，旧目标不能已交给别的整理记录。"""
    target = event["paths"][0]
    rows = adapter.histories(source=event["source"])
    sources = SourcePaths(config)
    if (len(rows) != 1 or rows[0].get("dest_storage") != "local"
            or sources.checked_library(rows[0].get("dest")) != target
            or (event.get("history_id") and rows[0]["id"] != event["history_id"])):
        raise DeleteRejected("重整后的 MP 整理记录已变化，需人工核对")
    previous = event["old"]["library"]
    if any(row["id"] != rows[0]["id"] and text(row.get("dest_storage") or "local") == "local"
           and sources.normalize_library(row.get("dest")) == previous
           for row in library_histories(adapter, sources, previous)):
        raise DeleteRejected("旧整理目标已有其它记录引用")


def _verify_cleanup(mv, event, config, new, shared):
    """写后只回读，结果未知时也禁止再次发送删除请求。"""
    old = event["old"]
    if old["event_id"] and any(row["id"] == old["event_id"]
                               for row in mv.matching(old["cloud"], old["strm"], monitor=True)):
        raise DeleteRejected("MV 尚未确认旧监控事件清理结果")
    if not shared:
        _require_absent(mv, old)
    if _new_version(mv, event, config) != new:
        raise DeleteRejected("MV 新版身份在清理期间变化")


def cleanup_reorganized(runtime, job, config, adapter):
    """独立结算重整任务，永远不调用本地删除、暂停或移种阶段。"""
    event = job["event"]
    runtime.check(config)
    if (event.get("snapshot_error") or not config.get("sync_delete_mv_enabled") or event.get("plan_version") != PLAN_VERSION
            or event.get("config_fingerprint") != fingerprint(config) or not event.get("old")):
        raise DeleteRejected(event.get("snapshot_error") or "MV 旧资源快照失效")
    old = event["old"]
    mv = Muvyo(runtime.plugin, config, job["mv_deadline"])
    if mv.identity != event["connection"]:
        raise DeleteRejected("MV 连接已变化，保留旧资源")
    _check_transfer(adapter, event, config)
    new = _new_version(mv, event, config)
    shared = old["cloud"] == new["cloud"] or old["strm"] == new["strm"]
    if job.get("side_effects_started"):
        if new != job.get("mv_new"):
            raise DeleteRejected("MV 写入后新版身份变化，需人工核对")
        _verify_cleanup(mv, event, config, new, shared)
        return "已回读确认 MV 清理结果"
    if shared:
        events = mv.matching(old["cloud"], old["strm"], monitor=True)
        remaining = [e for e in events if e["id"] != new["event_id"]]
        if not remaining:
            return "新版复用路径，已保留新版 STRM"
        if _event(remaining, old, old["storage"]) != old["event_id"]:
            raise DeleteRejected("共享路径的旧事件归属已变化")
        result = "新版复用路径，仅清理旧监控事件"
    else:
        if new["file_id"] == old["file_id"] or new["record_id"] == old["record_id"]:
            raise DeleteRejected("新旧资源共享实体，需人工核对")
        if not mv.matching(old["cloud"], old["strm"]) and not mv.file(old["storage"], old["cloud"]):
            _require_absent(mv, old)
            if _new_version(mv, event, config) != new:
                raise DeleteRejected("MV 洗版后新版身份变化")
            return "MV 已完成洗版，旧资源已消失"
        if _snapshot(mv, _paths(old["library"], config)) != old:
            raise DeleteRejected("MV 旧资源身份变化")
        if not old["event_id"]:
            mv.preview(old)
            if _snapshot(mv, _paths(old["library"], config)) != old:
                raise DeleteRejected("MV 预览后旧文件或监控归属变化")
        result = "已清理旧监控事件和资源" if old["event_id"] else "已按预览清理历史资源"
    if _new_version(mv, event, config) != new:
        raise DeleteRejected("MV 清理前新版身份变化")
    _check_transfer(adapter, event, config)
    mv.check()
    runtime.check(config)
    if time() >= job["mv_deadline"]:
        raise DeleteRejected("MV 等待超时，保留旧资源")
    job.update(side_effects_started=True, mv_new=new, side_effect_operation="mv_delete_pending")
    runtime.save(job)
    runtime.check(config)
    mv.delete(old, new)
    _verify_cleanup(mv, event, config, new, shared)
    return result


def _history_target(scope, records, source_paths):
    """只允许一个确切的整理版本，无 ID 的本地整理记录由 MV 回执补足。"""
    matches = []
    for row in records:
        dest = PurePosixPath(row["dest"])
        if scope["library"] and row.get("dest_storage") == "local":
            normalized = source_paths.checked_library(row["dest"])
            if not within(normalized, scope["library"], strict=True):
                continue
            dest = PurePosixPath(scope["target"]) / PurePosixPath(normalized).relative_to(scope["library"])
        elif row.get("dest_storage") != scope["storage"]:
            continue
        if str(dest.with_suffix(".strm")) == scope["target_path"]:
            file_id = (row.get("dest_fileitem") or {}).get("fileid") if row.get("dest_storage") != "local" else None
            matches.append((str(dest), text(file_id)))
    if len(matches) != 1:
        raise DeleteRejected("MV 删除无法唯一定位整理版本")
    return matches[0]


def confirm_deep_delete(runtime, job, config, adapter):
    """每轮只查询一次，等待交还队列。回执与现场同时确认后才放行本地阶段。"""
    event = job["event"]
    if not config.get("sync_delete_mv_enabled") or event.get("channel") != "emby":
        return
    scopes = [mapped_scope(path, config) for path in event["paths"]]
    scopes = [scope for scope in scopes if scope["cloud"]]
    if not scopes:
        return
    if not job.get("mv_deadline"):
        raise DeleteRejected("MV 缺少本轮等待时限，请重新核验")
    if event.get("event") != "deep.delete" or job["plan"].get("cloud_files"):
        raise DeleteRejected("MV 联动只允许神医深度删除的本地阶段")
    if any(not scope["local_path"].lower().endswith(".strm") for scope in scopes):
        raise DeleteRejected("MV 需要逐文件 STRM 路径，不能按目录放行")
    mv = Muvyo(runtime.plugin, config, job["mv_deadline"])
    if job.setdefault("mv_connection", mv.identity) != mv.identity:
        raise DeleteRejected("MV 连接已变化，请人工核对")
    paths = {scope[key] for scope in scopes for key in ("local_path", "emby_path")}
    receipts = mv.receipts(paths, job["created_at"] - 10)
    identities = job.setdefault("mv_targets", {})
    source_paths = SourcePaths(config)
    for scope in scopes:
        strm = scope["local_path"]
        cloud, history_id = _history_target(scope, job["plan"]["records"], source_paths)
        rows = [r for r in receipts if r["path"] in {strm, scope["emby_path"]}]
        if not rows:
            raise DeleteRetryable("等待 MV 接收对应的 media_del 通知")
        if len(rows) != 1:
            raise DeleteRejected("MV 删除回执不唯一")
        receipt = rows[0]
        if receipt["status"] in {"failed", "skipped", "skipped_self_delete"}:
            raise DeleteRejected("MV 删除失败或已跳过，保留本地源文件与任务")
        if receipt["status"] != "deleted":
            raise DeleteRetryable("等待 MV 处理删除通知")
        if (receipt["type"] != "115" or receipt["cloud"] != cloud or receipt["strm"] != strm
                or not receipt["storage"] or not receipt["file_id"].isdecimal() or not int(receipt["file_id"])
                or (history_id and receipt["file_id"] != history_id)
                or (event.get("item_id") and receipt["item_id"] != event["item_id"])):
            raise DeleteRejected("MV 删除回执与原资源身份不一致")
        if identities.setdefault(strm, receipt) != receipt:
            raise DeleteRejected("MV 删除目标在等待期间发生变化")
        _require_absent(mv, receipt)
        if adapter.lookup("local", strm, scope["local"]) is not None:
            raise DeleteRejected("同路径 STRM 已重新出现")
    mv.check()
    runtime.check(config)
    if time() >= job["mv_deadline"]:
        raise DeleteRejected("MV 确认超过 120 秒，保留本地文件与任务")
    job["mv_result"] = "MV 已确认旧 115 文件和 STRM 消失"
    runtime.save(job)


class TransferSnapshots:
    """按实例保留四段映射的源与目标。MP 手动重整可能在拦截前已移除旧历史。"""

    def __init__(self, runtime, config):
        """只预读映射内的 MP 历史，MV 查询延迟到当前源确实开始重整时。"""
        self.runtime = runtime
        self.config = config
        self.targets = {}
        self.pending = {}
        self.sources = SourcePaths(config)
        adapter = SyncDeleteAdapter(runtime.plugin, config)
        for root in {m["library"] for m in mappings(config) if m["library"]}:
            for row in library_histories(adapter, self.sources, root, directory=True):
                if (row.get("src_storage") != "local" or row.get("dest_storage") != "local"
                        or not row.get("src") or not row.get("dest")):
                    continue
                dest = self.sources.normalize_library(row["dest"])
                if within(dest, root, strict=True):
                    source = self.sources.canonical(row["src"])
                    self.targets.setdefault(source, set()).add(dest)

    def capture(self, event):
        """写入前冻结旧身份，快照失败只阻止联动，绝不取消宿主整理。"""
        data = event.event_data
        item = _field(data, "fileitem")
        if _field(data, "target_storage") != "local" or _field(item, "storage") != "local":
            return
        new = _paths(_field(data, "target_path"), self.config)
        if not new:
            return
        source = self.sources.checked(_field(item, "path"))
        with self.runtime.lock:
            self.pending = {key: item for key, item in self.pending.items() if time() - item["timestamp"] < 3600}
            targets = self.targets.get(source, set()).copy()
            if not targets:
                return
            key = (source, new["library"])
            if len(self.pending) >= MAX_PENDING and key not in self.pending:
                raise DeleteRejected("MV 重整快照已达上限")
            entry = {"channel": "muvyo", "event": "transfer.complete", "source": source,
                     "paths": [new["library"]], "name": "MV 重整 · " + PurePosixPath(source).stem,
                     "timestamp": time(), "size": _field(item, "size"),
                     "config_fingerprint": fingerprint(self.config), "plan_version": PLAN_VERSION}
            if key in self.pending:
                entry["snapshot_error"] = "同一来源存在并发重整，请核对"
            self.pending[key] = entry
        try:
            if len(targets) != 1 or entry.get("snapshot_error"):
                raise DeleteRejected("MV 旧整理目标不唯一")
            previous = _paths(next(iter(targets)), self.config)
            if not previous:
                raise DeleteRejected("MV 原目标不在四段映射范围内")
            mv = Muvyo(self.runtime.plugin, self.config, time() + 20)
            old = _snapshot(mv, previous)
            if entry["size"] and old["size"] != entry["size"]:
                raise DeleteRejected("旧文件大小与重整来源不一致")
            if (old["cloud"] != new["cloud"] and old["strm"] != new["strm"]
                    and (mv.matching(new["cloud"], new["strm"]) or mv.file(old["storage"], new["cloud"]))):
                raise DeleteRejected("新目标在重整前已有其它资源")
            entry.update(old=old, connection=mv.identity)
        except DeleteRejected as error:
            entry["snapshot_error"] = str(error)
        except STORAGE_ERRORS:
            entry["snapshot_error"] = "MV 旧资源无法唯一核验，请人工核对"

    def complete(self, event):
        """仅同源、同目标的成功回执可消费一次旧快照；首次整理只建立对应关系。"""
        data = event.event_data
        result = _field(data, "transferinfo")
        item = _field(data, "fileitem") or _field(result, "fileitem")
        target = _field(result, "target_item")
        if (_field(result, "success") is not True or _field(item, "storage") != "local"
                or _field(target, "storage") != "local"):
            return
        source = self.sources.canonical(_field(item, "path"))
        dest = self.sources.normalize_library(_field(target, "path"))
        with self.runtime.lock:
            entry = self.pending.pop((source, dest), None)
            if _paths(dest, self.config):
                self.targets[source] = {dest}
            else:
                self.targets.pop(source, None)
            if entry:
                if time() - entry["timestamp"] >= 3600 or entry["size"] != _field(item, "size"):
                    entry["snapshot_error"] = "重整回执已过期或源文件变化"
                entry["history_id"] = _field(data, "transfer_history_id")
                self.runtime.submit(entry)


def transfer_event(plugin, event, *, before):
    """联动异常只提取类型，隔离转种调度与宿主原有整理流程。"""
    runtime = getattr(plugin, "_sync_delete_runtime", None)
    snapshots = getattr(runtime, "mv_transfers", None)
    if snapshots is None or runtime.stop.is_set():
        return
    try:
        runtime.check(snapshots.config)
        if before:
            snapshots.capture(event)
        else:
            snapshots.complete(event)
    except STORAGE_ERRORS as error:
        logger.warning(f"MV 重整联动未受理：{type(error).__name__}")
