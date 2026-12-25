"""C3 速度监控和上传限速通知的回归测试。"""

import copy
import threading
from types import SimpleNamespace
from unittest.mock import Mock

from app.plugins.downloadmanagerlocal.model.speed_monitor import (
    SpeedMonitorSession,
)
from app.plugins.downloadmanagerlocal.model.state import (
    SPEED_MONITOR_HEALTH_SAMPLE_WINDOW,
)
from app.plugins.downloadmanagerlocal.service import (
    speed_actions,
    speed_monitor,
    speed_notification,
    upload_limiter,
)
from app.plugins.downloadmanagerlocal.utils.config import (
    normalize_speed_monitor_config,
)


def _speed_runtime(status="confirming", expires_at=200):
    """构造一条带二次确认状态的速度告警。"""
    session = SpeedMonitorSession(
        downloader_id="qb-main",
        downloader_type="qbittorrent",
        torrent_hash="abc123",
        name="Example",
        total_bytes=1000,
        start_downloaded_bytes=100,
        start_remaining_bytes=900,
        last_downloaded_bytes=200,
        first_observed_at=1,
        last_observed_at=10,
        last_effective_at=10,
        last_valid_sample_at=10,
        last_success_poll_at=10,
        effective_seconds=9,
        last_state="active",
        target_identity=[
            speed_monitor.binding_of(SimpleNamespace(type="qbittorrent")),
            12,
            "/downloads",
        ],
        anomaly_epoch=1,
        anomaly_active=True,
        had_anomaly=True,
    )
    alert = {
        "status": status,
        "downloader_id": "qb-main",
        "torrent_hash": "abc123",
        "anomaly_epoch": 1,
        "target_identity": list(session.target_identity),
        "token": "abc123",
        "telegram_userid": "10001",
        "expires_at": expires_at,
        "created_at": 10,
        "updated_at": 10,
        "decision": {"is_anomalous": True},
    }
    if status == "confirming":
        alert["confirmation_nonce"] = "fixture-nonce"
    return speed_monitor.SpeedMonitorRuntime(
        sessions={"qb-main:abc123": session},
        alerts={"qb-main:abc123:1": alert},
    )


def _speed_plugin(runtime):
    """构造只支持状态持久化的速度监控插件替身。"""
    stored = {}
    plugin = SimpleNamespace(
        _speed_monitor_runtime=runtime,
        _speed_monitor_notify=False,
        _transfer_stop_generation=0,
        get_data=lambda key: stored.get(key),
        save_data=lambda key, value: stored.__setitem__(key, value),
        post_message=Mock(),
    )
    plugin.saved_data = stored
    return plugin


def _confirm_event(plugin, nonce="fixture-nonce"):
    """构造当前告警的确认回调。"""
    return {
        "plugin_id": plugin.__class__.__name__,
        "channel": "telegram",
        "userid": "10001",
        "text": f"dmsm:abc123:confirm.{nonce}",
        "source": "telegram-bot",
        "original_message_id": 77,
        "original_chat_id": 88,
    }


def test_confirm_delete_persists_deleted_and_handled_at(monkeypatch):
    """确认删除成功后告警必须进入 deleted 并写入 handled_at。"""
    runtime = _speed_runtime()
    plugin = _speed_plugin(runtime)
    delete = Mock()
    monkeypatch.setattr(speed_actions, "_current_delete_target", lambda *_args: object())
    monkeypatch.setattr(speed_actions, "delete_torrent_with_files", delete)
    monkeypatch.setattr(speed_actions, "_post_action_card", lambda *_args, **_kwargs: None)

    assert speed_actions.process_speed_message_action(
        plugin, _confirm_event(plugin), now=100
    ) is True

    alert = runtime.alerts["qb-main:abc123:1"]
    assert alert["status"] == "deleted"
    assert alert["handled_at"] == 100
    assert alert["deletion_result"]["success"] is True
    assert runtime.sessions["qb-main:abc123"].status == "deleted"
    delete.assert_called_once()
    assert delete.call_args.args[1:] == ("abc123",)
    assert delete.call_args.kwargs == {"delete_file": True}


