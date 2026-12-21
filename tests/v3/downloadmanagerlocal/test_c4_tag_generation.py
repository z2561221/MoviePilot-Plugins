"""C4 标签并发、补全 worker 代次和 qB Tracker 读取失败回归。"""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import lifecycle, site_tag, tag_completion

from .test_site_tag import MemoryDownloader
from .test_tag_completion_async import FakeTagCompletionPlugin, _capture_scheduler


@pytest.fixture
def tag_case(monkeypatch):
    """配置可识别站点及无后台动作的插件，保留真实标签服务。"""
    monkeypatch.setattr(site_tag, "load_tracker_directory", lambda: {"tracker.example": "彩虹岛"})
    log = Mock()
    monkeypatch.setattr(site_tag, "logger", log)
    plugin = SimpleNamespace(
        _tracker_mappings={}, _tag_siteprefix="", _tag_enabled=True,
        _rename_enabled=False, _seed_skipverify=True, _seed_autostart=False,
        _transfer_stop_generation=0, _register_seed_recheck=Mock(),
    )
    plugin._tag_torrent = lambda *args: site_tag.tag_torrent(plugin, *args)
    return SimpleNamespace(plugin=plugin, log=log)


def test_transmission_site_tag_keeps_labels_added_after_its_snapshot(tag_case):
    """TR 首次读取后并发新增的普通标签不能被站点标签写回覆盖。"""
    downloader = MemoryDownloader("transmission", ["保种"])
    read = downloader.get_torrents
    raced = False

    def read_then_add_label(ids):
        nonlocal raced
        rows = read(ids)
        if not raced:
            raced = True
            downloader.labels.append("并发添加")
        return rows

    downloader.get_torrents = read_then_add_label
    assert site_tag.tag_torrent(
        tag_case.plugin, downloader, "transmission", "target-hash", ["保种"],
        ["https://tracker.example/announce"],
    ) is True
    assert set(downloader.labels) == {"保种", "并发添加", "彩虹岛"}


def test_transmission_completion_remerges_labels_after_concurrent_host_update(tag_case, monkeypatch):
    """标签补全的 TR 整组替换在并发新增后重新合并当前标签。"""
    downloader = MemoryDownloader("transmission", ["保种"])
    plugin = tag_case.plugin
    plugin._fromdownloader = ""
    plugin.service_info = lambda name: SimpleNamespace(
        name=name, type="transmission", instance=downloader,
    )
    original_read = site_tag._read_download_torrents
    raced = False

    def read(instance, *, ids=None):
        nonlocal raced
        result = original_read(instance, ids=ids)
        if not raced:
            raced = True
            downloader.labels.append("宿主新标签")
        return result

    monkeypatch.setattr(site_tag, "_read_download_torrents", read)
    result = site_tag.execute_tag_completion(plugin, [{
        "downloader": "target", "kind": "site", "tag": "彩虹岛", "hashes": ["target-hash"],
    }])

    assert result["code"] == 0
    assert set(downloader.labels) == {"保种", "宿主新标签", "彩虹岛"}


