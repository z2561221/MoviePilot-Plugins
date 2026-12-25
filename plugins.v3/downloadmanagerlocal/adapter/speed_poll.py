"""速度采样的发现与定向回读，未知能力保持完整读取兼容。"""

from math import isfinite
from types import SimpleNamespace

from ..utils.torrent_adapter import get_hash, poll_downloader, poll_success


class RelevantTasks:
    """在归一化前剔除明确已完成、且未被跟踪的原始任务。"""

    def __init__(self, instance, kind, tracked):
        self.instance, self.kind, self.tracked = instance, kind, tracked

    def get_torrents(self):
        response = self.instance.get_torrents()
        rows, error = response if isinstance(response, tuple) and len(response) == 2 else (response, None)
        if error or rows is None:
            return response
        selected = []
        for row in rows:
            progress = row.get("progress") if self.kind == "qbittorrent" else getattr(row, "percent_done", None)
            completed = isinstance(progress, (float, int)) and not isinstance(progress, bool) and isfinite(progress) and progress >= 1
            if not completed or str(get_hash(row, self.kind)).lower() in self.tracked:
                selected.append(row)
        return selected, None


def poll_speed_tasks(instance, downloader_id, kind, tracked, *, poller=poll_downloader, stopped=None):
    """QB 原生发现未完成任务，已跟踪任务另读以保留完成与消失语义。"""
    tracked = set(tracked)
    client = getattr(instance, "qbc", None) if kind == "qbittorrent" else None
    discover = getattr(client, "torrents_info", None)
    if not callable(discover):
        return poller(RelevantTasks(instance, kind, tracked), downloader_id, kind)
    source = SimpleNamespace(get_torrents=lambda: (discover(status_filter="incomplete"), None))
    discovery = poller(source, downloader_id, kind)
    if not discovery.success or (stopped is not None and stopped()):
        return discovery
    known = poller(instance, downloader_id, kind, ids=sorted(tracked)) if tracked else poll_success([])
    if not known.success:
        return known
    snapshots = {item.torrent_hash: item for item in discovery.items}
    snapshots.update({item.torrent_hash: item for item in known.items})
    return poll_success(list(snapshots.values()))
