"""种子重命名服务实现。"""

import re
from datetime import datetime
from pathlib import Path

from app.modules.filemanager.transhandler import TransHandler
from app.schemas.types import MediaType
from app.sdk.logging import logger
from app.sdk.media import MetaBase, MetaInfo, resolve_media_identity
from bencode import bdecode
from sqlalchemy.exc import SQLAlchemyError

from ..adapter.moviepilot import get_download_history_by_hash
from ..model.state import RENAME_RECORDS_KEY, iyuu_source_key
from ..service.archive import get_rename_retry_state, serialized_rename_state
from ..storage.iyuu_legacy_relations import legacy_scope, legacy_source_hash
from ..storage.rename_history import save_records
from ..utils.name_cleaner import (
    clean_torrent_original_name,
    collect_retry_rename_hashes,
    is_polluted_original_name,
)
from ..utils.official_tag import official_label
from ..utils.operation_errors import OPERATION_ERRORS
from ..utils.sensitive import sanitize_error
from ..utils.torrent_adapter import get_hash, get_label, get_save_path, get_tracker_urls
from .activity import observed
from .coordination import coordinated, operation_stopped


def _set_meta_attr(meta: MetaBase, attr: str, value: str) -> None:
    """安全设置媒体识别元数据对象的字符串字段。"""
    try:
        if hasattr(meta, attr):
            setattr(meta, attr, value)
    except (AttributeError, TypeError, ValueError) as error:
        logger.debug(f"命名元数据字段不可写（{type(error).__name__}）")


def _clean_meta_for_rename(meta: MetaBase) -> None:
    """清理元数据中会污染重命名结果的副标题字段。"""
    if not meta:
        return
    for attr in ("title", "org_string", "original_name"):
        value = getattr(meta, attr, None)
        if value:
            _set_meta_attr(meta, attr, clean_torrent_original_name(str(value)))
    for attr in ("subtitle", "description"):
        _set_meta_attr(meta, attr, "")


def _build_rename_meta(torrent_name: str, downloadhis=None) -> MetaInfo:
    """优先用当前种子原始名构造元数据，缺少季集时再补用下载历史。"""
    current_name = clean_torrent_original_name(torrent_name).strip()
    history_name = ""
    if downloadhis:
        history_torrent_name = getattr(downloadhis, "torrent_name", "")
        history_name = clean_torrent_original_name(history_torrent_name).strip()

    source_name = current_name or history_name or str(torrent_name or "").strip()
    meta = MetaInfo(title=source_name, subtitle="")
    if not downloadhis or getattr(downloadhis, "type", "") != MediaType.TV.value:
        return meta

    history_season = str(getattr(downloadhis, "seasons", "") or "").strip()
    history_episode = str(getattr(downloadhis, "episodes", "") or "").strip()
    if not history_season and not history_episode:
        return meta

    # 用历史字段构造一个仅含季集的补充元数据，避免改写当前种子的标题。
    history_meta = MetaInfo(title=f"{history_season}{history_episode}", subtitle="")
    for attr in (
        "begin_season",
        "end_season",
        "total_season",
        "begin_episode",
        "end_episode",
        "total_episode",
    ):
        if getattr(meta, attr, None) is None:
            value = getattr(history_meta, attr, None)
            if value is not None:
                setattr(meta, attr, value)
    return meta


def format_torrent_name(template_string: str, meta: MetaBase, mediainfo) -> str | None:
    """根据 Jinja2 模板格式化种子名称"""
    _clean_meta_for_rename(meta)
    handler = TransHandler()
    rename_dict = handler.get_naming_dict(meta=meta, mediainfo=mediainfo)
    path = handler.get_rename_path(template_string, rename_dict)
    return path.as_posix() if path else None


