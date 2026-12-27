"""真实监控扫描、宿主消息模型与无网络 Telegram 执行器的端到端回归。"""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import (
    notification_format,
    speed_actions,
    speed_monitor,
)
from app.schemas.message import Message, MessageResponse
from app.schemas.types import MessageType, NotificationChannel
from app.sdk.services import ServiceConfigHelper

KEY = "QB:abc:1"
SESSION = "QB:abc"
REF = {"source": "bot", "chat_id": 12, "message_id": 34}


@pytest.fixture(autouse=True)
def legacy_notifications(monkeypatch):
    """只在本模块固定旧版投递，不影响新版测试复用 rig。"""
    monkeypatch.setattr(notification_format, "supports_rich_plugin_notice", lambda: False)
    monkeypatch.setattr(speed_actions, "supports_rich_plugin_notice", lambda: False)


@pytest.fixture
def rig(monkeypatch):
    """用真实轮询和 JSON 往返存储，替换外部下载器与渠道调用。"""
    routes = [SimpleNamespace(name=name, enabled=True, type=kind, switchs=["插件"])
              for name, kind in (("bot", "telegram"), ("other", "wechat"))]
    monkeypatch.setattr(ServiceConfigHelper, "get_notification_configs", lambda: routes)
    stored = {}
    posts = []
    item = {"hash": "abc", "name": "片\n<&>", "state": "downloading", "total_size": 1000, "downloaded": 100, "dlspeed": 0}
    downloader = SimpleNamespace(get_torrents=lambda **kwargs: ([dict(item)], None))
    plugin = SimpleNamespace(_enabled=True, _speed_monitor_enabled=True, _speed_monitor_downloaders=["QB"],
                             _speed_monitor_mode="manual", _speed_monitor_manual_speed_bps={"QB": 100.0},
                             _speed_monitor_grace_minutes=0, _speed_monitor_consecutive_abnormal_samples=1,
                             _speed_monitor_telegram_userid="7", _speed_monitor_notify=True, chain=Mock(),
                             service_info=lambda _: SimpleNamespace(type="qbittorrent", instance=downloader),
                             get_data=lambda key: deepcopy(stored.get(key)),
                             save_data=lambda key, value: stored.update({key: json.loads(json.dumps(value))}),
                             post_message=lambda **message: posts.append(message))
    plugin.chain.send_direct_message.return_value = MessageResponse(**REF, success=True)
    plugin.chain.run_module.return_value = True
    plugin.chain.delete_message.return_value = True

    def scan(now, **changes):
        item.update(changes)
        return speed_monitor.scan_speed_monitor(plugin, now=now)

    scan(1)
    return SimpleNamespace(plugin=plugin, chain=plugin.chain, routes=routes, stored=stored, scan=scan, posts=posts,
                           alert=lambda: plugin._speed_monitor_runtime.alerts[KEY])


def test_direct_alert_edits_same_message_with_both_buttons_for_each_bot(rig):
    """直发不指望宿主转发按钮，编辑必须使用各自实例的真实回执。"""
    rig.routes.append(SimpleNamespace(name="bot2", type="telegram", enabled=True, switchs=["插件"]))
    rig.chain.send_direct_message.side_effect = lambda message: MessageResponse(source=message.source, chat_id=12, message_id=34, success=True)

    def edit_after_receipt(method, **payload):
        assert method == "edit_message" and {**REF, "source": payload["source"]} in rig.alert()["telegram_messages"]
        return True

    rig.chain.run_module.side_effect = edit_after_receipt
    rig.scan(21)
    assert rig.alert()["telegram_messages"] == [REF, {**REF, "source": "bot2"}]
    for direct, edit in zip(rig.chain.send_direct_message.call_args_list, rig.chain.run_module.call_args_list, strict=True):
        message, = direct.args
        assert isinstance(message, Message) and message.channel == NotificationChannel.Telegram
        assert message.mtype == MessageType.Plugin and not message.buttons and message.parse_mode == "HTML"
        assert message.private_delivery and message.userid == "7"
        assert message.targets == {"telegram_userid": "7"} and message.disable_web_page_preview
        assert edit.args == ("edit_message",) and edit.kwargs["source"] == message.source
        assert edit.kwargs["chat_id"] == 12 and edit.kwargs["message_id"] == 34
        assert edit.kwargs["text"] == message.text and edit.kwargs["parse_mode"] == "HTML"
        assert edit.kwargs["metadata"] == {"telegram_wait_for_edit_interval": True}
        assert [btn["text"] for btn in edit.kwargs["buttons"][0]] == ["关闭", "删除种子及全部数据"]
    assert len(rig.posts) == 2 and all(msg["parse_mode"] == "plain" and "buttons" not in msg for msg in rig.posts)
    assert rig.stored["speed_monitor_alerts"]["items"][KEY]["telegram_messages"] == rig.alert()["telegram_messages"]