def test_expired_confirmation_persists_expired_and_handled_at(monkeypatch):
    """过期的确认回调必须作废告警并记录处理时间。"""
    runtime = _speed_runtime(expires_at=100)
    plugin = _speed_plugin(runtime)
    monkeypatch.setattr(speed_actions, "_post_action_card", lambda *_args, **_kwargs: None)

    assert speed_actions.process_speed_message_action(
        plugin, _confirm_event(plugin), now=101
    ) is True

    alert = runtime.alerts["qb-main:abc123:1"]
    assert alert["status"] == "expired"
    assert alert["handled_at"] == 101
    assert "confirmation_nonce" not in alert
    assert plugin.saved_data["speed_monitor_alerts"]["items"]["qb-main:abc123:1"]["status"] == "expired"


def test_speed_terminal_delivery_retries_when_telegram_delete_and_edit_both_fail():
    """Telegram 删除和编辑都失败时保留终态投递任务，等待下轮重试。"""
    runtime = speed_monitor.SpeedMonitorRuntime()
    alert = {
        "status": "recovered",
        "downloader_id": "QB",
        "torrent_hash": "abc123",
        "name": "Example",
        "telegram_messages": [{"source": "bot", "chat_id": 12, "message_id": 34}],
        "terminal_delivery": {"sent": True, "sample": {}, "retired": []},
    }
    runtime.alerts["QB:abc123:1"] = alert
    plugin = SimpleNamespace(
        _speed_monitor_runtime=runtime,
        _transfer_stop_generation=0,
        _speed_monitor_notify=False,
        chain=SimpleNamespace(
            delete_message=Mock(return_value=False),
            run_module=Mock(return_value=False),
        ),
    )

    speed_notification.settle_speed_alert(plugin, runtime, alert, 0)
    speed_notification.settle_speed_alert(plugin, runtime, alert, 0)

    assert alert["terminal_delivery"]["retired"] == []
    assert plugin.chain.delete_message.call_count == 2
    assert plugin.chain.run_module.call_count == 2


def test_upload_recovery_moves_failure_and_keeps_each_unretracted_reference(monkeypatch):
    """恢复后清掉故障记录，另存失败引用并在重载后只重试撤回。"""
    stored = {}
    state = {
        "failures": {
            "QB": {
                "count": 4,
                "notified": True,
                "tg_refs": [{"source": "bot", "chat_id": 12, "message_id": 34}],
                "notification_pending": "recovery",
            }
        }
    }
    plugin = SimpleNamespace(
        _upload_limit_downloader_limits_kib={},
        chain=SimpleNamespace(
            delete_message=Mock(return_value=False),
            run_module=Mock(return_value=False),
        ),
        post_message=Mock(),
        get_data=lambda key: copy.deepcopy(stored.get(key)),
        save_data=Mock(side_effect=lambda key, value: stored.__setitem__(key, copy.deepcopy(value))),
    )
    send_recovery = Mock()
    monkeypatch.setattr(upload_limiter, "send_card", send_recovery)

    upload_limiter._send_upload_recovery_notification(plugin, state, "QB")

    assert "QB" not in state["failures"]
    pending = state["pending_retractions"]["QB"]
    assert pending["refs"] == [{"source": "bot", "chat_id": 12, "message_id": 34}]
    assert pending["completed"] == []
    assert pending["notification_attempted"] is True
    assert plugin.chain.delete_message.call_count == 1
    assert plugin.chain.run_module.call_count == 1
    send_recovery.assert_called_once()
    recovery_card = send_recovery.call_args.args[1]
    assert "未能更新 1 条" in recovery_card.fields[-1][1]

    restored = upload_limiter.migrate_upload_limit_state(copy.deepcopy(state))
    assert restored["pending_retractions"]["QB"]["refs"] == pending["refs"]
    upload_limiter._retry_upload_retractions(
        plugin, restored, "QB", restored["pending_retractions"]["QB"],
    )
    send_recovery.assert_called_once()
    assert plugin.chain.delete_message.call_count == 2
    assert plugin.chain.run_module.call_count == 2
    assert "QB" in restored["pending_retractions"]