@pytest.mark.parametrize("stop_state_failure", [False, True])
def test_claimed_tag_completion_worker_cannot_borrow_reloaded_stop_state(
    tmp_path, monkeypatch, stop_state_failure,
):
    """任务领取后 reload 替换 event 和 generation 时，旧 worker 不启动扫描。"""
    plugin = FakeTagCompletionPlugin(tmp_path)
    plugin._transfer_stop_generation = 10
    plugin._event = threading.Event()
    jobs = _capture_scheduler(monkeypatch)
    accepted = tag_completion.submit_tag_completion_scan(plugin, ["QB"], "old-request")
    old_event = plugin._tag_completion_stop_event
    entered_boundary = threading.Event()
    release_worker = threading.Event()
    real_task_lock = tag_completion._task_lock
    held = threading.RLock()
    captured_once = False

    class ClaimBoundary:
        """在状态保存后的锁边界暂停 worker，允许真实 stop 路径切换运行态。"""

        def __enter__(self):
            held.acquire()
            return self

        def __exit__(self, *_args):
            nonlocal captured_once
            held.release()
            if threading.current_thread().name == "old-tag-worker" and not captured_once:
                captured_once = True
                entered_boundary.set()
                assert release_worker.wait(3)

    def task_lock(owner):
        if owner is plugin:
            return ClaimBoundary()
        return real_task_lock(owner)

    monkeypatch.setattr(tag_completion, "_task_lock", task_lock)
    host_reads = []

    def lookup_service(name):
        host_reads.append(name)
        return SimpleNamespace(name=name, type="qbittorrent", instance=SimpleNamespace(
            get_torrents=lambda **_options: ([], False),
        ))

    plugin.service_info = lookup_service

    for name in ("stop_sync_delete", "stop_seed_recheck_worker", "stop_upload_limit_worker",
                 "stop_speed_monitor_worker", "stop_auto_delete", "clear_transfer_schedule",
                 "stop_speed_monitor_runtime"):
        monkeypatch.setattr(lifecycle, name, lambda *_args, **_kwargs: None)
    monkeypatch.setattr(lifecycle.reseed, "stop", lambda *_args, **_kwargs: None)
    if stop_state_failure:
        def failed_stop(_owner):
            raise OSError("task state unavailable")

        monkeypatch.setattr(lifecycle, "stop_tag_completion_task", failed_stop)

    worker = threading.Thread(
        name="old-tag-worker", target=jobs[0][2], kwargs=jobs[0][3],
    )
    worker.start()
    try:
        assert entered_boundary.wait(2)
        lifecycle.stop_plugin_service(plugin)
        assert old_event.is_set() is (not stop_state_failure)
        plugin._event.clear()
        tag_completion.recover_tag_completion_task(plugin)
        replacement = tag_completion.submit_tag_completion_scan(plugin, ["TR"], "new-request")
        new_event = plugin._tag_completion_stop_event
        assert replacement["task_id"] != accepted["task_id"]
        assert new_event is not old_event and not new_event.is_set()
    finally:
        release_worker.set()
        worker.join(3)

    assert not worker.is_alive()
    assert host_reads == []
    assert plugin._tag_completion_stop_event is new_event
    assert tag_completion.get_tag_completion_status(plugin)["task_id"] == replacement["task_id"]


class QbTorrentWithTrackerFailure(dict):
    """旧宿主 qB 任务字典包含主 Tracker，完整列表属性调用失败。"""

    @property
    def trackers(self):
        raise RuntimeError("tracker API unavailable")


def test_qb_full_tracker_failure_does_not_use_primary_tracker_for_official_tag(monkeypatch):
    """qB 完整 Tracker 读取失败时，单主 Tracker 不能授权替换官种标签。"""
    plugin = SimpleNamespace(
        _fromdownloader="",
        _torrent_tags=[],
        _iyuu_labelsafterseed="",
        _tag_enabled=False,
        _tag_siteprefix="🏠",
        _tag_official_enabled=True,
        _tag_official_prefix="🏅",
        _official_groups={"青蛙": {"frog"}},
        _tracker_mappings={},
        _custom_tracker_mappings={},
    )
    torrent = QbTorrentWithTrackerFailure({
        "hash": "target-hash",
        "name": "Release-FROG",
        "tags": "来源组",
        "tracker": "https://tracker.example/announce",
    })
    service = SimpleNamespace(
        name="QB", type="qbittorrent", instance=SimpleNamespace(
            get_torrents=lambda: ([torrent], False),
        ),
    )
    plugin.service_info = lambda _name: service
    monkeypatch.setattr(site_tag, "load_tracker_directory", lambda: {"tracker.example": "青蛙"})

    result = site_tag.scan_tag_completion(plugin, ["QB"])

    assert result["downloaders"][0]["tags"] == []
    assert result["downloaders"][0]["missing_count"] == 0