@pytest.mark.parametrize("case", ["no-method", "no-receipt", "no-address", "edit-false", "edit-throws", "cannot-withdraw"])
def test_speed_alert_only_falls_back_before_any_direct_send(rig, case):
    """直发已尝试后禁止重复通知，无法撤回的原卡仍保留定位。"""
    if case == "no-method":
        rig.chain.send_direct_message = None
    elif case == "no-receipt":
        rig.chain.send_direct_message.return_value = None
    elif case == "no-address":
        rig.chain.send_direct_message.return_value = MessageResponse(source="bot", success=True)
    else:
        rig.chain.run_module.return_value = False
        if case == "edit-throws":
            rig.chain.run_module.side_effect = RuntimeError("too soon")
        rig.chain.delete_message.return_value = case != "cannot-withdraw"
    rig.scan(21)
    if case == "no-method":
        telegram, other, web = rig.posts
        assert telegram["source"] == "bot" and telegram["parse_mode"] == "HTML" and len(telegram["buttons"][0]) == 2
        assert telegram["channel"] == NotificationChannel.Telegram and telegram["userid"] == "7"
    else:
        other, web = rig.posts
        assert rig.chain.send_direct_message.call_count == 1
    assert other["parse_mode"] == web["parse_mode"] == "plain" and "buttons" not in web and "buttons" not in other
    assert all(not {"private_delivery", "userid", "targets"} & item.keys() for item in (other, web))
    assert rig.chain.delete_message.call_count == int(case in {"edit-false", "edit-throws", "cannot-withdraw"})
    assert rig.alert()["telegram_messages"] == ([REF] if case == "cannot-withdraw" else [])


def confirm_event(rig):
    """构造宿主已拆分且管理员身份有效的二次确认事件。"""
    return {"plugin_id": "SimpleNamespace", "channel": "telegram", "userid": "7", "source": "bot",
            "original_chat_id": "12", "original_message_id": "34", "text": f"dmsm:{rig.alert()['token']}:delete"}


@pytest.mark.parametrize("confirming", [False, True])
@pytest.mark.parametrize("terminal", ["recovered", "completed"])
@pytest.mark.parametrize("withdraw", [True, False, "expired"])
def test_terminal_cleanup_after_persist_and_outside_locks(rig, confirming, terminal, withdraw):
    """实际扫描/定向事件收束，原告警和确认卡去重；完成静默，恢复只发一次。"""
    rig.scan(21)
    if confirming:
        speed_actions.process_speed_message_action(rig.plugin, confirm_event(rig), now=22)
        assert rig.alert()["status"] == "confirming" and rig.alert()["confirmation_message"]["message_id"] == "34"
    rig.plugin._speed_monitor_runtime = None
    runtime = speed_monitor.ensure_speed_monitor_runtime(rig.plugin)
    rig.posts.clear()
    rig.chain.run_module.reset_mock()

    def claim_available(lock):
        assert lock.acquire(timeout=1), "TG 请求期间仍占用业务锁"
        lock.release()

    def check_io(**address):
        assert address == {**REF, "channel": NotificationChannel.Telegram}
        assert rig.stored["speed_monitor_alerts"]["items"][KEY]["status"] == terminal
        with ThreadPoolExecutor(max_workers=1) as executor:
            for lock in (runtime.session_lock(SESSION), runtime.downloader_lock("QB")):
                executor.submit(claim_available, lock).result(timeout=2)
        if withdraw == "expired":
            raise RuntimeError("48h expired")
        return withdraw

    rig.chain.delete_message.side_effect = check_io
    if terminal == "completed":
        rig.scan(200000, downloaded=1000, state="uploading")
    else:
        rig.plugin._speed_monitor_manual_speed_bps = {"QB": 10.0}
        rig.scan(31, dlspeed=15, downloaded=400)
    assert rig.alert()["status"] == terminal
    assert "terminal_delivery" not in rig.stored["speed_monitor_alerts"]["items"][KEY]
    assert rig.chain.delete_message.call_count == 1
    if withdraw is True:
        rig.chain.run_module.assert_not_called()
    else:
        call = rig.chain.run_module.call_args
        assert call.args == ("edit_message",) and call.kwargs["buttons"] is None
        assert call.kwargs["parse_mode"] == "HTML" and call.kwargs["chat_id"] == 12
        assert ("已恢复" if terminal == "recovered" else "已完成") in call.kwargs["title"]
    if terminal == "completed":
        assert rig.posts == []
    else:
        telegram, other, web = rig.posts
        assert telegram["title"] == "✅ 下载中心 · 下载速度已恢复" and "[QB] 片 &lt;&amp;&gt;" in telegram["text"]
        assert "当前速度：15.0 B/s" in other["text"] and "参考速度：10.0 B/s" in other["text"] and "40.0%" in other["text"]
        assert ("已撤回 1 条" if withdraw is True else "已标记恢复 1 条") in web["text"]
        assert "buttons" not in telegram and "buttons" not in other
    count = len(rig.posts)
    rig.scan(32)
    assert len(rig.posts) == count and rig.chain.delete_message.call_count == 1


