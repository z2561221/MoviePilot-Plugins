"""同步删除只读规划：路径、文件身份、整理历史和转种辅种关系关联。"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from ..adapter.sync_delete import SyncDeleteAdapter, library_histories
from ..model.source_paths import SourcePaths
from ..model.sync_delete import (
    MAX_TARGETS,
    MEDIA_EXTENSIONS,
    PLAN_VERSION,
    SIDECAR_EXTENSIONS,
    DeleteRejected,
    DeleteSkipped,
    fingerprint,
    mapped_scope,
    path_text,
    text,
    within,
)
from .sync_delete_relations import related_nodes, relation_records
from .sync_delete_relations import snapshot_file as _snapshot_file


def _dest_matches(dest: str, target: str, file_scope: bool) -> bool:
    """仅匹配明确文件或目录边界内的实体，不按名称模糊扩展。"""
    if not file_scope:
        return within(dest, target, strict=True)
    if dest == target:
        return True
    if target.lower().endswith(".strm"):
        base = target[:-5]
        return dest == base or str(PurePosixPath(dest).with_suffix("")) == base
    return False


def _numbered_field_matches(value, expected, prefix: str) -> bool:
    """只从对应媒体字段读取完整季号或集号，避免部分数字命中。"""
    if expected in (None, "") or not str(expected).isdigit():
        return False
    raw = text(value)
    marked = re.findall(rf"{prefix}0*(\d+)", raw, re.IGNORECASE)
    values = marked or re.findall(r"(?<!\d)0*(\d+)(?!\d)", raw)
    return str(int(expected)) in {str(int(item)) for item in values}


def require_completed_task(task: dict) -> None:
    """只有下载完整且状态可信的任务才可进入关联删除计划。"""
    state = text(task.get("state")).replace("_", "").replace(" ", "").lower()
    incomplete_states = {
        "downloading", "forceddl", "stalleddl", "queueddl", "queued",
        "downloadpending", "seedpending", "checking", "checkingdl",
        "checkingup", "checkingresumedata", "checkpending",
        "missingfiles", "error", "unknown", "isolated",
    }
    if state in incomplete_states or text(task.get("state_category")).lower() in {"active", "queued", "checking", "error"}:
        raise DeleteSkipped("关联下载尚未完成或处于校验/缺失状态，保留任务")
    complete = task.get("complete")
    if complete is False:
        raise DeleteSkipped("关联下载尚未完成或处于校验/缺失状态，保留任务")
    category = text(task.get("state_category")).lower()
    if category:
        if category == "completed" and complete is not False:
            return
        if category == "paused" and state in {"stoppedup", "pausedup"} and complete is True:
            return
        raise DeleteSkipped("关联下载尚未完成或处于校验/缺失状态，保留任务")
    if complete is True:
        return
    total, downloaded = task.get("total_bytes"), task.get("downloaded_bytes")
    if isinstance(total, int) and not isinstance(total, bool) and total > 0 and \
            isinstance(downloaded, int) and not isinstance(downloaded, bool) and downloaded >= total:
        return
    if state in {"uploading", "forcedup", "stalledup", "seeding", "completed",
                 "stoppedup", "pausedup"}:
        return
    raise DeleteSkipped("关联下载尚未完成或处于校验/缺失状态，保留任务")


def _same_record_identity(current: dict, expected: dict) -> bool:
    fields = ("id", "src", "dest", "src_storage", "dest_storage", "downloader",
              "download_hash", "media_source", "media_id", "mode", "seasons", "episodes",
              "type", "title", "status")
    return (all(text(current.get(field)) == text(expected.get(field)) for field in fields)
            and current.get("src_fileitem") == expected.get("src_fileitem")
            and current.get("dest_fileitem") == expected.get("dest_fileitem"))


def check_history_plan(plan: dict, adapter, completed_record_ids=(), *, source_target=None, config=None) -> None:
    """重验原整理行身份，并拒绝云端或源文件新增的整理引用。"""
    record_ids = {record["id"] for record in plan.get("records", [])}
    completed = set(completed_record_ids)
    paths = SourcePaths(config if config is not None else getattr(adapter, "config", {}))
    for record in plan.get("records", []):
        if record["id"] in completed:
            continue
        matches = [row for row in adapter.histories(search=path_text(record.get("dest")))
                   if row.get("id") == record["id"]]
        if len(matches) != 1 or not _same_record_identity(matches[0], record):
            raise DeleteSkipped("整理记录身份已变化或无法唯一复核，停止旧删除任务")
    for target in plan.get("cloud_files", []):
        for row in adapter.histories(search=target["path"]):
            if (path_text(row.get("dest")) == target["path"]
                    and text(row.get("dest_storage") or "local") == target["storage"]
                    and row.get("id") not in record_ids):
                raise DeleteSkipped("网盘目标出现新增整理记录引用，停止旧任务重试")
    for target in ([source_target] if source_target else plan.get("source_files", [])):
        for row in library_histories(adapter, paths, target["path"]):
            if (text(row.get("dest_storage") or "local") == target["storage"]
                    and paths.normalize_library(row.get("dest")) == target["path"]
                    and row.get("id") not in record_ids):
                raise DeleteSkipped("本地目标出现新增整理记录引用，停止旧任务重试")
        for row in adapter.histories(source=target["path"]):
            if row.get("id") not in record_ids:
                raise DeleteSkipped("源文件出现新增整理记录引用，停止旧任务重试")


def _stems_related(left: str, right: str) -> bool:
    return left == right or left.startswith(right + ".") or right.startswith(left + ".")


def check_sidecar_references(plan: dict, adapter, *, target=None) -> None:
    """字幕/NFO 仍与未纳入删除计划的媒体版本同前缀时停止删除。"""
    files = plan.get("source_files", [])
    if target and PurePosixPath(target["path"]).suffix.lower() not in SIDECAR_EXTENSIONS:
        return
    media_paths = {item["path"] for item in files
                   if PurePosixPath(item["path"]).suffix.lower() in MEDIA_EXTENSIONS}
    for sidecar in ([target] if target else files):
        sidecar_path = PurePosixPath(sidecar["path"])
        if sidecar_path.suffix.lower() not in SIDECAR_EXTENSIONS:
            continue
        parent_path = str(sidecar_path.parent)
        parent = adapter.lookup("local", parent_path, sidecar["root"])
        if parent is None:
            continue
        for child in adapter.children(parent):
            child_path = path_text(child["path"])
            child_stem = PurePosixPath(child_path).stem
            if (child["type"] == "file" and child_path not in media_paths
                    and PurePosixPath(child_path).suffix.lower() in MEDIA_EXTENSIONS
                    and _stems_related(sidecar_path.stem, child_stem)):
                raise DeleteSkipped("字幕或 NFO 仍被其它保留媒体版本共用")


def build_source_reference_index(plan, adapter):
    """一次读取本批源文件的活动下载引用，供各执行检查点复用。"""
    nodes = {tuple(node) for node in plan.get("related_nodes", [])}
    index = {}
    for target in plan["source_files"]:
        if adapter.lookup("local", target["path"], target["root"]) is None:
            index[target["path"]] = set()
            continue
        index[target["path"]] = {
            (text(row.get("downloader")), text(row.get("download_hash")))
            for row in adapter.download_files(path=target["path"])
            if row.get("state") != 0
        }
    return {path: owners - nodes for path, owners in index.items()}


def check_source_download_references(plan, adapter, reference_index=None):
    """下载历史的同路径新引用不能被吸收为本次待删除对象。"""
    index = reference_index if reference_index is not None else build_source_reference_index(plan, adapter)
    for owners in index.values():
        if owners:
            raise DeleteSkipped("源文件已被其它下载引用，保留新下载")


def _matching_histories(adapter, target, storage, event, file_scope, library_paths=None):
    """只按明确存储、目标路径和媒体身份匹配整理记录。"""
    search = target[:-5] if target.lower().endswith(".strm") else target
    rows = library_histories(adapter, library_paths, search) if library_paths else adapter.histories(search=search)
    result = []
    for row in rows:
        if text(row.get("dest_storage") or "local") != storage:
            continue
        dest = library_paths.normalize_library(row.get("dest")) if library_paths else path_text(row.get("dest"))
        if not _dest_matches(dest, target, file_scope):
            continue
        if not file_scope and (text(row.get("media_id")) != event["media_id"]
                               or text(row.get("media_source")) != event["media_source"]):
            continue
        if event.get("media_id") and row.get("media_id") and (
                text(row["media_id"]) != event["media_id"] or text(row.get("media_source")) != event["media_source"]):
            continue
        if (event.get("kind") == "episode"
                and (text(row.get("media_id")) != text(event.get("media_id"))
                     or text(row.get("media_source")) != text(event.get("media_source"))
                     or not _numbered_field_matches(row.get("seasons"), event.get("season"), "S")
                     or not _numbered_field_matches(row.get("episodes"), event.get("episode"), "E"))):
            continue
        if event.get("kind") == "season" and f"S{int(event['season']):02d}" not in re.findall(r"S\d+", text(row.get("seasons"))):
            continue
        result.append(row)
    return result


def _bridge_file(adapter, row, scope, paths, *, cloud_enabled=True):
    """按明确目录和历史核验副本，仅开启网盘处理时读取云端实体。"""
    local_path = paths.checked_library(row["dest"])
    if not within(local_path, scope["library"], strict=True):
        raise DeleteRejected("本地整理副本越过映射范围")
    relative = PurePosixPath(local_path).relative_to(scope["library"])
    cloud_path = str(PurePosixPath(scope["target"]) / relative)
    library_root = scope["library"]
    parent_root = str(PurePosixPath(library_root).parent)
    root_item = adapter.lookup("local", library_root, parent_root)
    if root_item is None:
        local_file = {"storage": "local", "path": local_path, "root": parent_root,
                      "type": "file", "identity": None, "status": "absent"}
    else:
        local_file = _snapshot_file(adapter, "local", local_path, library_root)
    cloud_file = _snapshot_file(adapter, scope["storage"], cloud_path, scope["target"]) if cloud_enabled else None
    sizes = []
    if cloud_file is not None and cloud_file["status"] != "absent":
        sizes.append(cloud_file.get("size"))
    if local_file["status"] != "absent":
        sizes.append(local_file.get("size"))
    historical_size = (row.get("dest_fileitem") or {}).get("size")
    if historical_size is not None:
        sizes.append(historical_size)
    source_size = (row.get("src_fileitem") or {}).get("size")
    if source_size is not None:
        sizes.append(source_size)
    no_current_file = local_file["status"] == "absent" and (cloud_file is None or cloud_file["status"] == "absent")
    if (len(sizes) < 2 or (no_current_file and historical_size is None)
            or any(not isinstance(size, int) or size <= 0 for size in sizes) or len(set(sizes)) != 1):
        label = "网盘与本地整理副本" if cloud_enabled else "本地整理副本与历史"
        raise DeleteRejected(f"{label}大小无法一致核验，保留关联待确认")
    return local_file, cloud_path, cloud_file


def build_plan(plugin, event: dict, config: dict, adapter=None, *, preview=False) -> dict:
    """只读解析完整目标，任何歧义在执行文件操作之前返回。"""
    if event.get("channel") == "download":
        from .source_delete import build_source_plan
        return build_source_plan(plugin, event, config, adapter)
    adapter = adapter or SyncDeleteAdapter(plugin, config)
    selected = config.get("sync_delete_servers") or []
    available = adapter.servers()
    server = event.get("server")
    if not server:
        if len(available) != 1:
            raise DeleteRejected("通知未标明服务器，且当前存在多个 Emby 服务")
        server = available[0]
    if not selected or server not in selected or server not in available:
        raise DeleteSkipped("通知来源未在同步删除服务器范围内")
    scopes = [mapped_scope(path, config) for path in event["paths"]]
    plan = {"version": PLAN_VERSION, "server": server, "event": event, "config_fingerprint": fingerprint(config),
            "cloud_files": [], "source_files": [], "tasks": [], "records": [], "sources": []}
    cloud_enabled = config["sync_delete_cloud"] and not config.get("sync_delete_mv_enabled")
    records, cloud, library_files = {}, {}, {}
    paths = SourcePaths(config)
    for scope in scopes:
        waiting_for_mv = scope["cloud"] and config.get("sync_delete_mv_enabled")
        if not preview and not waiting_for_mv and adapter.lookup("local", scope["local_path"], scope["local"]) is not None:
            raise DeleteSkipped("媒体库文件尚未删除或已重新生成")
        target = scope["target_path"]
        file_scope = PurePosixPath(target).suffix.lower() in MEDIA_EXTENSIONS
        if not file_scope and not (event.get("media_source") and event.get("media_id")):
            raise DeleteRejected("目录删除通知缺少完整媒体身份")
        found = _matching_histories(adapter, target, scope["storage"], event, file_scope)
        bridge_targets, bridge_paths = {}, {}
        if scope.get("library"):
            bridged = _matching_histories(adapter, scope["library_path"], "local", event, file_scope, paths)
            if not found and not bridged:
                raise DeleteSkipped("显式映射的本地整理目录没有对应记录")
            for row in bridged:
                local_file, cloud_path, cloud_file = _bridge_file(
                    adapter, row, scope, paths, cloud_enabled=cloud_enabled,
                )
                if config["sync_delete_source"]:
                    library_files[local_file["path"]] = local_file
                bridge_paths[row["id"]] = cloud_path
                if cloud_file is not None:
                    bridge_targets[row["id"]] = cloud_file
            found.extend(bridged)
        targets_by_record = {row["id"]: bridge_paths.get(row["id"], row["dest"]) for row in found}
        if event.get("kind") == "episode" and not file_scope and not found:
            raise DeleteRejected("单集目录通知没有唯一整理记录，转人工复核")
        if event.get("kind") == "episode" and not file_scope and len(set(targets_by_record.values())) != 1:
            raise DeleteRejected("单集目录通知无法唯一定位整理目标，转人工复核")
        if file_scope and len(set(targets_by_record.values())) > 1:
            raise DeleteRejected("删除路径对应多个版本，需明确具体目标")
        for row in found:
            records[row["id"]] = row
        if scope["cloud"] and cloud_enabled:
            if not found and not config["sync_delete_force_cloud"]:
                raise DeleteSkipped("没有整理记录，且未开启按映射删除网盘文件")
            if not found and event.get("kind") == "season":
                raise DeleteRejected("无整理记录的季目录需逐集通知，不能扩大到整剧")
            targets = []
            if found:
                for row in found:
                    snap = bridge_targets.get(row["id"]) or _snapshot_file(adapter, scope["storage"], path_text(row["dest"]), scope["target"])
                    old_id = None if row["id"] in bridge_targets else (row.get("dest_fileitem") or {}).get("fileid")
                    if old_id and snap.get("fileid") and text(old_id) != text(snap["fileid"]):
                        raise DeleteSkipped("云端文件 ID 与整理记录不同，可能已被替换")
                    targets.append(snap)
            else:
                targets = [dict(item, status="pending") for item in adapter.media_targets(
                    scope["storage"], target, scope["target"], strm=file_scope)]
                if not file_scope:
                    identity_tag = "tmdbid" if event.get("media_source") == "themoviedb" else ""
                    if not identity_tag or not re.search(
                            rf"\[{identity_tag}={re.escape(event['media_id'])}\]", PurePosixPath(target).name):
                        raise DeleteRejected("无整理记录的目录需要明确媒体身份标记，不能扩大清理范围")
                if not targets:
                    raise DeleteRejected("无整理记录且未找到唯一云端实体，保留待确认")
            for item in targets:
                cloud[(item["storage"], item["path"])] = item
        elif not found:
            raise DeleteSkipped("没有对应的整理记录")
    plan["records"] = list(records.values())
    plan["cloud_files"] = list(cloud.values())
    source_paths, roots, known_roots, source_nodes = {}, set(), {}, {}
    source_record_snapshots = {}
    relationships = relation_records(plugin)
    if config["sync_delete_source"] or config["sync_delete_torrents"]:
        for row in plan["records"]:
            src = text(row.get("src"))
            if not src:
                continue
            if not text(row.get("downloader")) or not text(row.get("download_hash")):
                raise DeleteRejected("整理记录缺少原始下载器或 hash 身份")
            if text(row.get("src_storage") or "local") != "local":
                raise DeleteRejected("非本地下载源需要单独核验存储映射")
            src = paths.checked(src)
            source_root = adapter.source_root(src)
            # 其它保留的媒体库记录仍引用同一源文件时，不破坏其做种源。
            if any(ref["id"] not in records for ref in adapter.histories(source=src)):
                raise DeleteSkipped("源文件仍被其它保留的整理记录引用")
            source_paths[src] = _snapshot_file(adapter, "local", src, source_root)
            original_file = row.get("src_fileitem") or {}
            current_file = source_paths[src]
            if current_file["status"] != "absent":
                if original_file.get("size") is not None and current_file.get("size") != original_file["size"]:
                    raise DeleteSkipped("源文件大小与整理记录不一致，可能已被替换")
                stamp = original_file.get("modify_time_ns")
                identity = current_file.get("identity") or []
                if stamp and len(identity) == 4 and int(stamp) != identity[3]:
                    raise DeleteSkipped("源文件修改时间已变化")
            if config["sync_delete_source"]:
                plan["sources"].append(src)
            row_roots = set()
            row_identity = (text(row["downloader"]), text(row["download_hash"]))
            row_roots.add(row_identity)
            entries = adapter.download_files(path=src)
            for entry in entries:
                if (text(entry.get("download_hash")), text(entry.get("downloader"))) != (
                        row_identity[1], row_identity[0]):
                    continue
                if entry.get("downloader") and entry.get("download_hash"):
                    node = (text(entry["downloader"]), text(entry["download_hash"]))
                    row_roots.add(node)
                    if entry.get("savepath"):
                        known_roots[node] = paths.checked(entry["savepath"])
            if config["sync_delete_source"]:
                captured = source_record_snapshots.setdefault(src, {})
                for entry in entries:
                    if (entry.get("state") == 1
                            and (text(entry.get("downloader")), text(entry.get("download_hash"))) in row_roots):
                        captured[entry["id"]] = dict(entry)
            # The recorded source pair is authoritative; never infer another
            # downloader root from a matching hash suffix.
            roots.update(row_roots)
            source_nodes.setdefault(src, set()).update(row_roots)
    if roots:
        nodes = related_nodes(relationships, roots)
        plan["related_nodes"] = [list(node) for node in sorted(nodes)]
        hashes = {node[1] for node in nodes}
        plan["relations"] = {
            key: value for key, value in relationships.items()
            if (key.startswith("iyuu_") and key[5:] in hashes)
            or (key.startswith("iyuu_source_") and key[len("iyuu_source_"):] in hashes)
            or (isinstance(value, dict) and (text(value.get("to_download")), text(value.get("to_download_id"))) in nodes)
        }
        tasks = []
        for name, torrent_id in sorted(nodes):
            task = adapter.torrent(name, torrent_id)
            if task:
                tasks.append(task)
                known_roots[(name, torrent_id)] = task["save_path"]
        relative_paths, exact_paths = {}, {}
        for source, origin_nodes in source_nodes.items():
            group = related_nodes(relationships, origin_nodes)
            relative = set()
            for node in origin_nodes:
                save_root = known_roots.get(node)
                if save_root and within(source, save_root, strict=True):
                    relative.add(str(PurePosixPath(source).relative_to(save_root)))
            for node in group:
                relative_paths.setdefault(node, set()).update(relative)
                exact_paths.setdefault(node, set()).add(source)
        for task in tasks:
            require_completed_task(task)
            node = (task["downloader"], task["id"])
            matching = {path for path in task["files"] if path in exact_paths.get(node, set())}
            matching.update(path for path in task["files"]
                            if str(PurePosixPath(path).relative_to(task["save_path"])) in relative_paths.get(node, set()))
            if not matching:
                raise DeleteRejected("关联种子的文件路径无法与本次删除对应")
            for path in matching:
                if path not in source_paths:
                    if any(ref["id"] not in records for ref in adapter.histories(source=path)):
                        raise DeleteSkipped("转种副本仍被其它整理记录引用")
                    source_paths[path] = _snapshot_file(adapter, "local", path, adapter.source_root(path))
            remaining = []
            for path in task["files"]:
                if (path not in matching and PurePosixPath(path).suffix.lower() in MEDIA_EXTENSIONS
                        and adapter.lookup("local", path, adapter.source_root(path)) is not None):
                    remaining.append(path)
            task.update(action="pause" if remaining or not config["sync_delete_torrents"] else "remove",
                        status="pending", remaining=len(remaining), delete_files=sorted(matching))
            plan["tasks"].append(task)
    for path, item in library_files.items():
        if any(ref["id"] not in records for ref in adapter.histories(source=path)):
            raise DeleteSkipped("本地整理副本仍被其它保留记录引用")
        source_paths[path] = item
    # 同名字幕/NFO 只随其唯一媒体版本删除；其它保留版本共享时保留附件。
    media_sources = {path for path in source_paths
                     if PurePosixPath(path).suffix.lower() in MEDIA_EXTENSIONS}
    for source in list(media_sources) if config["sync_delete_source"] else []:
        parent = adapter.lookup("local", str(PurePosixPath(source).parent), source_paths[source]["root"])
        if parent:
            stem = PurePosixPath(source).stem
            children = adapter.children(parent)
            retained_media = {path_text(item["path"]) for item in children
                              if item["type"] == "file"
                              and PurePosixPath(path_text(item["path"])).suffix.lower() in MEDIA_EXTENSIONS
                              and path_text(item["path"]) not in media_sources}
            for child in children:
                child_path = path_text(child["path"])
                if (child["type"] == "file" and PurePosixPath(child_path).suffix.lower() in SIDECAR_EXTENSIONS
                        and PurePosixPath(child_path).stem == stem):
                    sidecar_stem = PurePosixPath(child_path).stem
                    if any(_stems_related(sidecar_stem, PurePosixPath(path).stem) for path in retained_media):
                        continue
                    source_paths[child_path] = _snapshot_file(adapter, "local", child_path, source_paths[source]["root"])
    plan["source_files"] = list(source_paths.values()) if config["sync_delete_source"] else []
    plan["source_record_snapshots"] = {path: list(rows.values()) for path, rows in source_record_snapshots.items()}
    check_sidecar_references(plan, adapter)
    check_source_download_references(plan, adapter)
    if len(plan["cloud_files"]) + len(plan["source_files"]) > MAX_TARGETS:
        raise DeleteRejected("待删除文件超过单次上限")
    return plan

