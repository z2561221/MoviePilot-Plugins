"""IYUU 续办旧代次与同目标新意图隔离回归。"""

import threading
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture
from app.plugins.downloadmanagerlocal.model.state import IYUU_PENDING_KEY
from app.plugins.downloadmanagerlocal.service import iyuu


def test_old_resume_cannot_remove_replacement_pending_after_generation_changes(monkeypatch):
    """旧回查确认目标缺失后不得删除同 key 的新代次续办意图。"""
    pending_key = "QB::target-hash"
    old_item = {
        "downloader": "QB",
        "expected_hash": "target-hash",
        "reseed_task_id": "old-round",
    }
    replacement = {
        "downloader": "QB",
        "expected_hash": "target-hash",
        "reseed_task_id": "new-round",
    }
    data = {IYUU_PENDING_KEY: {pending_key: old_item}}
    plugin = SimpleNamespace(_event=threading.Event(), _transfer_stop_generation=0)
    plugin.get_data = lambda key=None: deepcopy(data.get(key))
    plugin.save_data = lambda key, value: data.__setitem__(key, deepcopy(value))

    def target_disappears(ids=None):
        """模拟旧 RPC 在途期间新代次已接管同一目标的续办意图。"""
        plugin._transfer_stop_generation = 1
        data[IYUU_PENDING_KEY] = {pending_key: deepcopy(replacement)}
        return [], None

    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=target_disappears),
    )
    plugin.service_info = lambda name: service if name == "QB" else None
    receipts = []
    monkeypatch.setattr(iyuu, "record_receipt", lambda *args: receipts.append(args))

    iyuu._resume_iyuu_postprocess(plugin, 0)

    assert data[IYUU_PENDING_KEY] == {pending_key: replacement}
    assert receipts == []


def test_postprocess_receipt_failure_keeps_pending_for_durable_retry(monkeypatch):
    """已完成后处理但归档回执写失败时保留续办，成功重试后只结算一次。"""
    pending_key = "QB::target-hash"
    item = {
        "downloader": "QB",
        "expected_hash": "target-hash",
        "download_id": "target-hash",
        "reseed_task_id": "round-one",
    }
    data = {IYUU_PENDING_KEY: {pending_key: item}}
    plugin = SimpleNamespace(
        _event=threading.Event(),
        _transfer_stop_generation=0,
        _iyuu_success_caches=[],
        _iyuu_success=0,
        _iyuu_fail=0,
        get_data=lambda key=None: deepcopy(data.get(key)),
        save_data=lambda key, value: data.__setitem__(key, deepcopy(value)),
    )
    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=lambda ids=None: ([{"hash": "target-hash"}], None)),
    )
    receipts = iter((False, True))
    record = Mock(side_effect=lambda *args: next(receipts))
    monkeypatch.setattr(iyuu, "task_blocked", lambda *_args: False)
    monkeypatch.setattr(iyuu, "target_retired", lambda *_args: False)
    monkeypatch.setattr(iyuu, "_postprocess_iyuu_target", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(iyuu, "record_receipt", record)

    assert iyuu._finish_iyuu_pending(plugin, pending_key, item, service, 0) is False
    assert data[IYUU_PENDING_KEY] == {pending_key: item}
    assert plugin._iyuu_success == 0

    assert iyuu._finish_iyuu_pending(plugin, pending_key, item, service, 0) is True
    assert data[IYUU_PENDING_KEY] == {}
    assert plugin._iyuu_success == 1
    assert record.call_count == 2


@pytest.mark.parametrize(("stopped", "reason"), [(False, "site_wait"), (True, "stopped")])
def test_hddolby_wait_ends_with_a_structured_skip(monkeypatch, stopped, reason):
    """杜比预请求预算结束时明确记录 site_wait 或 stopped，不落普通失败缓存。"""
    plugin = SimpleNamespace(
        _event=threading.Event(),
        _transfer_stop_generation=0,
        _iyuu_total=0,
        _iyuu_realtotal=0,
        _iyuu_fail=0,
        _iyuu_cached=0,
        _iyuu_exist=0,
        _iyuu_success=0,
        _iyuu_success_caches=[],
        _iyuu_error_caches=[],
        _iyuu_permanent_error_caches=[],
        _iyuu_sites=[],
        _iyuu_labelsafterseed="",
        _iyuu_addhosttotag=False,
        iyuu_helper=SimpleNamespace(get_torrent_url=lambda _sid: ("https://uhddolby.com/", None)),
        _reseed_execution=SimpleNamespace(stopped=lambda: stopped),
    )
    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=lambda ids=None: ([], None)),
    )
    site = {"id": 1, "url": "https://uhddolby.com/", "apikey": "fixture"}
    monkeypatch.setattr(iyuu, "get_url_domain", lambda _url: "uhddolby.com")
    monkeypatch.setattr(iyuu, "check_site", lambda _domain: (False, ""))
    monkeypatch.setattr(
        "app.plugins.downloadmanagerlocal.adapter.hddolby.TorrentsChain",
        lambda: pytest.fail("budget rejection must happen before browsing"),
    )

    with capture() as outcome:
        result = iyuu.iyuu_download_torrent(
            plugin, {"sid": 1, "torrent_id": 2, "info_hash": "a" * 40},
            service, "/seed", "", site_info=site, wait_for_hddolby=lambda: False,
        )

    assert result is False
    assert outcome["state"] == "skipped"
    assert outcome["reason_code"] == reason
    assert plugin._iyuu_fail == 0 and plugin._iyuu_cached == 0
