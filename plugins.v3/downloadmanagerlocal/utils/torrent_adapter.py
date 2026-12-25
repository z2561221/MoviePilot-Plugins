"""下载器种子字段适配工具（qBittorrent / Transmission 兼容）。"""

from dataclasses import dataclass
from typing import Any

from qbittorrentapi import APIError
from transmission_rpc import TransmissionError

DOWNLOADER_ERRORS = (APIError, TransmissionError, OSError, RuntimeError, ValueError, TypeError,
                     LookupError, AttributeError, OverflowError)

TORRENT_ACTIVE = "active"
TORRENT_PAUSED = "paused"
TORRENT_QUEUED = "queued"
TORRENT_CHECKING = "checking"
TORRENT_COMPLETED = "completed"
TORRENT_ERROR = "error"


@dataclass(frozen=True)
class TorrentSnapshot:
    """下载器无关的种子采样快照。"""

    downloader_id: str
    downloader_type: str
    torrent_hash: str
    name: str
    total_bytes: int
    downloaded_bytes: int
    added_at: float
    state: str
    state_category: str
    save_path: str
    download_speed_bps: float
    category: str = ""


@dataclass(frozen=True)
class DownloaderPollResult:
    """区分成功结果、成功空列表与下载器错误的轮询结果。"""

    success: bool
    items: tuple[TorrentSnapshot, ...] = ()
    error: str = ""


def poll_success(items: list[TorrentSnapshot] | tuple[TorrentSnapshot, ...]) -> DownloaderPollResult:
    """构造成功轮询结果，允许显式表示成功空列表。"""
    return DownloaderPollResult(success=True, items=tuple(items), error="")


def poll_error(cause: Any) -> DownloaderPollResult:
    """构造下载器轮询失败结果。"""
    return DownloaderPollResult(success=False, items=(), error=str(cause or "unknown error"))


def _read(torrent: Any, *names: str, default: Any = None) -> Any:
    """兼容字典、snake_case 对象与 camelCase 对象读取字段。"""
    for name in names:
        if isinstance(torrent, dict) and name in torrent:
            return torrent.get(name)
        getter = getattr(torrent, "get", None)
        if callable(getter):
            try:
                value = getter(name)
            except (KeyError, TypeError):
                value = None
            if value is not None:
                return value
        try:
            return getattr(torrent, name)
        except (AttributeError, KeyError):
            continue
    return default


def _number(value: Any, default: float = 0) -> float:
    """将下载器数值字段安全转换为非负浮点数。"""
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return float(default)


def _timestamp(value: Any) -> float:
    """将时间戳或 datetime 风格对象转换为 Unix 秒。"""
    if hasattr(value, "timestamp"):
        try:
            return _number(value.timestamp())
        except (TypeError, ValueError, OSError):
            return 0.0
    return _number(value)


def classify_torrent_state(state: Any, downloaded_bytes: int, total_bytes: int) -> str:
    """把 qBittorrent/Transmission 状态归一为监控状态类别。"""
    raw_state = getattr(state, "name", None) or getattr(state, "value", None) or state or ""
    normalized = str(raw_state).replace("_", "").replace(" ", "").lower()

    if total_bytes > 0 and downloaded_bytes >= total_bytes:
        return TORRENT_COMPLETED
    if normalized in {
        "uploading", "forcedup", "stalledup", "seeding", "completed",
    }:
        return TORRENT_COMPLETED
    if normalized in {
        "pauseddl", "pausedup", "stoppeddl", "stoppedup", "stopped", "paused",
    }:
        return TORRENT_PAUSED
    if normalized in {
        "queueddl", "queuedup", "downloadpending", "seedpending", "queued",
    }:
        return TORRENT_QUEUED
    if normalized in {
        "checkingdl", "checkingup", "checkingresumedata", "checkpending", "checking",
    }:
        return TORRENT_CHECKING
    if normalized in {"error", "missingfiles", "unknown", "isolated"}:
        return TORRENT_ERROR
    return TORRENT_ACTIVE


def normalize_torrent(torrent: Any, downloader_id: str, downloader_type: str) -> TorrentSnapshot:
    """将 qBittorrent 字典或 Transmission 对象归一为快照。"""
    torrent_hash = _read(torrent, "hash", "hashString", "hash_string", default="")
    name = _read(torrent, "name", default="")
    category = _read(torrent, "category", "group", default="")
    total_bytes = int(_number(_read(
        torrent, "total_size", "size", "totalSize", default=0,
    )))
    downloaded_bytes = int(_number(_read(
        torrent, "downloaded", "downloaded_ever", "downloadedEver", default=0,
    )))
    normalized_type = str(downloader_type or "").lower()
    wanted_remaining = None
    wanted_size = None
    if normalized_type == "qbittorrent":
        wanted_size = _read(torrent, "size", default=None)
        wanted_remaining = _read(torrent, "amount_left", default=None)
    elif normalized_type == "transmission":
        wanted_size = _read(torrent, "sizeWhenDone", "size_when_done", default=None)
        wanted_remaining = _read(torrent, "leftUntilDone", "left_until_done", default=None)
    if wanted_size is not None:
        total_bytes = int(_number(wanted_size))
    if wanted_remaining is not None:
        if wanted_size is None:
            total_bytes = max(total_bytes, int(_number(wanted_remaining)))
        remaining = min(total_bytes, int(_number(wanted_remaining)))
        downloaded_bytes = max(0, total_bytes - remaining)
    elif wanted_size is not None:
        progress = _read(torrent, "progress", "percentDone", "percent_done", default=None)
        if progress is not None:
            downloaded_bytes = round(total_bytes * min(1.0, _number(progress)))
    added_at = _timestamp(_read(
        torrent, "added_on", "added_date", "date_added", "addedDate", "dateAdded", default=0,
    ))
    state = _read(torrent, "state", "status", default="")
    state_text = str(getattr(state, "name", None) or getattr(state, "value", None) or state or "")
    save_path = _read(torrent, "save_path", "download_dir", "downloadDir", default="")
    speed = _number(_read(
        torrent, "dlspeed", "download_speed", "rate_download", "rateDownload", default=0,
    ))
    return TorrentSnapshot(
        downloader_id=str(downloader_id or ""),
        downloader_type=normalized_type,
        torrent_hash=str(torrent_hash or "").lower(),
        name=str(name or ""),
        category=str(category or ""),
        total_bytes=total_bytes,
        downloaded_bytes=min(downloaded_bytes, total_bytes) if total_bytes else downloaded_bytes,
        added_at=added_at,
        state=state_text,
        state_category=classify_torrent_state(state, downloaded_bytes, total_bytes),
        save_path=str(save_path or ""),
        download_speed_bps=speed,
    )