@pytest.mark.parametrize("initial", ["pending", "closed", "deleted", "notify-disabled"])
def test_only_previous_live_notice_can_trigger_recovery(rig, initial):
    """关闭通知仍清理已发卡；从未发送、手动关闭和手动删除均静默。"""
    rig.plugin._speed_monitor_notify = initial != "pending"
    rig.scan(21)
    if initial in {"closed", "deleted"}:
        rig.alert()["status"] = initial
    rig.posts.clear()
    rig.plugin._speed_monitor_notify = initial != "notify-disabled"
    rig.plugin._speed_monitor_manual_speed_bps = {"QB": 10.0}
    rig.scan(31, dlspeed=15)
    assert rig.posts == []
    assert rig.chain.delete_message.call_count == int(initial == "notify-disabled")


def test_callback_recovers_original_address_after_no_direct_receipt(rig):
    """旧宿主普通投递没有编号；授权回调提供的原卡地址仍能用于完成撤回。"""
    rig.chain.send_direct_message.return_value = None
    rig.scan(21)
    assert not rig.alert()["telegram_messages"]
    speed_actions.process_speed_message_action(rig.plugin, confirm_event(rig), now=22)
    rig.scan(23, downloaded=1000, state="uploading")
    rig.chain.delete_message.assert_called_once_with(channel=NotificationChannel.Telegram, source="bot", chat_id="12", message_id="34")


def test_no_admin_still_tracks_direct_alert_without_editing_buttons(rig, monkeypatch):
    """没有交互用户时直发普通卡照样保留编号，不尝试挂危险按钮。"""
    from app.plugins.downloadmanagerlocal.service import speed_notification

    monkeypatch.setattr(speed_notification, "_resolve_telegram_userid", lambda _: "")
    rig.scan(21)
    assert rig.alert()["telegram_messages"] == [REF] and "token" not in rig.alert()
    message = rig.chain.send_direct_message.call_args.args[0]
    assert message.channel == NotificationChannel.Telegram and not message.private_delivery and not message.userid
    rig.chain.run_module.assert_not_called()


def test_recovery_delivery_retries_after_reload_without_retracting_twice(rig):
    """发送恢复通知失败可续办，已处理的消息不会再删一次。"""
    rig.scan(21)
    post = rig.plugin.post_message
    rig.plugin.post_message = Mock(side_effect=OSError("offline"))
    rig.plugin._speed_monitor_manual_speed_bps = {"QB": 10}
    rig.scan(31, dlspeed=15, downloaded=400)
    assert rig.stored["speed_monitor_alerts"]["items"][KEY]["terminal_delivery"]["retired"][0]["result"] == "已撤回"
    rig.plugin._speed_monitor_runtime = None
    rig.plugin.post_message = post
    rig.posts.clear()
    event = SimpleNamespace(event_data={"downloader": "QB", "hash": "abc"})
    assert speed_monitor.handle_download_added_event(rig.plugin, event, now=32)["handled"]
    assert rig.posts[-1]["title"] == "✅ 下载中心 · 下载速度已恢复"
    assert "terminal_delivery" not in rig.stored["speed_monitor_alerts"]["items"][KEY]
    rig.chain.delete_message.assert_called_once()


@pytest.mark.parametrize("stage", ["sending", "confirming"])
def test_inflight_button_edit_cannot_resurrect_completed_alert(rig, stage):
    """编辑阻塞时另一线程可完成持久化；回包不得复活异常或留下危险按钮。"""
    entered, release = Event(), Event()

    def blocked_edit(*args, **kwargs):
        entered.set()
        assert release.wait(3)
        return True

    if stage == "confirming":
        rig.scan(21)
    rig.chain.run_module.side_effect = blocked_edit
    with ThreadPoolExecutor(max_workers=2) as executor:
        if stage == "sending":
            first = executor.submit(rig.scan, 21)
        else:
            first = executor.submit(speed_actions.process_speed_message_action, rig.plugin, confirm_event(rig), now=22)
        try:
            assert entered.wait(2)
            executor.submit(rig.scan, 23, downloaded=1000, state="uploading").result(timeout=2)
            assert rig.stored["speed_monitor_alerts"]["items"][KEY]["status"] == "completed"
            rig.chain.delete_message.assert_not_called()
        finally:
            release.set()
        first.result(timeout=2)
    assert rig.alert()["status"] == "completed" and not rig.alert().get("terminal_delivery")
    assert not rig.plugin._speed_monitor_runtime.notification_io
    rig.chain.delete_message.assert_called_once()
