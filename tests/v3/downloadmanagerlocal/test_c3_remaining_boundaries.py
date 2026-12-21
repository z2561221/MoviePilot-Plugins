"""C3 的全局约束、失败额度与通知恢复边界。"""

import copy
import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import speed_actions, speed_monitor
from app.plugins.downloadmanagerlocal.service import upload_limiter as limiter
from app.plugins.downloadmanagerlocal.utils.config import normalize_upload_limit_config

_UPLOAD = runpy.run_path(str(Path(__file__).with_name("test_upload_limiter_service.py")))
_SPEED = runpy.run_path(str(Path(__file__).with_name("test_c3_speed_hardening.py")))


def _tr_plugin(*, rules=None, limit=100):
    """构造真正更新 RPC 字段的 TR 替身。"""
    torrent = _UPLOAD["tr_torrent"]("a", "A")
    torrent.honorsSessionLimits = False
    instance = _UPLOAD["FakeTransmissionInstance"]([torrent])
    change = instance.trc.change_torrent

    def apply(**kwargs):
        change(**kwargs)
        torrent.honorsSessionLimits = kwargs.get(
            "honorsSessionLimits", torrent.honorsSessionLimits,
        )

    instance.trc.change_torrent = apply
    service = SimpleNamespace(type="transmission", instance=instance)
    plugin = _UPLOAD["FakePlugin"]({"TR": service}, ["TR"], {"TR": limit}, rules)
    return plugin, instance, torrent


@pytest.mark.parametrize("category", ["unmatched", "incomplete", "grace", "no_policy"])
@pytest.mark.parametrize("original_limit", [0, 7, 42])
def test_tr_all_tasks_honor_global_cap_without_raising_lower_manual_limit(category, original_limit):
    """站点策略不能给未命中、未完成或宽限任务留下全局上限旁路。"""
    rules = {} if category == "no_policy" else {"A": {"limit_kib": 90}}
    plugin, instance, torrent = _tr_plugin(rules=rules)
    if category == "grace":
        instance.trc.torrents.clear()
        limiter.run_upload_limit_cycle(plugin, now=100)
        instance.trc.torrents.append(torrent)
        torrent.addedDate = torrent.doneDate = 101
    elif category == "unmatched":
        torrent.labels = ["unrelated"]
    elif category == "incomplete":
        torrent.status = "downloading"
        torrent.percentDone = 0.5
        torrent.leftUntilDone = 512
    torrent.uploadLimit = original_limit
    torrent.uploadLimited = original_limit > 0

    first_result = limiter.run_upload_limit_cycle(plugin, now=102)
    first_record = plugin._upload_limit_state["torrents"].get("TR:a")
    assert first_record is not None, first_result
    assert first_record.get("last_written_settings"), (first_record, first_result)
    limiter.run_upload_limit_cycle(plugin, now=103)

    assert torrent.honorsSessionLimits is True
    assert torrent.uploadLimited is True
    assert torrent.uploadLimit == (original_limit or 102)
    if category == "grace":
        assert plugin._upload_limit_state["torrents"]["TR:a"]["grace_until"] > 103
    snapshots, error = limiter.list_upload_torrents(instance, "TR", "transmission")
    assert not error
    record = plugin._upload_limit_state["torrents"]["TR:a"]
    assert limiter.matches_managed_settings(record, snapshots[0].upload_settings), (
        record.get("original_settings"), record.get("last_written_settings"),
        record.get("pending_write_settings"), snapshots[0].upload_settings,
    )
    restored = limiter.restore_upload_limits(plugin)
    assert restored["code"] == 0, (restored, plugin._upload_limit_state.get("torrents"))
    assert torrent.honorsSessionLimits is False, (restored, plugin._upload_limit_state)
    assert torrent.uploadLimit == original_limit
    assert torrent.uploadLimited is (original_limit > 0)


def test_pending_tr_reservation_uses_physical_bps_and_conservative_legacy_value():
    """预留统一换算为 KiB，未标记旧数据按原数值保守预留。"""
    records = {
        "TR:a": {"downloader_id": "TR", "downloader_type": "transmission",
                 "site_key": "A", "pending_write_settings": {"limit_bps": 102000, "bytes_per_unit": 1000}},
        "TR:b": {"downloader_id": "TR", "downloader_type": "transmission",
                 "site_key": "A", "pending_write_settings": {"limit_bps": 102 * 1024}},
    }
    by_site, _ = limiter._failed_allocation_reservations(records, {"TR"}, {"A": {"limit_kib": 500}})
    assert by_site == {"A": 202}


