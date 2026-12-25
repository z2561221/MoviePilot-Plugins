"""C4 手动标签清理范围、回读与站点/官种开关独立性。"""

from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.service import site_tag
from app.plugins.downloadmanagerlocal.utils.official_tag import apply_official


class FakeTransmissionTags:
    """模拟会整组替换标签且可让回读失败的 Transmission。"""

    def __init__(self, labels):
        self.labels = list(labels)
        self.reads = 0
        self.fail_read_number = None

    def get_torrents(self, ids=None):
        self.reads += 1
        if self.reads == self.fail_read_number:
            return None, RuntimeError("read failed")
        hashes = ids or ["h1"]
        return [SimpleNamespace(hashString=value, labels=list(self.labels)) for value in hashes
                if value == "h1"], None

    def set_torrent_tag(self, *, ids, tags):
        self.labels = list(tags)
        return True


def _cleanup_plugin(service):
    """构造仅包含人工标签清理必需字段的插件替身。"""
    plugin = SimpleNamespace(
        _transfer_stop_generation=0,
        _torrent_tags=[],
        _iyuu_labelsafterseed="",
        _tag_siteprefix="🏠",
        _tag_official_prefix="🏅",
        _tag_official_enabled=False,
        service_info=lambda _name: service,
    )
    return plugin


def test_manual_qb_tag_cleanup_requires_readback_after_successful_write():
    """qB 接口回报成功但标签仍存在时不能虚报移除成功。"""
    downloader = SimpleNamespace(
        remove_torrents_tag=lambda **_kwargs: True,
        get_torrents=lambda **_kwargs: ([{"hash": "h1", "tags": "temp"}], False),
    )

    result = site_tag._remove_tag_snapshot(downloader, "temp", ["h1"])

    assert result["ok"] is False
    assert result["removed"] == 0
    assert result["failed_hashes"] == ["h1"]


def test_manual_cleanup_over_1000_items_is_explicitly_rejected():
    """超出手动清理上限应整批拒绝，不能静默丢掉尾部项目。"""
    writes = []
    downloader = SimpleNamespace(
        remove_torrents_tag=lambda **kwargs: writes.append(kwargs) or True,
        get_torrents=lambda **_kwargs: ([], False),
        delete_torrents_tag=lambda **_kwargs: True,
    )
    service = SimpleNamespace(type="qbittorrent", instance=downloader)
    plugin = _cleanup_plugin(service)
    removals = [{"downloader": "QB", "tag": "temp", "hashes": [f"h{index}"]}
                for index in range(1001)]

    result = site_tag.execute_tag_cleanup(plugin, removals)

    assert result["code"] == 1
    assert "1000" in result["msg"]
    assert not result["removed"]
    assert not writes


def test_transmission_mixed_missing_hashes_are_reported_as_skipped():
    """TR 同批只有部分任务可用时，缺失 hash 要单独列为跳过。"""
    downloader = FakeTransmissionTags(["temp", "keep"])
    service = SimpleNamespace(type="transmission", instance=downloader)
    plugin = _cleanup_plugin(service)

    result = site_tag.execute_tag_cleanup(plugin, [{
        "downloader": "TR", "tag": "temp", "hashes": ["h1", "missing"],
    }])

    assert result["removed"] == [{
        "downloader": "TR", "tag": "temp", "hashes": ["h1"], "ok": True,
        "removed": 1, "definition_deleted": False,
    }]
    assert result["skipped"]
    assert result["skipped"][0]["hashes"] == ["missing"]
    assert not result["failed"]


def test_transmission_failed_readback_reports_updated_targets_as_failed():
    """TR 已写入但回读失败时必须保留每个未确认目标的失败回执。"""
    downloader = FakeTransmissionTags(["temp", "keep"])
    downloader.fail_read_number = 3

    result = site_tag._remove_tag_snapshot(downloader, "temp", ["h1"], "transmission")

    assert result["ok"] is False
    assert result["failed_hashes"] == ["h1"]
    assert result["removed_hashes"] == []


@pytest.mark.parametrize(
    ("site_enabled", "official_enabled"),
    [(False, False), (False, True), (True, False), (True, True)],
)
def test_site_and_official_tag_switches_are_independent(
    monkeypatch, site_enabled, official_enabled,
):
    """站点开关只控制站点标签，官种开关只控制官种标签。"""
    monkeypatch.setattr(site_tag, "load_tracker_directory", lambda: {"tracker.example": "青蛙"})
    plugin = SimpleNamespace(
        _tag_enabled=site_enabled,
        _tag_siteprefix="🏠",
        _tag_official_enabled=official_enabled,
        _tag_official_prefix="🏅",
        _official_groups={"青蛙": {"frog"}},
        _tracker_mappings={},
        _custom_tracker_mappings={},
        _torrent_tags=[],
        _iyuu_labelsafterseed="",
    )

    expected = site_tag._expected_completion_tags(
        plugin, "QB", {"hash": "h1", "name": "Release-FROG", "tracker": ""},
        "qbittorrent", source_service=None, site_cache={}, transfer_cache={},
        iyuu_cache={}, data_snapshot={},
        tracker_urls=["https://tracker.example/announce"],
    )

    assert expected["site"] == ({"🏠青蛙"} if site_enabled else set())
    assert expected["official"] == ({"🏅官种"} if official_enabled else set())