def poll_downloader(
    instance: Any, downloader_id: str, downloader_type: str,
    *, ids: list[str] | None = None,
) -> DownloaderPollResult:
    """按需定向读取下载器任务，保留成功空列表与错误的差异。"""
    if ids == []:
        return poll_success([])
    try:
        response = instance.get_torrents(ids=ids) if ids is not None else instance.get_torrents()
    except DOWNLOADER_ERRORS as error:
        return poll_error(error)

    items = response
    cause = None
    if isinstance(response, tuple) and len(response) == 2:
        items, cause = response
    if cause:
        return poll_error(cause)
    if items is None:
        return poll_error("downloader returned no result")
    try:
        return poll_success([
            normalize_torrent(item, downloader_id, downloader_type)
            for item in items
        ])
    except (TypeError, ValueError) as error:
        return poll_error(error)


def delete_torrent_with_files(
    instance: Any,
    torrent_hash: str,
    *,
    delete_file: bool,
) -> Any:
    """仅在调用方显式确认时删除种子及该种子的全部数据。"""
    if delete_file is not True:
        raise ValueError("删除种子及全部数据必须显式传入 delete_file=True")
    if not torrent_hash:
        raise ValueError("删除种子及全部数据需要有效 hash")
    result = instance.delete_torrents(ids=[torrent_hash], delete_file=True)
    if result is False:
        raise RuntimeError("下载器未确认删除成功")
    return result


def get_hash(torrent: Any, dl_type: str) -> str:
    """获取种子 hash。"""
    if dl_type == "qbittorrent":
        return torrent.get("hash", "")
    return _read(torrent, "hashString", "hash_string", default="")


def _split_labels(labels: Any) -> list[str]:
    """将下载器返回的标签字段统一拆分为字符串列表。"""
    if not labels:
        return []
    if isinstance(labels, str):
        return [str(label).strip() for label in labels.split(",") if str(label).strip()]
    if isinstance(labels, (list, tuple, set)):
        return [str(label).strip() for label in labels if str(label).strip()]
    return []


def get_label(torrent: Any, dl_type: str) -> list[str]:
    """获取种子标签/分类。"""
    if dl_type == "qbittorrent":
        return _split_labels(torrent.get("tags"))
    return _split_labels(_read(torrent, "labels", default=[]))


def get_category(torrent: Any, dl_type: str) -> str:
    """获取种子分类（qB category / TR group）。"""
    if dl_type == "qbittorrent":
        return torrent.get("category", "")
    return _read(torrent, "group", default="") or ""


def get_save_path(torrent: Any, dl_type: str) -> str:
    """获取种子保存路径。"""
    if dl_type == "qbittorrent":
        return torrent.get("save_path", "")
    return _read(torrent, "download_dir", "downloadDir", default="")


def get_torrent_size(torrent: Any, dl_type: str) -> int:
    """获取种子总大小（字节）。"""
    if dl_type == "qbittorrent":
        return torrent.get("size", 0) or torrent.get("total_size", 0) or 0
    return int(_number(_read(torrent, "total_size", "totalSize", default=0)))


def get_tracker_urls(torrent: Any, dl_type: str) -> list[str]:
    """获取有效 tracker URL，兼容 qB 字段、对象属性和缺失字段。"""
    if dl_type == "qbittorrent":
        trackers = torrent.get("trackers") if isinstance(torrent, dict) else None
        if trackers is None:
            try:
                trackers = getattr(torrent, "trackers", None)
            except DOWNLOADER_ERRORS:
                trackers = []
        urls = []
        for tracker in trackers or []:
            url = _read(tracker, "url", default="")
            tier = _read(tracker, "tier", default=-1)
            if url and tier >= 0:
                urls.append(str(url))
        return urls

    trackers = _read(torrent, "trackers", default=[]) or []
    urls = []
    for tracker in trackers:
        tier = _read(tracker, "tier", default=-1)
        announce = _read(tracker, "announce", default="")
        if announce and tier >= 0:
            urls.append(str(announce))
    return urls