@pytest.mark.parametrize("failed_operation", ["scan", "write"])
def test_two_downloaders_keep_failed_instance_budget_in_end_to_end_cycle(failed_operation):
    """扫描或写入失败时，在线实例只能使用扣除旧/未知额度后的余额。"""
    torrents = [_UPLOAD["qb_torrent"](key, "A", rate=100 * 1024) for key in ("a", "b")]
    instances = [_UPLOAD["FakeQbInstance"]([torrent]) for torrent in torrents]
    services = {key: SimpleNamespace(type="qbittorrent", instance=instance)
                for key, instance in zip(("D1", "D2"), instances, strict=True)}
    plugin = _UPLOAD["FakePlugin"](services, ["D1", "D2"], {"D1": 200, "D2": 200},
                                   {"A": {"limit_kib": 100}})
    limiter.run_upload_limit_cycle(plugin, now=1000)
    assert sum(torrent["up_limit"] for torrent in torrents) <= 100 * 1024
    plugin._upload_limit_site_rules["A"]["limit_kib"] = 80
    if failed_operation == "scan":
        instances[0].get_torrents = Mock(return_value=(None, "offline fixture"))
    else:
        instances[0].qbc.torrents_set_upload_limit = Mock(side_effect=RuntimeError("RPC fixture"))

    summary = limiter.run_upload_limit_cycle(plugin, now=1030)

    assert summary["service_status"] == "degraded"
    assert sum(torrent["up_limit"] for torrent in torrents) <= 80 * 1024
    assert torrents[1]["up_limit"] <= 30 * 1024
    assert plugin._upload_limit_state["failures"]["D1"]["count"] == 1


def test_failed_reduction_never_temporarily_increases_other_downloader():
    """旧额度未确认降低之前，不得先把这份额度加给另一台下载器。"""
    torrents = [_UPLOAD["qb_torrent"](key, "A", rate=100 * 1024) for key in ("a", "b")]
    instances = [_UPLOAD["FakeQbInstance"]([torrent]) for torrent in torrents]
    services = {key: SimpleNamespace(type="qbittorrent", instance=instance)
                for key, instance in zip(("D1", "D2"), instances, strict=True)}
    plugin = _UPLOAD["FakePlugin"](services, ["D1", "D2"], {"D1": 100, "D2": 100},
                                   {"A": {"limit_kib": 100}})
    limiter.run_upload_limit_cycle(plugin, now=1000)
    torrents[0]["upspeed"] = 1024
    instances[0].qbc.torrents_set_upload_limit = Mock(side_effect=RuntimeError("write fixture"))
    original = instances[1].qbc.torrents_set_upload_limit
    totals = []

    def write(**kwargs):
        original(**kwargs)
        totals.append(sum(item["up_limit"] for item in torrents))

    instances[1].qbc.torrents_set_upload_limit = write
    result = limiter.run_upload_limit_cycle(plugin, now=1030)
    assert result["service_status"] == "degraded"
    assert all(total <= 100 * 1024 for total in totals), totals
    assert sum(item["up_limit"] for item in torrents) <= 100 * 1024


@pytest.mark.parametrize("value", [
    pytest.param(10**1000, id="integer-overflow"),
    pytest.param("1e9999", id="decimal-overflow"),
    pytest.param(float("inf"), id="infinity"),
    pytest.param("9" * 10000, id="long-integer-string"),
])
def test_huge_config_budget_is_bounded_and_never_becomes_unlimited(value):
    """溢出输入仍保留有限正上限，不丢弃总上限或变成站点不限速。"""
    config = normalize_upload_limit_config({
        "upload_limit_downloader_limits_kib": {"TR": value},
        "upload_limit_site_rules": {"A": {"limit_kib": value}},
    })
    maximum = (2**31 - 1) // 1024
    assert 0 < config["upload_limit_downloader_limits_kib"]["TR"] <= maximum
    assert 0 < config["upload_limit_site_rules"]["A"]["limit_kib"] <= maximum


def test_scan_expires_confirmation_without_any_callback():
    """即便下载器离线且没有点击，定时扫描也必须作废过期确认。"""
    runtime = _SPEED["_speed_runtime"](expires_at=100)
    plugin = _SPEED["_speed_plugin"](runtime)
    plugin._enabled = plugin._speed_monitor_enabled = True
    plugin._speed_monitor_downloaders = ["qb-main"]
    plugin.service_info = lambda _key: None
    speed_monitor.scan_speed_monitor(plugin, now=101)
    alert = runtime.alerts["qb-main:abc123:1"]
    assert alert["status"] == "expired"
    assert alert["handled_at"] == 101
    assert "confirmation_nonce" not in alert
    assert plugin.saved_data["speed_monitor_alerts"]["items"]["qb-main:abc123:1"]["status"] == "expired"


def test_confirmation_expiring_during_last_lookup_does_not_delete(monkeypatch):
    """下载器复核阻塞期间到期时不能继续使用已经过期的按钮。"""
    runtime = _SPEED["_speed_runtime"](expires_at=101)
    plugin = _SPEED["_speed_plugin"](runtime)
    alert = runtime.alerts["qb-main:abc123:1"]

    def lookup(*_args):
        alert.update(status="expired", handled_at=101)
        return object()

    monkeypatch.setattr(speed_actions, "_current_delete_target", lookup)
    monkeypatch.setattr(speed_actions, "_post_action_card", lambda *_a, **_k: None)
    delete = Mock()
    monkeypatch.setattr(speed_actions, "delete_torrent_with_files", delete)
    speed_actions.process_speed_message_action(plugin, _SPEED["_confirm_event"](plugin), now=100)
    delete.assert_not_called()
    assert alert["status"] == "expired"


