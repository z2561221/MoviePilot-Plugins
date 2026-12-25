"""部分下载的有效字节、首次观察预算和完成统计回归。"""

import runpy
from pathlib import Path

import pytest
from app.plugins.downloadmanagerlocal.service import speed_monitor as monitor
from app.plugins.downloadmanagerlocal.utils import torrent_adapter as adapter
from transmission_rpc import Torrent

_FIXTURES = runpy.run_path(str(Path(__file__).with_name("test_speed_monitor_completion.py")))
_HASH = "b" * 40


def partial_task(kind, *, remaining=400, include_wanted_size=True):
    """已选 2000 字节，累计流量混入未选文件和重下流量。"""
    if kind == "qbittorrent":
        row = {
            "hash": _HASH, "name": "Partial download", "state": "downloading",
            "total_size": 10_000, "downloaded": 9000, "added_on": 100,
            "size": 2000, "amount_left": remaining, "progress": 1 - remaining / 2000,
            "save_path": "/downloads", "dlspeed": 100,
        }
        if not include_wanted_size:
            row.pop("size")
        return row
    fields = {
        "id": 1, "hashString": _HASH, "name": "Partial download", "status": 4,
        "totalSize": 10_000, "downloadedEver": 12_000, "addedDate": 100,
        "sizeWhenDone": 2000, "leftUntilDone": remaining,
        "percentDone": 1 - remaining / 2000, "downloadDir": "/downloads",
        "group": "", "rateDownload": 100,
    }
    if not include_wanted_size:
        fields.pop("sizeWhenDone")
    return Torrent(fields=fields)


def make_plugin(kind, row):
    """复用现有内存宿主，使用公开扫描入口计算 ETA。"""
    downloader = _FIXTURES["MutableDownloader"]([row])
    plugin = _FIXTURES["FakePlugin"](downloader, kind, "D")
    plugin._speed_monitor_mode = "manual"
    plugin._speed_monitor_manual_speed_bps = {"D": 100}
    plugin._speed_monitor_grace_minutes = 0
    plugin._speed_monitor_tolerance = 1.5
    plugin._speed_monitor_notify = False
    return plugin, downloader


@pytest.mark.parametrize("kind", ["qbittorrent", "transmission"])
def test_partial_download_eta_uses_only_wanted_remaining_bytes(kind):
    """首次预算为尚缺的 400 字节，速度 100 B/s 对应 4 秒。"""
    plugin, downloader = make_plugin(kind, partial_task(kind))
    first = monitor.scan_speed_monitor(plugin, now=1000)

    assert not first["errors"]
    assert first["created_sessions"] == 1
    session = plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"]
    assert session.start_remaining_bytes == 400

    downloader.response = ([partial_task(kind, remaining=200)], None)
    second = monitor.scan_speed_monitor(plugin, now=1001)

    assert not second["errors"]
    assert session.status == "active"
    assert session.total_bytes == 2000
    assert session.last_downloaded_bytes == 1800
    assert session.decision["expected_seconds"] == pytest.approx(4.0)
    assert session.decision["progress"] == pytest.approx(0.9)


def test_old_transmission_host_without_size_when_done_keeps_wanted_eta():
    """旧宿主仅提供剩余字节和完成率时，累计下载量也不能提前结案。"""
    plugin, downloader = make_plugin(
        "transmission", partial_task("transmission", include_wanted_size=False),
    )
    first = monitor.scan_speed_monitor(plugin, now=1000)

    assert not first["errors"]
    assert first["created_sessions"] == 1
    session = plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"]
    assert session.start_remaining_bytes == 400

    downloader.response = ([partial_task(
        "transmission", remaining=200, include_wanted_size=False,
    )], None)
    monitor.scan_speed_monitor(plugin, now=1001)

    assert session.status == "active"
    assert session.decision["expected_seconds"] == pytest.approx(4.0)


@pytest.mark.parametrize("kind", ["qbittorrent", "transmission"])
def test_partial_download_completion_records_only_selected_byte_delta(kind):
    """完成统计只记录观察后新增的 400 字节，保留累计流量原值。"""
    row = partial_task(kind)
    original_traffic = row["downloaded"] if kind == "qbittorrent" else row.fields["downloadedEver"]
    plugin, downloader = make_plugin(kind, row)
    monitor.scan_speed_monitor(plugin, now=1000)
    downloader.response = ([partial_task(kind, remaining=200)], None)
    monitor.scan_speed_monitor(plugin, now=1001)
    completed = partial_task(kind, remaining=0)
    if kind == "qbittorrent":
        completed["state"] = "uploading"
    else:
        completed.fields["status"] = 6
    downloader.response = ([completed], None)
    monitor.scan_speed_monitor(plugin, now=1002)

    session = plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"]
    assert session.status == "completed"
    assert session.completion_stats["observed_bytes"] == 400
    current_traffic = row["downloaded"] if kind == "qbittorrent" else row.fields["downloadedEver"]
    assert current_traffic == original_traffic


def test_transmission_sparse_wanted_properties_do_not_turn_poll_into_error():
    """真实库属性缺字段会抛 KeyError，旧宿主仍须回退成功采样。"""
    row = partial_task("transmission", include_wanted_size=False)
    plugin, _downloader = make_plugin("transmission", row)

    result = monitor.scan_speed_monitor(plugin, now=1000)

    assert not result["errors"]
    assert result["created_sessions"] == 1
    assert plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"].start_remaining_bytes == 400


@pytest.mark.parametrize("remaining", [0, 400])
def test_qb_wanted_remaining_zero_is_not_treated_as_a_missing_field(remaining):
    """零值与缺字段有不同语义，已有文件被选中时应正确识别完成。"""
    row = partial_task("qbittorrent", remaining=remaining)
    snapshot = adapter.normalize_torrent(row, "D", "qbittorrent")
    plugin, _downloader = make_plugin("qbittorrent", row)
    result = monitor.scan_speed_monitor(plugin, now=1000)

    assert not result["errors"]
    if remaining == 0:
        assert snapshot.state_category == adapter.TORRENT_COMPLETED
        assert result["created_sessions"] == 0
    else:
        assert snapshot.state_category == adapter.TORRENT_ACTIVE
        assert plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"].start_remaining_bytes == remaining


def test_missing_wanted_metadata_retains_legacy_monitor_budget():
    """旧输入没有任何已选字段时，仍按既有字节口径计算。"""
    row = {
        "hash": _HASH, "name": "Legacy", "total_size": 10_000,
        "downloaded": 1000, "state": "downloading", "dlspeed": 100,
    }
    plugin, _downloader = make_plugin("qbittorrent", row)

    result = monitor.scan_speed_monitor(plugin, now=1000)

    assert not result["errors"]
    session = plugin._speed_monitor_runtime.sessions[f"D:{_HASH}"]
    assert session.start_remaining_bytes == 9000
