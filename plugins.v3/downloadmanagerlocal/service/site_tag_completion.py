"""标签补全扫描与复核执行；依赖由站点标签入口显式注入。"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from threading import Event

from transmission_rpc import TransmissionError

from ..utils.official_tag import role_tags
from ..utils.sensitive import sanitize_error
from ..utils.tag_cleanup import normalize_tags
from ..utils.torrent_adapter import get_hash, get_label
from .coordination import coordinated, operation_stopped

TAG_OPERATION_ERRORS = (AttributeError, LookupError, OSError, RuntimeError, TypeError, ValueError, TransmissionError)


@dataclass(frozen=True)
class CompletionHooks:
    expected_tags: Callable
    labels: Callable
    needs_history: Callable
    read_torrents: Callable
    torrent_name: Callable
    write_labels: Callable
    data_snapshot: Callable
    tracker_urls: Callable
    host_tags: Callable


def scan_completion(
    plugin,
    downloader_names: Iterable[str],
    *,
    stop_event: Event | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
    torrent_hashes: Iterable[str] | None = None,
    hooks: CompletionHooks,
) -> dict:
    """扫描所选 QB/TR 下载器中可由 tracker 或插件历史确认的缺失标签。"""
    names = list(dict.fromkeys(normalize_tags(downloader_names)))
    if not names:
        return {"code": 1, "msg": "请至少选择一个下载器", "downloaders": [], "errors": []}
    selected_hashes = {str(value).strip().casefold() for value in torrent_hashes or [] if str(value).strip()}

    source_name = getattr(plugin, "_fromdownloader", "")
    source_service = plugin.service_info(source_name) if source_name else None
    needs_history = hooks.needs_history(plugin, source_service)
    data_snapshot = hooks.data_snapshot(plugin) if needs_history else {}
    site_cache = {}
    transfer_cache = {}
    iyuu_cache = {}
    downloaders = []
    errors = []

    for downloader_name in names:
        if stop_event is not None and stop_event.is_set():
            break
        service = plugin.service_info(downloader_name)
        if not service:
            errors.append({"downloader": downloader_name, "message": "下载器不可用"})
            continue
        dl_type = str(getattr(service, "type", "") or "").lower()
        if dl_type not in {"qbittorrent", "transmission"}:
            errors.append({"downloader": downloader_name, "message": "仅支持 qBittorrent 与 Transmission 标签补全"})
            continue

        torrents, error = hooks.read_torrents(service.instance, ids=sorted(selected_hashes) if selected_hashes else None)
        if error:
            errors.append({"downloader": downloader_name, "message": error})
            continue

        if selected_hashes:
            torrents = [torrent for torrent in torrents if str(get_hash(torrent, dl_type)).casefold() in selected_hashes]
        grouped = {}
        tracker_unmatched = 0
        for index, torrent in enumerate(torrents, start=1):
            if stop_event is not None and stop_event.is_set():
                break
            torrent_hash = str(get_hash(torrent, dl_type) or "").strip()
            if not torrent_hash:
                continue
            try:
                trackers = hooks.tracker_urls(torrent, dl_type)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
                errors.append({
                    "downloader": downloader_name,
                    "message": "完整 Tracker 列表读取失败，该任务不参与官种判定",
                })
                continue
            current_tags = set(hooks.labels(get_label(torrent, dl_type)))
            expected = hooks.expected_tags(
                plugin,
                service.name or downloader_name,
                torrent,
                dl_type,
                source_service=source_service,
                site_cache=site_cache,
                transfer_cache=transfer_cache,
                iyuu_cache=iyuu_cache,
                data_snapshot=data_snapshot,
                tracker_urls=trackers,
            )
            if trackers and getattr(plugin, "_tag_enabled", True) and not expected["site"]:
                tracker_unmatched += 1
            for kind, tags in expected.items():
                pending = tags if kind == "official" and role_tags(current_tags) - hooks.host_tags() else tags - current_tags
                for tag in pending:
                    item = grouped.setdefault((kind, tag), {"kind": kind, "tag": tag, "hashes": set(), "samples": []})
                    item["hashes"].add(torrent_hash)
                    name = hooks.torrent_name(torrent, torrent_hash)
                    if name not in item["samples"] and len(item["samples"]) < 3:
                        item["samples"].append(name)
            if progress_callback is not None and (index == 1 or index % 50 == 0 or index == len(torrents)):
                progress_callback(f"扫描 {downloader_name}", index, len(torrents))

        tag_groups = [
            {
                "kind": item["kind"],
                "tag": item["tag"],
                "hashes": sorted(item["hashes"]),
                "count": len(item["hashes"]),
                "samples": item["samples"],
            }
            for item in sorted(grouped.values(), key=lambda value: (value["kind"], value["tag"].casefold()))
        ]
        downloaders.append({
            "name": downloader_name,
            "type": dl_type,
            "task_count": len(torrents),
            "missing_count": sum(item["count"] for item in tag_groups),
            "unmatched_tracker_count": tracker_unmatched,
            "tags": tag_groups,
        })

    cancelled = stop_event is not None and stop_event.is_set()
    return {
        "code": 2 if cancelled else (0 if downloaders else 1),
        "msg": "扫描已停止，当前结果不完整" if cancelled else ("扫描完成" if downloaders else "未能扫描所选下载器"),
        "downloaders": downloaders,
        "errors": errors,
    }


def execute_completion(
    plugin,
    repairs: Iterable[dict],
    *,
    stop_event: Event | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
    hooks: CompletionHooks,
) -> dict:
    """重新读取任务并验证来源，只追加确认且仍有效的缺失标签。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    requested = {}
    for item in list(repairs or [])[:1000]:
        if not isinstance(item, dict):
            continue
        downloader_name = str(item.get("downloader") or "").strip()
        tag = str(item.get("tag") or "").strip()
        kind = str(item.get("kind") or "").strip()
        hashes = list(dict.fromkeys(
            str(value or "").strip()
            for value in (item.get("hashes") or [])
            if str(value or "").strip()
        ))
        if not downloader_name or not tag or kind not in {"site", "transfer", "iyuu", "official"}:
            continue
        for torrent_hash in hashes:
            key = (downloader_name, torrent_hash)
            requested.setdefault(key, {}).setdefault(kind, set()).add(tag)

    if not requested:
        return {"code": 0, "msg": "没有待补全标签", "added": [], "skipped": [], "failed": []}

    source_name = getattr(plugin, "_fromdownloader", "")
    source_service = plugin.service_info(source_name) if source_name else None
    needs_history = hooks.needs_history(plugin, source_service)
    data_snapshot = hooks.data_snapshot(plugin) if needs_history else {}
    site_cache = {}
    transfer_cache = {}
    iyuu_cache = {}
    service_cache = {}
    added = []
    skipped = []
    failed = []
    total = len(requested)

    def stopped():
        """执行取消和插件重载均使当前批次后续写入失效。"""
        return operation_stopped(plugin, generation) or (stop_event is not None and stop_event.is_set())

    @coordinated(read_protection=False)
    def complete_target(owner, downloader_name, torrent_hash, by_kind):
        """每个目标在共享锁内回读、复核和写入，批次之间允许其它模块运行。"""
        if stopped():
            return
        if downloader_name not in service_cache:
            service_cache[downloader_name] = owner.service_info(downloader_name)
        service = service_cache[downloader_name]
        if not service or not getattr(service, "instance", None):
            failed.append({"downloader": downloader_name, "hash": torrent_hash, "message": "下载器不可用"})
            return
        dl_type = str(getattr(service, "type", "") or "").lower()
        if dl_type not in {"qbittorrent", "transmission"}:
            failed.append({"downloader": downloader_name, "hash": torrent_hash, "message": "下载器类型不支持"})
            return

        torrents, error = hooks.read_torrents(service.instance, ids=[torrent_hash])
        torrent = next((
            value for value in torrents
            if str(get_hash(value, dl_type) or "").casefold() == torrent_hash.casefold()
        ), None)
        if error or torrent is None:
            failed.append({"downloader": downloader_name, "hash": torrent_hash, "message": error or "任务不存在"})
            return

        try:
            expected = hooks.expected_tags(
                plugin,
                service.name or downloader_name,
                torrent,
                dl_type,
                source_service=source_service,
                site_cache=site_cache,
                transfer_cache=transfer_cache,
                iyuu_cache=iyuu_cache,
                data_snapshot=data_snapshot,
            )
        except TAG_OPERATION_ERRORS as err:
            failed.append({"downloader": downloader_name, "hash": torrent_hash, "message": f"核验标签来源失败: {sanitize_error(err)}"})
            return

        current_tags = hooks.labels(get_label(torrent, dl_type))
        current_set = set(current_tags)
        missing = set()
        replaced = set()
        rejected = []
        for kind, tags in by_kind.items():
            for tag in tags:
                if tag not in expected[kind]:
                    rejected.append(tag)
                else:
                    if tag not in current_set:
                        missing.add(tag)
                    if kind == "official":
                        replaced.update(role_tags(current_set) - hooks.host_tags() - {tag})
        if rejected:
            skipped.append({
                "downloader": downloader_name,
                "hash": torrent_hash,
                "tags": sorted(rejected),
                "message": "来源记录或 tracker 与扫描时不同，已跳过",
            })
        if not missing and not replaced:
            if not rejected:
                skipped.append({"downloader": downloader_name, "hash": torrent_hash, "message": "标签已存在"})
            return

        if stopped():
            skipped.append({"downloader": downloader_name, "hash": torrent_hash, "tags": sorted(missing), "message": "任务已停止，尚未发起标签写入"})
            return

        labels_to_write = hooks.labels([*(tag for tag in current_tags if tag not in replaced), *sorted(missing)])
        try:
            if dl_type == "transmission":
                # TR 写入是整组替换；落笔前复读，合并扫描后宿主刚追加的标签。
                latest_rows, latest_error = hooks.read_torrents(service.instance, ids=[torrent_hash])
                latest = next((
                    value for value in latest_rows
                    if str(get_hash(value, dl_type) or "").casefold() == torrent_hash.casefold()
                ), None)
                if latest_error or latest is None:
                    raise ValueError(latest_error or "任务不存在")
                current_tags = hooks.labels(get_label(latest, dl_type))
                current_set = set(current_tags)
                missing = {tag for tag in missing if tag not in current_set}
                labels_to_write = hooks.labels([
                    *(tag for tag in current_tags if tag not in replaced),
                    *sorted(missing),
                ])
                if not missing and not replaced:
                    skipped.append({"downloader": downloader_name, "hash": torrent_hash, "message": "标签已存在"})
                    return
            if dl_type == "qbittorrent":
                result = service.instance.set_torrents_tag(ids=torrent_hash, tags=sorted(missing)) if missing else True
                if replaced and result is not False:
                    confirmed, error = hooks.read_torrents(service.instance, ids=[torrent_hash])
                    if error or not any(get_hash(row, dl_type) == torrent_hash and expected["official"].issubset(get_label(row, dl_type)) for row in confirmed):
                        raise ValueError("未确认官种标签，保留原角色标签")
                    for tag in sorted(replaced):
                        if stopped() or service.instance.remove_torrents_tag(ids=torrent_hash, tag=tag) is False:
                            raise ValueError("原角色标签未全部替换，请重新扫描")
            else:
                if stopped():
                    return
                result = hooks.write_labels(service.instance, torrent_hash, labels_to_write)
            if result is False:
                failed.append({"downloader": downloader_name, "hash": torrent_hash, "tags": sorted(missing), "message": "下载器拒绝写入标签"})
                return
            updated, read_error = hooks.read_torrents(service.instance, ids=[torrent_hash])
            latest = next((
                value for value in updated
                if str(get_hash(value, dl_type) or "").casefold() == torrent_hash.casefold()
            ), None)
            observed_tags = set(hooks.labels(get_label(latest, dl_type))) if latest else set()
            if read_error or latest is None or not set(labels_to_write).issubset(observed_tags) or replaced & observed_tags:
                failed.append({"downloader": downloader_name, "hash": torrent_hash, "tags": sorted(missing), "message": "写入后回读未确认全部标签"})
                return
            added.append({
                "downloader": downloader_name,
                "hash": torrent_hash,
                "name": hooks.torrent_name(torrent, torrent_hash),
                "tags": sorted(missing | (expected["official"] if replaced else set())),
                "replaced": sorted(replaced),
            })
        except TAG_OPERATION_ERRORS as err:
            failed.append({"downloader": downloader_name, "hash": torrent_hash, "tags": sorted(missing), "message": sanitize_error(err)})

    for index, ((downloader_name, torrent_hash), by_kind) in enumerate(requested.items(), start=1):
        if stopped():
            break
        if progress_callback is not None and (index == 1 or index % 25 == 0 or index == total):
            progress_callback(f"核验 {downloader_name}", index, total)
        complete_target(plugin, downloader_name, torrent_hash, by_kind)

    added_count = sum(len(item.get("tags") or []) for item in added)
    cancelled = bool(stopped())
    code = 2 if cancelled else (0 if not failed else (2 if added else 1))
    message = (
        "执行已停止；在途下载器请求可能已完成，请重新扫描核对"
        if cancelled
        else f"补全完成：新增 {added_count} 条标签关联，失败 {len(failed)} 个任务"
    )
    return {
        "code": code,
        "msg": message,
        "added": added,
        "skipped": skipped,
        "failed": failed,
    }