def test_delete_rechecks_target_after_protection_lookup(monkeypatch):
    """保护查询期间任务已完成时，最后一次读取应挡住删除。"""
    runtime = _SPEED["_speed_runtime"]()
    plugin = _SPEED["_speed_plugin"](runtime)
    raw = {"hash": "abc123", "state": "downloading", "added_on": 12,
           "save_path": "/downloads", "total_size": 1000, "downloaded": 100}
    instance = SimpleNamespace(get_torrents=Mock(side_effect=lambda **_kw: ([dict(raw)], None)))
    plugin.service_info = lambda _key: SimpleNamespace(type="qbittorrent", instance=instance)

    def protection(*_args):
        raw["state"] = "uploading"
        return False

    monkeypatch.setattr(speed_actions, "task_blocked", protection)
    monkeypatch.setattr(speed_actions, "_post_action_card", lambda *_a, **_k: None)
    delete = Mock()
    monkeypatch.setattr(speed_actions, "delete_torrent_with_files", delete)
    speed_actions.process_speed_message_action(plugin, _SPEED["_confirm_event"](plugin), now=100)
    delete.assert_not_called()
    assert runtime.alerts["qb-main:abc123:1"]["status"] == "expired"


def test_upload_recovery_retries_exact_failed_refs_after_reload_without_resending(monkeypatch):
    """恢复移出 failures，独立保存未撤回项，重载后仅重试失败的第一项。"""
    refs = [{"source": "fixture", "chat_id": 10, "message_id": item} for item in (1, 2)]
    state = {"failures": {"D": {"count": 3, "notified": True, "tg_refs": refs,
                                  "notification_pending": "recovery"}}}
    attempts = []

    def retire(_plugin, ref, _card, *_args):
        attempts.append(ref["message_id"])
        return "未能更新" if attempts == [1] else "已撤回"

    monkeypatch.setattr(limiter, "retire_telegram", retire)
    send = Mock()
    monkeypatch.setattr(limiter, "send_card", send)
    plugin = SimpleNamespace(
        _upload_limit_state=None,
        _upload_limit_state_error="",
        save_data=lambda _key, _value: None,
    )
    limiter._send_upload_recovery_notification(plugin, state, "D")
    assert "D" not in state["failures"]
    assert state["pending_retractions"]
    restored = limiter.migrate_upload_limit_state(copy.deepcopy(state))
    work = restored["pending_retractions"]["D"]
    limiter._retry_upload_retractions(plugin, restored, "D", work)
    limiter._retry_upload_retractions(plugin, restored, "D", work)
    assert attempts == [1, 2, 1]
    assert not restored["pending_retractions"]
    send.assert_called_once()


def test_separate_failure_incidents_keep_all_unretracted_refs_and_both_recoveries(monkeypatch):
    """旧告警无法撤回时，新一轮恢复不能被旧引用的处理标记吞掉。"""
    state = {"failures": {}}
    plugin = SimpleNamespace(save_data=Mock(), _upload_limit_state_error="")
    monkeypatch.setattr(limiter, "retire_telegram", lambda *_args: "未能更新")
    send = Mock()
    monkeypatch.setattr(limiter, "send_card", send)
    for message_id in (11, 22):
        state["failures"]["D"] = {
            "count": 3, "notified": True,
            "tg_refs": [{"source": "fixture", "chat_id": 10, "message_id": message_id}],
            "notification_pending": "recovery",
        }
        limiter._send_upload_recovery_notification(plugin, state, "D")
    assert not state["failures"]
    refs = [ref["message_id"] for item in state["pending_retractions"].values()
            for ref in item["refs"]]
    assert sorted(refs) == [11, 22]
    assert send.call_count == 2


def test_scheduled_cycle_retries_persisted_retractions_outside_lock_without_resending(monkeypatch):
    """完整周期从持久层恢复旧引用，锁外撤回且不再投递恢复卡片。"""
    instance = _UPLOAD["FakeQbInstance"]([])
    plugin = _UPLOAD["FakePlugin"](
        {"D": SimpleNamespace(type="qbittorrent", instance=instance)},
        ["D"], {"D": 100}, {},
    )
    plugin.data[limiter.UPLOAD_LIMIT_STATE_KEY] = limiter.migrate_upload_limit_state({
        "pending_retractions": {"old-incident": {
            "downloader_id": "D", "refs": [
                {"source": "fixture", "chat_id": 1, "message_id": 2},
            ], "completed": [], "notification_attempted": True,
        }},
    })
    retire = Mock(return_value="已撤回")
    send = Mock()
    monkeypatch.setattr(limiter, "retire_telegram", retire)
    monkeypatch.setattr(limiter, "send_card", send)
    limiter.run_upload_limit_cycle(plugin, now=1000)
    plugin._upload_limit_state = None
    limiter.run_upload_limit_cycle(plugin, now=1030)
    assert not plugin.data[limiter.UPLOAD_LIMIT_STATE_KEY]["pending_retractions"]
    retire.assert_called_once()
    send.assert_not_called()