@serialized_rename_state
def save_rename_record(plugin, torrent_hash: str, original_name: str, after_name: str,
                       success: bool, reason: str = ""):
    """保存重命名记录"""
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    records[torrent_hash] = {
        "hash": torrent_hash,
        "original_name": original_name,
        "after_name": after_name,
        "success": success,
        "reason": reason,
        "time": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_records(plugin, records, {torrent_hash})
    if success:
        clear_state = getattr(plugin, "clear_rename_retry_state", None)
        if callable(clear_state):
            clear_state(torrent_hash)
    elif reason:
        record_failure = getattr(plugin, "record_rename_failure", None)
        if callable(record_failure):
            record_failure(torrent_hash, after_name or original_name, reason=reason)


def get_failed_rename_hashes(plugin) -> set:
    """获取所有需补刀的种子 hash：失败记录 + 已成功但 original_name 被副标题污染的记录"""
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    retry_hashes = collect_retry_rename_hashes(records)
    if not retry_hashes:
        return retry_hashes
    retry_state = get_rename_retry_state(plugin)
    return {
        torrent_hash for torrent_hash in retry_hashes
        if not (retry_state.get(str(torrent_hash or "").strip()) or {}).get("archived")
    }


def _get_bencoded_value(mapping, key: str):
    """从 bencode 字典中兼容读取 str/bytes 两种键。"""
    if not isinstance(mapping, dict):
        return None
    if key in mapping:
        return mapping.get(key)
    return mapping.get(key.encode("utf-8"))


def _to_text(value) -> str:
    """将 bencode 字段值转换为可用于识别的文本。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        for encoding in ("utf-8", "gb18030"):
            try:
                return value.decode(encoding).strip()
            except UnicodeDecodeError:
                continue
        return value.decode("utf-8", errors="ignore").strip()
    return str(value).strip()


def _add_original_name_candidate(
    candidates: list,
    seen: set,
    value,
    source: str = "",
    base_score: int = 0,
) -> None:
    """添加去重后的原始名称候选，并保留污染与来源信息。"""
    raw = _to_text(value)
    candidate = clean_torrent_original_name(raw).strip()
    if candidate and candidate not in seen:
        candidates.append({
            "name": candidate,
            "raw": raw,
            "source": source,
            "base_score": base_score,
            "polluted": is_polluted_original_name(raw),
        })
        seen.add(candidate)


def _add_torrent_file_candidates(candidates: list, seen: set, plugin, torrent_hash: str) -> None:
    """从源 .torrent 文件中添加原始发布名候选。"""
    source_dir = str(getattr(plugin, "_fromtorrentpath", "") or "").strip()
    hash_text = str(torrent_hash or "").strip()
    if not source_dir or not hash_text:
        return
    torrent_file = Path(source_dir) / f"{hash_text}.torrent"
    if not torrent_file.exists():
        return
    try:
        torrent_data = bdecode(torrent_file.read_bytes())
        info = _get_bencoded_value(torrent_data, "info")
        _add_original_name_candidate(
            candidates, seen, _get_bencoded_value(info, "name"), "torrent_info", 12
        )

        files = _get_bencoded_value(info, "files") or []
        if isinstance(files, list):
            for file_info in files:
                path_parts = (
                    _get_bencoded_value(file_info, "path.utf-8")
                    or _get_bencoded_value(file_info, "path")
                )
                if isinstance(path_parts, list) and path_parts:
                    if len(path_parts) > 1:
                        _add_original_name_candidate(candidates, seen, path_parts[0], "torrent_folder", 18)
                    _add_original_name_candidate(
                        candidates, seen, Path(_to_text(path_parts[-1])).stem, "torrent_file", 8
                    )
                elif path_parts:
                    _add_original_name_candidate(
                        candidates, seen, Path(_to_text(path_parts)).stem, "torrent_file", 8
                    )
    except OPERATION_ERRORS as e:
        logger.warning(f"转移后重命名：读取原始种子名失败 hash={hash_text} file={torrent_file}: {sanitize_error(e)}")


def _add_rename_record_candidates(candidates: list, seen: set, plugin, torrent_hash: str) -> None:
    """从重命名历史中添加原始名候选。"""
    try:
        records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    except OPERATION_ERRORS:
        return
    record = records.get(str(torrent_hash or ""))
    if not isinstance(record, dict):
        return
    _add_original_name_candidate(candidates, seen, record.get("original_name"), "rename_record_original", 4)
    _add_original_name_candidate(candidates, seen, record.get("after_name"), "rename_record_after", 2)


def _add_download_history_candidates(candidates: list, seen: set, torrent_hash: str) -> None:
    """从下载历史中添加原始种子名候选。"""
    try:
        downloadhis = get_download_history_by_hash(torrent_hash)
    except OPERATION_ERRORS:
        return
    if not downloadhis:
        return
    _add_original_name_candidate(candidates, seen, downloadhis.torrent_name, "download_history", 6)


def _transfer_source_hash(plugin, torrent_hash: str) -> str:
    """按当前目标下载器和目标 hash 查找唯一的已保存转种来源。"""
    target_hash = str(torrent_hash or "").strip().lower()
    target_downloader = str(getattr(plugin, "_todownloader", "") or "").strip()
    if not target_hash or not target_downloader:
        return ""
    try:
        raw = plugin.get_data()
    except (OSError, ValueError, TypeError, RuntimeError, SQLAlchemyError):
        return ""
    rows = raw.items() if isinstance(raw, dict) else (
        (getattr(row, "key", ""), getattr(row, "value", None)) for row in raw or ()
    )
    source_hashes = set()
    for key, value in rows:
        if (not isinstance(key, str) or "-" not in key or not isinstance(value, dict)
                or value.get("auto_delete_retired")):
            continue
        if (str(value.get("to_download") or "").strip() != target_downloader
                or str(value.get("to_download_id") or "").strip().lower() != target_hash):
            continue
        source_name, source_hash = key.rsplit("-", 1)
        source_hash = source_hash.strip().lower()
        if source_name.strip() and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", source_hash):
            source_hashes.add(source_hash)
    return next(iter(source_hashes)) if len(source_hashes) == 1 else ""


def _download_history_for_rename(plugin, torrent_hash: str):
    """先读当前任务历史，缺失时沿唯一转种关系回查源任务历史。"""
    history = get_download_history_by_hash(torrent_hash)
    if history is not None:
        return history
    source_hash = _transfer_source_hash(plugin, torrent_hash)
    if source_hash and source_hash != str(torrent_hash or "").strip().lower():
        return get_download_history_by_hash(source_hash)
    return None


def _path_name_candidate(value) -> str:
    """从下载器内容路径中提取适合识别的文件夹名或文件名。"""
    text = _to_text(value).replace("\\", "/").strip().rstrip("/")
    if not text:
        return ""
    name = Path(text).name
    if Path(name).suffix.lower() in {".mkv", ".mp4", ".avi", ".ts", ".m2ts", ".torrent"}:
        return Path(name).stem
    return name


def _get_torrent_content_name(torrent, dl_type: str) -> str:
    """从下载器任务中提取内容根目录名。"""
    if dl_type == "qbittorrent":
        for key in ("content_path", "root_path"):
            candidate = _path_name_candidate(torrent.get(key))
            if candidate:
                return candidate
    candidate = _path_name_candidate(getattr(torrent, "download_dir", ""))
    if candidate and candidate != _to_text(getattr(torrent, "name", "")):
        return candidate
    return ""


def _build_original_name_candidate_items(
    plugin,
    torrent_hash: str,
    current_name: str = "",
    content_name: str = "",
) -> list:
    """收集补刀可用的原始发布名候选。"""
    candidates = []
    seen = set()
    source_hash = _transfer_source_hash(plugin, torrent_hash)
    _add_torrent_file_candidates(candidates, seen, plugin, torrent_hash)
    _add_download_history_candidates(candidates, seen, str(torrent_hash or ""))
    _add_rename_record_candidates(candidates, seen, plugin, torrent_hash)
    if source_hash and source_hash != str(torrent_hash or "").strip().lower():
        _add_torrent_file_candidates(candidates, seen, plugin, source_hash)
        _add_download_history_candidates(candidates, seen, source_hash)
        _add_rename_record_candidates(candidates, seen, plugin, source_hash)
    _add_original_name_candidate(candidates, seen, content_name, "content_path", 20)
    _add_original_name_candidate(candidates, seen, current_name, "current_torrent", 0)
    return candidates


def _score_original_name_candidate(value) -> int:
    """根据发布名特征和污染特征给候选原始名称打分。"""
    if isinstance(value, dict):
        text = str(value.get("name") or "")
        raw = str(value.get("raw") or "")
        score = int(value.get("base_score") or 0)
        polluted = bool(value.get("polluted"))
    else:
        text = str(value or "")
        raw = text
        score = 0
        polluted = is_polluted_original_name(raw)
    upper = text.upper()
    release_tokens = (
        "S0", "S1", "S2", "S3", "2160P", "1080P", "720P", "WEB",
        "BLURAY", "H264", "H265", "HEVC", "AVC", "AAC",
    )
    has_release_marker = any(token in upper for token in release_tokens)
    if has_release_marker:
        score += 10
    candidate_polluted = is_polluted_original_name(text)
    if candidate_polluted:
        score -= 20
    elif polluted and not has_release_marker:
        score -= 12
    elif polluted:
        score -= 2
    score += min(len(text), 120) // 20
    return score


def _get_original_torrent_name(
    plugin,
    torrent_hash: str,
    current_name: str = "",
    content_name: str = "",
) -> str:
    """读取源 .torrent 中最适合用于识别的原始发布名。"""
    candidates = _build_original_name_candidate_items(plugin, torrent_hash, current_name, content_name)
    if not candidates:
        return ""
    best = max(candidates, key=_score_original_name_candidate)
    if _score_original_name_candidate(best) < 8:
        logger.warning(
            f"转移后重命名：原始发布名候选置信度过低，跳过自动补刀 hash={torrent_hash} "
            f"candidate={best.get('name')}"
        )
        return ""
    return str(best.get("name") or "")


def resolve_retry_original_name(
    plugin,
    torrent_hash: str,
    current_name: str,
    content_name: str = "",
) -> str:
    """为补刀解析可信原始发布名，无法确认时返回空字符串。"""
    candidate = _get_original_torrent_name(plugin, torrent_hash, current_name, content_name)
    if candidate:
        return candidate
    if is_polluted_original_name(current_name):
        logger.warning(f"补刀跳过重命名：原始发布名污染且无可信候选 hash={torrent_hash} name={current_name}")
        return ""
    return clean_torrent_original_name(current_name).strip()


def _is_iyuu_seed_tags(plugin, tags: list) -> bool:
    """判断标签是否表示 IYUU 铺种任务。"""
    tag_texts = [str(tag or "").strip() for tag in (tags or []) if str(tag or "").strip()]
    if not tag_texts:
        return False
    configured = [
        tag.strip()
        for tag in str(getattr(plugin, "_iyuu_labelsafterseed", "") or "").split(",")
        if tag.strip()
    ]
    for tag in tag_texts:
        if tag in configured or "铺种" in tag or tag == official_label(plugin):
            return True
    return False


def _find_iyuu_source_hash_from_files(plugin, torrent_hash: str) -> str:
    """旧文件关系在同一补刀批次只建立一次反向索引。"""
    return legacy_source_hash(plugin, torrent_hash)


def _find_iyuu_source_hash(plugin, torrent_hash: str) -> str:
    """查找辅种任务对应的母种 hash。"""
    hash_text = str(torrent_hash or "").strip()
    if not hash_text:
        return ""
    try:
        source_hash = plugin.get_data(iyuu_source_key(hash_text))
        if source_hash:
            return str(source_hash)
    except (OSError, ValueError, TypeError, RuntimeError, SQLAlchemyError) as error:
        logger.debug(f"辅种反向关系读取失败，检查兼容记录（{type(error).__name__}）")
    return _find_iyuu_source_hash_from_files(plugin, hash_text)


@coordinated(read_protection=False)
@observed("rename")
def rename_torrent(plugin, dl, dl_type: str, torrent_hash: str, torrent_name: str, save_path: str) -> bool:
    """重命名单个种子，持久化记录并返回实际是否成功。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    try:
        # 排除目录检查
        if plugin._rename_exclude_dirs:
            for d in plugin._rename_exclude_dirs.split("\n"):
                if d and d in str(save_path):
                    logger.info(f"转移后重命名：命中排除目录 {d}，跳过 hash={torrent_hash}")
                    save_rename_record(plugin, torrent_hash, torrent_name, torrent_name, False, "命中排除目录")
                    return False

        # 历史只提供媒体身份，季集优先从当前种子原始名解析
        downloadhis = _download_history_for_rename(plugin, torrent_hash)
        if operation_stopped(plugin, generation):
            return False
        if downloadhis:
            logger.info(
                f"转移后重命名：找到下载历史记录，使用当前种子名保留季集: "
                f"{clean_torrent_original_name(torrent_name).strip() or torrent_name}"
            )
            meta = _build_rename_meta(torrent_name, downloadhis)
            media_source, media_id = resolve_media_identity(
                media_source=getattr(downloadhis, "media_source", None),
                media_id=getattr(downloadhis, "media_id", None),
            )
            recognize_kwargs = {
                "meta": meta,
                "mtype": MediaType(downloadhis.type),
            }
            if media_source and media_id:
                recognize_kwargs.update(
                    media_source=media_source,
                    media_id=media_id,
                )
            media_info = plugin.chain.recognize_media(**recognize_kwargs)
            if operation_stopped(plugin, generation):
                return False
            if media_info:
                template = plugin._rename_movie_format if media_info.type == MediaType.MOVIE else plugin._rename_tv_format
                new_name = format_torrent_name(template, meta, media_info)
                if operation_stopped(plugin, generation):
                    return False
                if new_name and str(new_name) != torrent_name:
                    if dl_type == "qbittorrent":
                        dl.qbc.torrents_rename(torrent_hash=torrent_hash, new_torrent_name=str(new_name))
                    else:
                        dl.rename_torrent(torrent_hash, str(new_name))
                    logger.info(f"转移后重命名成功(历史): {torrent_name} → {new_name}")
                    save_rename_record(plugin, torrent_hash, torrent_name, str(new_name), True, "")
                    return True
                else:
                    logger.info("转移后重命名(历史): 名称未变化或格式化失败，回退到种子名解析")

        # 回退：解析种子名称
        cleaned_torrent_name = clean_torrent_original_name(torrent_name).strip()
        meta = MetaInfo(cleaned_torrent_name or torrent_name)
        if not meta or not meta.title:
            logger.warning(f"转移后重命名：元数据获取失败 hash={torrent_hash} name={torrent_name}")
            save_rename_record(plugin, torrent_hash, torrent_name, torrent_name, False, "元数据获取失败")
            return False

        # TMDB 识别
        media_info = plugin.chain.recognize_media(meta=meta)
        if operation_stopped(plugin, generation):
            return False
        if not media_info:
            logger.warning(f"转移后重命名：媒体识别失败 hash={torrent_hash} name={torrent_name}")
            save_rename_record(plugin, torrent_hash, torrent_name, torrent_name, False, "媒体识别失败")
            return False

        # 选择模板
        template = plugin._rename_movie_format if media_info.type == MediaType.MOVIE else plugin._rename_tv_format
        new_name = format_torrent_name(template, meta, media_info)
        if operation_stopped(plugin, generation):
            return False
        if not new_name:
            logger.warning(f"转移后重命名：格式化结果为空 hash={torrent_hash}")
            save_rename_record(plugin, torrent_hash, torrent_name, torrent_name, False, "格式化结果为空")
            return False
        if str(new_name) == torrent_name:
            logger.info(f"转移后重命名：名称未变化 hash={torrent_hash}")
            save_rename_record(plugin, torrent_hash, torrent_name, str(new_name), True, "名称未变化")
            return True

        # 执行重命名
        if dl_type == "qbittorrent":
            dl.qbc.torrents_rename(torrent_hash=torrent_hash, new_torrent_name=str(new_name))
        else:
            dl.rename_torrent(torrent_hash, str(new_name))
        logger.info(f"转移后重命名成功: {torrent_name} → {new_name}")
        save_rename_record(plugin, torrent_hash, torrent_name, str(new_name), True, "")
        return True
    except OPERATION_ERRORS as e:
        logger.error(f"转移后重命名失败 hash={torrent_hash}: {sanitize_error(e)}")
        if not operation_stopped(plugin, generation):
            save_rename_record(plugin, torrent_hash, torrent_name, torrent_name, False, sanitize_error(e))
        return False


@legacy_scope
def retry_failed_renames(plugin, to_service):
    """对目标下载器中之前重命名失败的种子进行补刀并返回逐项统计。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    summary = _retry_summary()
    if not plugin._rename_enabled and not plugin._tag_enabled:
        return summary
    failed_hashes = get_failed_rename_hashes(plugin)
    if operation_stopped(plugin, generation):
        return summary
    if not failed_hashes:
        return summary

    if not to_service or not to_service.instance:
        summary["failed"] = len(failed_hashes)
        summary["errors"].append("目标下载器不可用")
        return summary

    dl = to_service.instance
    dl_type = to_service.type
    try:
        torrents, _ = dl.get_torrents(ids=list(failed_hashes))
        if operation_stopped(plugin, generation):
            return summary
        if not torrents:
            return summary
        for torrent in torrents:
            if operation_stopped(plugin, generation):
                break
            th = get_hash(torrent, dl_type)
            if th not in failed_hashes:
                continue
            is_archived = getattr(plugin, "is_rename_archived", None)
            if callable(is_archived) and is_archived(th):
                logger.info(f"补刀跳过归档记录 hash={th}")
                summary["skipped"] += 1
                continue
            summary["attempted"] += 1
            tn = torrent.get("name", "") if dl_type == "qbittorrent" else torrent.name
            sp = get_save_path(torrent, dl_type)
            tags = get_label(torrent, dl_type)
            trackers = get_tracker_urls(torrent, dl_type)
            logger.info(f"补刀处理: hash={th} name={tn}")
            item_success = True
            if plugin._rename_enabled:
                retry_name = resolve_retry_original_name(plugin, th, tn, _get_torrent_content_name(torrent, dl_type))
                source_hash = _find_iyuu_source_hash(plugin, th) if _is_iyuu_seed_tags(plugin, tags) else ""
                if operation_stopped(plugin, generation):
                    break
                if source_hash and rename_iyuu_torrent_by_source_record(plugin, dl, dl_type, th, retry_name or tn, source_hash):
                    rename_success = True
                elif retry_name:
                    rename_success = bool(rename_torrent(plugin, dl, dl_type, th, retry_name, sp))
                else:
                    save_rename_record(plugin, th, tn, tn, False, "原始发布名污染，无法可靠补刀")
                    rename_success = False
                if not rename_success:
                    item_success = False
                    summary["errors"].append(f"{th}: 重命名失败")
            if operation_stopped(plugin, generation):
                break
            if plugin._tag_enabled:
                from .site_tag import tag_torrent
                if not tag_torrent(plugin, dl, dl_type, th, tags, trackers):
                    item_success = False
                    summary["errors"].append(f"{th}: 站点标签失败")
            if item_success:
                summary["success"] += 1
            else:
                summary["failed"] += 1
        if summary["success"] > 0:
            logger.info(f"补刀完成，成功 {summary['success']} 个，失败 {summary['failed']} 个")
        return summary
    except OPERATION_ERRORS as e:
        logger.error(f"补刀失败: {sanitize_error(e)}")
        summary["errors"].append(sanitize_error(e))
        return summary


def _retry_summary() -> dict:
    """构造批量补刀统计，成功数与失败数严格对应实际返回值。"""
    return {"attempted": 0, "success": 0, "failed": 0, "skipped": 0, "errors": []}


def _get_torrent_name(torrent, dl_type):
    """按下载器类型读取当前种子名称。"""
    if dl_type == "qbittorrent":
        return torrent.get("name", "")
    return torrent.name


def _get_tracker_urls(torrent, dl_type):
    """按下载器类型提取有效 tracker URL 列表。"""
    return get_tracker_urls(torrent, dl_type)


@coordinated(read_protection=False)
def retry_rename_by_hash(plugin, to_service, torrent_hash: str):
    """对目标下载器中的单个种子执行补刀（重命名+站点标签）。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    hash_text = str(torrent_hash or "").strip()
    if not hash_text:
        return {"code": 1, "msg": "缺少 hash 参数", "hash": ""}
    if not plugin._rename_enabled and not plugin._tag_enabled:
        return {"code": 1, "msg": "重命名和站点标签均未启用，已跳过补刀", "hash": hash_text}
    if not to_service or not to_service.instance:
        record_failure = getattr(plugin, "record_rename_failure", None)
        if callable(record_failure):
            record_failure(hash_text, "", "DOWNLOADER_UNAVAILABLE", "目标下载器不可用")
        return {"code": 1, "msg": "目标下载器不可用，已跳过补刀", "hash": hash_text}

    dl = to_service.instance
    dl_type = to_service.type
    try:
        torrents, _ = dl.get_torrents(ids=[hash_text])
        if operation_stopped(plugin, generation):
            return {"code": 1, "msg": "补刀已停止或重载，请回读任务后再操作", "hash": hash_text}
        if not torrents:
            record_failure = getattr(plugin, "record_rename_failure", None)
            if callable(record_failure):
                record_failure(hash_text, "", "TASK_NOT_FOUND", "未在目标下载器找到该种子")
            return {"code": 1, "msg": "未在目标下载器找到该种子", "hash": hash_text}

        for torrent in torrents:
            current_hash = get_hash(torrent, dl_type)
            if current_hash != hash_text:
                continue

            torrent_name = _get_torrent_name(torrent, dl_type)
            if not torrent_name:
                return {"code": 1, "msg": "种子名称为空，无法补刀", "hash": hash_text}

            save_path = get_save_path(torrent, dl_type)
            torrent_tags = get_label(torrent, dl_type)
            trackers = _get_tracker_urls(torrent, dl_type)
            logger.info(f"单条补刀处理: hash={hash_text} name={torrent_name}")

            rename_succeeded = True
            if plugin._rename_enabled:
                retry_name = resolve_retry_original_name(
                    plugin,
                    hash_text,
                    torrent_name,
                    _get_torrent_content_name(torrent, dl_type),
                )
                if not retry_name:
                    record_failure = getattr(plugin, "record_rename_failure", None)
                    if callable(record_failure):
                        record_failure(hash_text, torrent_name, "NO_TRUSTED_SOURCE", "原始发布名污染，无法可靠补刀")
                    return {"code": 1, "msg": "原始发布名污染，无法可靠补刀", "hash": hash_text}
                source_hash = _find_iyuu_source_hash(plugin, hash_text) if _is_iyuu_seed_tags(plugin, torrent_tags) else ""
                if operation_stopped(plugin, generation):
                    return {"code": 1, "msg": "补刀已停止或重载，请回读任务后再操作", "hash": hash_text}
                if source_hash and rename_iyuu_torrent_by_source_record(
                    plugin, dl, dl_type, hash_text, retry_name, source_hash
                ):
                    pass
                else:
                    rename_succeeded = plugin._rename_torrent(
                        dl, dl_type, hash_text,
                        retry_name,
                        save_path
                    )
            if operation_stopped(plugin, generation):
                return {"code": 1, "msg": "补刀已停止或重载，已完成的命名需回读核验", "hash": hash_text}
            tag_succeeded = True
            if plugin._tag_enabled:
                tag_succeeded = plugin._tag_torrent(dl, dl_type, hash_text, torrent_tags, trackers) is not False

            if not rename_succeeded:
                record = (plugin.get_data(RENAME_RECORDS_KEY) or {}).get(hash_text) or {}
                reason = record.get("reason") or "重命名未完成"
                return {"code": 1, "msg": f"补刀失败：{reason}", "hash": hash_text}
            if not tag_succeeded:
                return {"code": 1, "msg": "名称已处理，但站点标签未完成，请核验后重试", "hash": hash_text}

            clear_state = getattr(plugin, "clear_rename_retry_state", None)
            if callable(clear_state):
                clear_state(hash_text)
            return {"code": 0, "msg": "补刀完成", "hash": hash_text}

        record_failure = getattr(plugin, "record_rename_failure", None)
        if callable(record_failure):
            record_failure(hash_text, "", "TASK_NOT_FOUND", "未在目标下载器找到该种子")
        return {"code": 1, "msg": "未在目标下载器找到该种子", "hash": hash_text}
    except OPERATION_ERRORS as e:
        logger.error(f"单条补刀失败 hash={hash_text}: {sanitize_error(e)}")
        record_failure = getattr(plugin, "record_rename_failure", None)
        if callable(record_failure):
            record_failure(hash_text, "", "UNKNOWN_ERROR", sanitize_error(e))
        return {"code": 1, "msg": f"补刀失败: {sanitize_error(e)}", "hash": hash_text}


@coordinated(read_protection=False)
def rename_iyuu_torrent_by_source_record(plugin, dl, dl_type, torrent_hash, torrent_name, source_hash):
    """IYUU 铺种复用母种重命名前缀"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    if operation_stopped(plugin, generation):
        return None
    source_record = records.get(source_hash)
    if not source_record or not source_record.get("success"):
        return None

    source_after = source_record.get("after_name", "")
    if not source_after:
        return None

    # 从母种重命名结果中提取前缀（标题+年份部分）
    prefix_match = re.match(r'^\[([^\]]+)\]', source_after)
    if not prefix_match:
        return None

    prefix = prefix_match.group(1).strip()
    release_name = clean_torrent_original_name(torrent_name).strip()
    if not release_name:
        release_name = torrent_name
    # 保留新种原始发布名
    new_name = f"[{prefix}] - {release_name}"

    try:
        if operation_stopped(plugin, generation):
            return None
        if dl_type == "qbittorrent":
            dl.qbc.torrents_rename(torrent_hash=torrent_hash, new_torrent_name=new_name)
        else:
            dl.rename_torrent(torrent_hash, new_name)
        logger.info(f"IYUU 辅种重命名成功(复用母种): {torrent_name} → {new_name}")
        save_rename_record(plugin, torrent_hash, torrent_name, new_name, True, "")
        return new_name
    except OPERATION_ERRORS as e:
        logger.error(f"IYUU 辅种重命名失败(复用母种) hash={torrent_hash}: {sanitize_error(e)}")
        return None


__all__ = (
    "format_torrent_name",
    "get_failed_rename_hashes",
    "rename_iyuu_torrent_by_source_record",
    "rename_torrent",
    "retry_failed_renames",
    "retry_rename_by_hash",
    "save_rename_record",
)
