"""验证下载中心总览累计计数。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.controller import handlers
from app.plugins.downloadmanagerlocal.model import state
from app.plugins.downloadmanagerlocal.model.state import load_transfer_stats
from app.plugins.downloadmanagerlocal.service import transfer as transfer_service
from bencode import bencode


class FakePlugin:
    """提供总览和转种测试所需的最小插件行为。"""

    def __init__(self, data: dict | None = None) -> None:
        """初始化内存持久化数据与总览状态。"""
        self.data = dict(data or {})
        self._transfer_enabled = True
        self._transfer_active = True
        self._transfer_fallback_enabled = True
        self._iyuu_enabled = True
        self._iyuu_success = 0
        self._iyuu_fail = 0
        self._iyuu_cached = 0
        self._iyuu_success_caches = ["seed-a", "SEED-A", "seed-b"]
        self._iyuu_error_caches = ["seed-c", "seed-d"]
        self._iyuu_permanent_error_caches = ["SEED-D", "seed-e"]
        self._rename_enabled = True
        self._seed_autostart = True
        self._seed_skipverify = False
        self._upload_limit_enabled = False

    def get_data(self, key: str):
        """读取内存持久化数据。"""
        return self.data.get(key)

    def save_data(self, key: str, value) -> None:
        """写入内存持久化数据。"""
        self.data[key] = value

    @staticmethod
    def _diagnostics() -> dict:
        """返回空诊断摘要。"""
        return {"rename_history": {}}

    @staticmethod
    def rename_archive_stats() -> dict:
        """返回空归档统计。"""
        return {}


def test_overview_uses_persisted_transfer_and_iyuu_totals(monkeypatch) -> None:
    """总览必须返回累计与今日的转种、IYUU 持久化统计。"""
    today = state.today_stamp()
    plugin = FakePlugin({
        "transfer_stats": {
            "schema_version": 2,
            "success_total": 12,
            "fallback_success": 4,
            "today_date": today,
            "today_success": 5,
            "today_fallback": 2,
        },
        "iyuu_stats": {
            "schema_version": 1,
            "success_total": 158,
            "fail_total": 75,
            "today_date": today,
            "today_success": 6,
            "today_fail": 1,
        },
    })
    monkeypatch.setattr(handlers, "get_upload_limit_status", lambda _plugin: {})
    monkeypatch.setattr(handlers, "_speed_monitor_overview", lambda _plugin: {})

    result = handlers.api_overview(plugin)

    assert result.cards["transfer"]["success_total"] == 12
    assert result.cards["transfer"]["fallback_success"] == 4
    assert result.cards["transfer"]["today_success"] == 5
    assert result.cards["transfer"]["today_fallback"] == 2
    assert result.cards["iyuu"]["success_total"] == 158
    assert result.cards["iyuu"]["fail_total"] == 75
    assert result.cards["iyuu"]["today_success"] == 6
    assert result.cards["iyuu"]["today_fail"] == 1
    assert result.cards["iyuu"]["success"] == 0
    assert result.cards["iyuu"]["fail"] == 0
    assert result.cards["pieces"] == {"configured": False, "enabled": False, "today_success": 0, "today_fail": 0, "success_total": 0}
    plugin._pieces_site_keys = '测试站:/lookup,demo'
    plugin._enabled, plugin._iyuu_token, plugin._iyuu_downloaders = True, 'test', ['QB']
    state.record_pieces_result(plugin, success=True)
    state.record_pieces_result(plugin, success=False)
    updated = handlers.api_overview(plugin)
    assert updated.cards["pieces"] == {"configured": True, "enabled": True, "today_success": 1, "today_fail": 1, "success_total": 1}
    assert updated.cards["iyuu"] == result.cards["iyuu"]
    plugin._iyuu_enabled = False
    assert handlers.api_overview(plugin).cards["pieces"]["enabled"] is False


@pytest.mark.parametrize(
    ("enabled", "transfer_enabled", "source", "target", "path_kind", "titles"),
    [
        (True, True, "", "offline", "missing", ["源下载器未配置", "目标下载器不可用", "源种子目录未配置"]),
        (True, True, "offline", "", "absent", ["源下载器不可用", "目标下载器未配置", "源种子目录不可访问"]),
        (True, True, "source", "target", "file", ["源种子目录不可访问"]),
        (True, True, "source", "target", "denied", ["源种子目录不可访问"]),
        (True, True, "source", "target", "directory", []),
        (True, False, "", "offline", "denied", []),
        (False, True, "offline", "", "missing", []),
    ],
)
def test_overview_reports_only_enabled_transfer_blockers(
    monkeypatch, tmp_path, enabled, transfer_enabled, source, target, path_kind, titles,
):
    from app.plugins.downloadmanagerlocal.service import overview

    plugin = FakePlugin()
    plugin._enabled = enabled
    plugin._transfer_enabled = transfer_enabled
    path = tmp_path / "source"
    if path_kind == "file":
        path.touch()
    elif path_kind == "directory":
        path.mkdir()
    elif path_kind == "denied":
        denied = Mock(side_effect=PermissionError)
        monkeypatch.setattr(overview.os, "scandir", denied)
    plugin._fromtorrentpath = "" if path_kind == "missing" else str(path)
    plugin._diagnostics = lambda: {
        "downloaders": {
            key: {"configured": bool(name), "name": name, "available": bool(name and name != "offline")}
            for key, name in (("from", source), ("to", target))
        }
    }
    monkeypatch.setattr(handlers, "get_upload_limit_status", lambda _: {})
    monkeypatch.setattr(handlers, "_speed_monitor_overview", lambda _: {})

    result = handlers.api_overview(plugin)
    transfer = next(item for item in result.modules if item.key == "transfer")
    assert [item["title"] for item in transfer.blockers] == titles
    assert all(item["detail"] for item in transfer.blockers)
    assert transfer.state == ("disabled" if not (enabled and transfer_enabled) else "blocked" if titles else "idle")
    if path_kind == "denied":
        assert denied.call_count == int(enabled and transfer_enabled)


def test_transfer_successes_persist_total_and_fallback_subset(monkeypatch, tmp_path: Path) -> None:
    """成功转种必须累计总数，并只把兜底扫描计入兜底子集。"""
    info = {"name": "Example", "length": 1, "piece length": 16, "pieces": b"a" * 20}
    source_hash = hashlib.sha1(bencode(info)).hexdigest()
    (tmp_path / f"{source_hash}.torrent").write_bytes(bencode({"info": info}))

    class SourceDownloader:
        """返回一个已完成任务的源下载器替身。"""

        @staticmethod
        def get_completed_torrents() -> list[dict]:
            """返回单个已完成任务。"""
            return [{"hash": source_hash}]

    class TargetDownloader:
        """模拟尚未存在目标任务的下载器替身。"""

        @staticmethod
        def get_torrents(ids=None):
            """返回空目标查询结果。"""
            return [], None

    plugin = FakePlugin()
    source_service = SimpleNamespace(name="源下载器", type="transmission", instance=SourceDownloader())
    target_service = SimpleNamespace(name="目标下载器", type="transmission", instance=TargetDownloader())
    plugin._fromdownloader = "source"
    plugin._todownloader = "target"
    plugin._fromtorrentpath = str(tmp_path)
    plugin._event = SimpleNamespace(is_set=lambda: False)
    plugin._delay_minutes = 25
    plugin._nopaths = ""
    plugin._includecategory = ""
    plugin._transferemptylabel = True
    plugin._nolabels = ""
    plugin._includelabels = ""
    plugin._deleteduplicate = False
    plugin._frompath = "/downloads"
    plugin._topath = "/downloads"
    plugin._deletesource = False
    plugin._notify = False
    plugin.service_info = lambda downloader_id: source_service if downloader_id == "source" else target_service
    plugin.get_hash = lambda torrent, _type: torrent["hash"]
    plugin.get_save_path = lambda _torrent, _type: "/downloads/example"
    plugin.get_label = lambda _torrent, _type: []
    plugin.get_category = lambda _torrent, _type: ""
    plugin.convert_save_path = lambda path, _source, _target: path
    plugin._register_seed_recheck = lambda *_args: None
    plugin._retry_failed_renames = lambda _service: None

    monkeypatch.setattr(transfer_service, "validate_config", lambda _plugin: True)
    monkeypatch.setattr(transfer_service, "download_torrent", lambda *_args, **_kwargs: source_hash)
    monkeypatch.setattr(transfer_service, "post_transfer_process", lambda *_args: True)
    monkeypatch.setattr(transfer_service, "is_downloader_type", lambda *_args, **_kwargs: False)

    transfer_service.transfer(plugin, trigger_source="事件驱动")
    transfer_service.transfer(plugin, trigger_source="兜底扫描")

    assert load_transfer_stats(plugin) == {
        "schema_version": 2,
        "success_total": 2,
        "fallback_success": 1,
        "today_date": state.today_stamp(),
        "today_success": 2,
        "today_fallback": 1,
    }


def test_page_uses_today_and_cumulative_counter_copy() -> None:
    """详情页必须展示今日与累计的转种、IYUU 计数。"""
    page_source = (
        Path(__file__).resolve().parents[3]
        / "plugins.v3/downloadmanagerlocal/frontend/src/components/Page.vue"
    ).read_text(encoding="utf-8")

    assert (
        "今日 ${cards.transfer?.today_success || 0}"
        " · 兜底 ${cards.transfer?.today_fallback || 0}"
        " · 累计 ${Math.max(0, (cards.transfer?.success_total || 0) - (cards.transfer?.today_success || 0))}" in page_source
    )
    assert (
        "成功 ${cards.iyuu?.today_success || 0}"
        " · 失败 ${cards.iyuu?.today_fail || 0}"
        " · 累计 ${Math.max(0, (cards.iyuu?.success_total || 0) - (cards.iyuu?.today_success || 0))}" in page_source
    )
    assert "兜底服务已启用" not in page_source