def test_upload_failure_notification_runs_outside_cycle_lock(monkeypatch):
    """上传限速异常通知等待渠道时，周期协调锁必须已释放。"""
    stored = {}
    plugin = SimpleNamespace(
        _enabled=True,
        _upload_limit_enabled=True,
        _upload_limit_downloaders=["QB"],
        _upload_limit_downloader_limits_kib={"QB": 32},
        _upload_limit_site_rules={},
        _upload_limit_grace_minutes=30,
        _upload_limit_state=None,
        _upload_limit_state_error="",
        get_data=lambda key: stored.get(key),
        save_data=lambda key, value: stored.__setitem__(key, value),
        service_info=lambda _name: None,
    )
    threshold = upload_limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD
    for timestamp in range(1, threshold):
        upload_limiter.run_upload_limit_cycle(plugin, now=timestamp)

    entered = threading.Event()
    acquired = threading.Event()

    def send_notification(*_args, **_kwargs):
        """在通知调用期间检查另一个线程能否取得周期锁。"""
        entered.set()
        lock = upload_limiter._cycle_lock(plugin)

        def acquire_from_other_thread():
            if lock.acquire(timeout=1):
                acquired.set()
                lock.release()

        worker = threading.Thread(target=acquire_from_other_thread)
        worker.start()
        assert acquired.wait(0.5)
        worker.join(2)
        return []

    monkeypatch.setattr(upload_limiter, "send_card", send_notification)
    upload_limiter.run_upload_limit_cycle(plugin, now=threshold)

    assert entered.is_set()
    assert acquired.is_set()


def test_upload_notification_after_stop_never_sends_or_persists(monkeypatch):
    """锁外通知必须沿用创建轮次的停止代次。"""
    stored = {}
    plugin = SimpleNamespace(
        _enabled=True,
        _upload_limit_enabled=True,
        _upload_limit_downloaders=["QB"],
        _upload_limit_downloader_limits_kib={"QB": 32},
        _upload_limit_site_rules={},
        _upload_limit_grace_minutes=30,
        _upload_limit_state=None,
        _upload_limit_state_error="",
        _transfer_stop_generation=0,
        get_data=lambda key: copy.deepcopy(stored.get(key)),
        save_data=Mock(side_effect=lambda key, value: stored.__setitem__(key, copy.deepcopy(value))),
        service_info=lambda _name: None,
    )
    threshold = upload_limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD
    for timestamp in range(1, threshold):
        upload_limiter.run_upload_limit_cycle(plugin, now=timestamp)
    saves_before_failed_cycle = plugin.save_data.call_count
    original_save = upload_limiter.save_upload_limit_state

    def stop_after_cycle_save(instance, state):
        """本轮落盘后、锁外投递前模拟重载。"""
        original_save(instance, state)
        instance._transfer_stop_generation += 1

    monkeypatch.setattr(upload_limiter, "save_upload_limit_state", stop_after_cycle_save)
    send = Mock(return_value=[])
    monkeypatch.setattr(upload_limiter, "send_card", send)
    upload_limiter.run_upload_limit_cycle(plugin, now=threshold)

    send.assert_not_called()
    assert plugin._transfer_stop_generation == 1
    assert plugin.save_data.call_count == saves_before_failed_cycle + 1

    monkeypatch.setattr(upload_limiter, "save_upload_limit_state", original_save)
    plugin._upload_limit_state = None
    upload_limiter.run_upload_limit_cycle(plugin, now=threshold + 1)

    assert send.call_count == 1
    resumed = stored[upload_limiter.UPLOAD_LIMIT_STATE_KEY]["failures"]["QB"]
    assert resumed["notified"] is True
    assert "notification_pending" not in resumed


def test_speed_monitor_min_samples_is_bounded_by_retained_state_window():
    """速度监控最小样本数不能超过状态层保留的 20 条窗口。"""
    assert SPEED_MONITOR_HEALTH_SAMPLE_WINDOW == 20
    assert normalize_speed_monitor_config({"speed_monitor_min_samples": 100})["speed_monitor_min_samples"] == SPEED_MONITOR_HEALTH_SAMPLE_WINDOW
    assert normalize_speed_monitor_config({"speed_monitor_min_samples": SPEED_MONITOR_HEALTH_SAMPLE_WINDOW})["speed_monitor_min_samples"] == SPEED_MONITOR_HEALTH_SAMPLE_WINDOW
    assert normalize_speed_monitor_config({"speed_monitor_min_samples": 0})["speed_monitor_min_samples"] == 1