def test_official_role_replacement_preserves_host_anchor_and_custom_tags():
    """官种替换旧角色标签时，保留宿主锚点和其它自定义用途标签。"""
    original = ["已整理", "自定义", "🏠青蛙", "⏩转种"]

    result = apply_official(original, "🏅官种")

    assert result == ["已整理", "自定义", "🏠青蛙", "🏅官种"]


def test_mixed_failed_write_and_failed_verification_keep_both_hashes():
    class Mixed:
        wrote = False

        def get_torrents(self, ids):
            if self.wrote:
                return None, True
            return [SimpleNamespace(hashString=h, labels=["temp", "keep"]) for h in ids], None

        def set_torrent_tag(self, *, ids, tags):
            self.wrote = ids == "h2"
            return self.wrote

    result = site_tag._remove_tag_snapshot(Mixed(), "temp", ["h1", "h2"], "transmission")
    assert result["failed_hashes"] == ["h1", "h2"]
    assert not result["removed_hashes"]


def test_manual_cleanup_merges_new_label_before_overwriting_transmission():
    class Changed(FakeTransmissionTags):
        def get_torrents(self, ids=None):
            rows = super().get_torrents(ids)
            if self.reads == 1:
                self.labels.append("new")
            return rows

    dl = Changed(["temp", "keep"])
    assert site_tag._remove_tag_snapshot(dl, "temp", ["h1"], "transmission")["ok"]
    assert dl.labels == ["keep", "new"]


def test_transfer_history_is_indexed_by_destination_and_source():
    data = {"source-first": {"transfer_state": "completed", "to_download": "dest", "to_download_id": "Second"}}
    source = SimpleNamespace(name="source")
    cache = {}
    assert site_tag.has_transfer_history("dest", "second", source, cache, data)
    assert not site_tag.has_transfer_history("other", "second", source, cache, data)
    assert not site_tag.has_transfer_history("dest", "second", SimpleNamespace(name="other"), cache, data)


def test_official_repair_preserves_role_like_user_tag_and_host_tag(monkeypatch):
    monkeypatch.setattr(site_tag, "settings", SimpleNamespace(TORRENT_TAG="辅种"))
    monkeypatch.setattr(site_tag, "load_tracker_directory", lambda: {"tracker.example": "青蛙"})
    row = {"hash": "h1", "name": "Release-FROG", "tags": "辅种,⭐转种,⏩转种,🏅官种",
           "trackers": [{"tier": 0, "url": "https://tracker.example/announce"}]}
    removed = []

    def remove(ids, tag):
        removed.append(tag)
        row["tags"] = ",".join(t for t in row["tags"].split(",") if t != tag)
        return True

    dl = SimpleNamespace(get_torrents=lambda **kw: ([row], None), remove_torrents_tag=remove)
    plugin = _cleanup_plugin(SimpleNamespace(name="QB", type="qbittorrent", instance=dl))
    plugin._tag_official_enabled = True
    plugin._official_groups = {"青蛙": {"frog"}}
    result = site_tag.execute_tag_completion(plugin, [{
        "downloader": "QB", "kind": "official", "tag": "🏅官种", "hashes": ["h1"],
    }])
    assert result["code"] == 0
    assert removed == ["⏩转种"]
    assert "辅种" in row["tags"] and "⭐转种" in row["tags"]


def test_verified_torrent_title_wins_over_changed_display_name(monkeypatch):
    monkeypatch.setattr(site_tag, "load_tracker_directory", lambda: {"tracker.example": "青蛙"})
    monkeypatch.setattr(site_tag, "_saved_torrent_title", lambda *_: "Release-OTHER")
    plugin = _cleanup_plugin(None)
    plugin._tag_official_enabled = True
    plugin._official_groups = {"青蛙": {"frog"}}
    expected = site_tag._expected_completion_tags(
        plugin, "QB", {"hash": "h1", "name": "Release-FROG"}, "qbittorrent", source_service=None,
        site_cache={}, transfer_cache={}, iyuu_cache={}, data_snapshot={}, tracker_urls=["tracker.example"],
    )
    assert not expected["official"]


def test_qb_tracker_property_is_resolved_once():
    class Once(dict):
        reads = 0

        @property
        def trackers(self):
            self.reads += 1
            if self.reads > 1:
                raise RuntimeError("temporary failure")
            return [{"url": "https://tracker.example/announce", "tier": 0}]

    torrent = Once(hash="h1")
    assert site_tag._completion_trackers(torrent, "qbittorrent") == ["https://tracker.example/announce"]
    assert torrent.reads == 1
