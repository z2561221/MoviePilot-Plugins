"""IYUU/Pieces 已接收目标的校验、命名与标签后处理。"""

from app.sdk.logging import logger

from ..utils.operation_errors import OPERATION_ERRORS
from ..utils.torrent_adapter import get_label, get_tracker_urls


def finish_target(plugin, service, download_id, source_hash, generation, force_verify=False, *, stopped, is_downloader) -> bool:
    """对已接收的辅种目标执行可重试后处理。"""
    dl = service.instance
    dl_type = service.type

    if force_verify:
        from .recheck import register_seed_recheck

        if dl.recheck_torrents(ids=[download_id]) is False or stopped(plugin, generation):
            return False
        register_seed_recheck(plugin, service.name, [download_id], "pieces")

    elif is_downloader("qbittorrent", service=service):
        if plugin._seed_skipverify and not force_verify:
            if plugin._seed_autostart:
                logger.info(f"IYUU辅种：{download_id} 跳过校验，自动开始")
                plugin._register_seed_recheck(service.name, [download_id], "iyuu")
            else:
                logger.info(f"IYUU辅种：{download_id} 跳过校验，等待手动开始")
        else:
            logger.info(f"IYUU辅种：qbittorrent 开始校验 {download_id}")
            if dl.recheck_torrents(ids=[download_id]) is False:
                return False
            if stopped(plugin, generation):
                return False
            plugin._register_seed_recheck(service.name, [download_id], "iyuu")
    else:
        plugin._register_seed_recheck(service.name, [download_id], "iyuu")

    if stopped(plugin, generation):
        return False
    if plugin._rename_enabled:
        try:
            torrents, _ = dl.get_torrents(ids=[download_id])
            if stopped(plugin, generation):
                return False
            if torrents:
                t = torrents[0]
                torrent_name = t.get("name", "") if dl_type == "qbittorrent" else t.name
                save_path_t = t.get("save_path", "") if dl_type == "qbittorrent" else t.download_dir
                if torrent_name:
                    reused = plugin._rename_iyuu_torrent_by_source_record(
                        dl=dl, dl_type=dl_type, torrent_hash=download_id,
                        torrent_name=torrent_name, source_hash=source_hash
                    )
                    if not reused and not stopped(plugin, generation):
                        plugin._rename_torrent(dl, dl_type, download_id, torrent_name, save_path_t)
        except OPERATION_ERRORS as e:
            logger.error(f"IYUU辅种后重命名失败（{type(e).__name__}）")

    if stopped(plugin, generation):
        return False
    if plugin._tag_enabled:
        try:
            torrents, _ = dl.get_torrents(ids=[download_id])
            if stopped(plugin, generation):
                return False
            if torrents:
                t = torrents[0]
                tags = get_label(t, dl_type)
                trackers = get_tracker_urls(t, dl_type)
                plugin._tag_torrent(dl, dl_type, download_id, tags, trackers)
        except OPERATION_ERRORS as e:
            logger.error(f"IYUU辅种后打标签失败（{type(e).__name__}）")

    return True
