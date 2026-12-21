"""转种候选筛选：复用调用方保护快照，保持延迟和标签过滤合同。"""

import ntpath
import posixpath

from app.sdk.logging import logger

from .coordination import task_blocked


def _within_path(root, candidate):
    """按下载器路径语法核验路径段祖先关系。"""
    root_text = str(root or "").strip()
    candidate_text = str(candidate or "").strip()
    if not root_text or not candidate_text:
        return False
    windows_path = bool(ntpath.splitdrive(root_text)[0] or ntpath.splitdrive(candidate_text)[0]
                        or root_text.startswith(("\\\\", "//"))
                        or candidate_text.startswith(("\\\\", "//")))
    path_module = ntpath if windows_path else posixpath
    normalized_root = path_module.normcase(path_module.normpath(root_text))
    normalized_candidate = path_module.normcase(path_module.normpath(candidate_text))
    try:
        return path_module.commonpath((normalized_root, normalized_candidate)) == normalized_root
    except ValueError:
        return False


def select_candidates(plugin, from_service, torrents, trigger_source, generation, *, stopped, delay_status):
    trans_torrents = []
    for torrent in torrents:
        if stopped(plugin, generation):
            logger.info("转移服务停止")
            return

        if task_blocked(plugin, from_service.name, torrent, from_service.type):
            continue
        hash_str = plugin.get_hash(torrent, from_service.type)
        save_path = plugin.get_save_path(torrent, from_service.type)

        should_wait, age_minutes, delay_minutes = delay_status(
            plugin,
            torrent,
            from_service.type,
            trigger_source,
        )
        if should_wait:
            logger.info(
                f"种子 {hash_str} 完成仅 {age_minutes:.1f} 分钟，"
                f"不足延迟 {delay_minutes} 分钟，跳过"
            )
            continue

        if plugin._nopaths and save_path:
            excluded_paths = [path.strip() for path in plugin._nopaths.splitlines() if path.strip()]
            if any(_within_path(path, save_path) for path in excluded_paths):
                logger.info(f"种子 {hash_str} 保存路径 {save_path} 不需要转移，跳过 ...")
                continue

        torrent_labels = plugin.get_label(torrent, from_service.type)
        torrent_category = plugin.get_category(torrent, from_service.type)
        is_torrent_labels_empty = torrent_labels == [''] or torrent_labels == [] or torrent_labels is None
        if is_torrent_labels_empty:
            torrent_labels = []

        if plugin._includecategory:
            if torrent_category not in plugin._includecategory.split(','):
                logger.info(f"种子 {hash_str} 不含有转移分类 {plugin._includecategory}，跳过 ...")
                continue
        if is_torrent_labels_empty:
            if not plugin._transferemptylabel:
                continue
        else:
            if plugin._nolabels:
                is_skip = False
                for label in plugin._nolabels.split(','):
                    if label in torrent_labels:
                        logger.info(f"种子 {hash_str} 含有不转移标签 {label}，跳过 ...")
                        is_skip = True
                        break
                if is_skip:
                    continue
            if plugin._includelabels:
                is_skip = False
                for label in plugin._includelabels.split(','):
                    if label not in torrent_labels:
                        logger.info(f"种子 {hash_str} 不含有转移标签 {label}，跳过 ...")
                        is_skip = True
                        break
                if is_skip:
                    continue

        trans_torrents.append({
            "hash": hash_str,
            "save_path": save_path,
            "torrent": torrent
        })

    return trans_torrents
