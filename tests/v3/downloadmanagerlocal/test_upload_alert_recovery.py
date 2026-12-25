"""限速告警真实宿主消息模型、跨轮状态与按实例撤回。"""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import notification_format
from app.plugins.downloadmanagerlocal.service import upload_limiter as limiter
from app.schemas.message import Message, MessageResponse
from app.schemas.types import MessageType, NotificationChannel
from app.sdk.services import ServiceConfigHelper


@pytest.fixture(autouse=True)
def legacy_notifications(monkeypatch):
    """本模块验证旧版直发回执、HTML 回退与按实例恢复。"""
    monkeypatch.setattr(notification_format, "supports_rich_plugin_notice", lambda: False)


def plugin_with_routes(monkeypatch, *sources):
    routes = [SimpleNamespace(enabled=True, name=name, type="telegram" if name != "wx" else "wechat",
                              switchs=["插件"]) for name in sources]
    monkeypatch.setattr(ServiceConfigHelper, "get_notification_configs", lambda: routes)
    plugin = SimpleNamespace(post_message=Mock(), chain=Mock(), save_data=Mock())
    plugin._upload_limit_state_error = ""
    return plugin


def fail_rounds(plugin, state, count):
    for offset in range(count):
        limiter._record_downloader_failure(plugin, state, "QB<&>", "错误\n<&>🔬" * 200, 100 + offset)


@pytest.mark.parametrize("rejection", [False, RuntimeError("48h expired")])
def test_recovery_retracts_or_edits_each_original_before_announcing(monkeypatch, rejection):
    plugin = plugin_with_routes(monkeypatch, "tg-A", "wx", "tg-B")
    threshold = limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD
    state = {}

    def send(message):
        assert isinstance(message, Message) and message.channel == NotificationChannel.Telegram
        assert message.mtype == MessageType.Plugin and message.parse_mode == "HTML"
        assert message.disable_web_page_preview and not message.save_history
        assert "<blockquote expandable>" in message.text and "&lt;&amp;&gt;" in message.text
        assert message.title == "🚨 下载中心 · 上传限速异常"
        return MessageResponse(source=message.source, chat_id=f"chat-{message.source}", message_id=101, success=True)

    plugin.chain.send_direct_message.side_effect = send
    fail_rounds(plugin, state, threshold + 1)
    assert plugin.chain.send_direct_message.call_count == 2
    item = state["failures"]["QB<&>"]
    assert item["first_failed_at"] == 100 and item["count"] == threshold + 1
    assert [ref["source"] for ref in item["tg_refs"]] == ["tg-A", "tg-B"]
    plain = [call.kwargs for call in plugin.post_message.call_args_list]
    assert [msg.get("source") for msg in plain] == ["wx", None]
    assert all(msg["parse_mode"] == "plain" and "buttons" not in msg for msg in plain)
    recovered_state = limiter.migrate_upload_limit_state(json.loads(json.dumps(state)))
    events = []

    def retract(**address):
        source = address["source"]
        assert address == {"source": source, "channel": NotificationChannel.Telegram,
                           "message_id": 101, "chat_id": f"chat-{source}"}
        events.append(("retract", source))
        if source == "tg-A":
            return True
        if isinstance(rejection, Exception):
            raise rejection
        return rejection

    def edit(method, **payload):
        assert method == "edit_message" and payload["source"] == "tg-B"
        assert payload["chat_id"] == "chat-tg-B" and payload["message_id"] == 101
        assert payload["title"] == "✅ 下载中心 · 上传限速异常已恢复" and payload["parse_mode"] == "HTML"
        assert "QB&lt;&amp;&gt;" in payload["text"]
        events.append(("edit", payload["source"]))
        return True

    plugin.chain.delete_message.side_effect = retract
    plugin.chain.run_module.side_effect = edit
    plugin.post_message.side_effect = lambda **msg: events.append(("new", msg))
    limiter._clear_downloader_failure(plugin, recovered_state, "QB<&>")
    limiter._clear_downloader_failure(plugin, recovered_state, "QB<&>")
    assert events[:3] == [("retract", "tg-A"), ("retract", "tg-B"), ("edit", "tg-B")]
    messages = [msg for action, msg in events if action == "new"]
    assert len(messages) == 4 and messages[-1]["channel"] == NotificationChannel.Web
    assert messages[-1]["title"] == "✅ 下载中心 · 上传限速已恢复"
    assert f"曾连续失败 {threshold + 1} 次" in messages[-1]["text"]
    assert "已撤回 1 条、已标记恢复 1 条" in messages[-1]["text"]
    assert not recovered_state["failures"]


@pytest.mark.parametrize("direct", [None, Mock(return_value=None)])
def test_missing_direct_receipt_never_resends_after_attempt(monkeypatch, direct):
    plugin = plugin_with_routes(monkeypatch, "bot")
    plugin.chain.send_direct_message = direct
    state = {}
    fail_rounds(plugin, state, limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD)
    expected = ["HTML", "plain"] if direct is None else ["plain"]
    assert [call.kwargs["parse_mode"] for call in plugin.post_message.call_args_list] == expected
    if direct is not None:
        assert direct.call_count == 1
        item = state["failures"]["QB<&>"]
        assert item["notification_uncertain"] is True
        assert item["notified"] is True
    else:
        item = state["failures"]["QB<&>"]
    assert item["tg_refs"] == []
    limiter._record_downloader_failure(plugin, state, "QB<&>", "仍然失败", 100 + limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD)
    assert [call.kwargs["parse_mode"] for call in plugin.post_message.call_args_list] == expected
    if direct is not None:
        assert direct.call_count == 1
    limiter._clear_downloader_failure(plugin, state, "QB<&>")
    plugin.chain.delete_message.assert_not_called()
    assert "无可撤回的消息引用" in plugin.post_message.call_args.kwargs["text"]


def test_transient_failure_is_silent_and_failed_edit_does_not_claim_withdrawal(monkeypatch):
    plugin = plugin_with_routes(monkeypatch, "bot")
    state = {}
    fail_rounds(plugin, state, limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD - 1)
    limiter._clear_downloader_failure(plugin, state, "QB<&>")
    plugin.post_message.assert_not_called()
    state["failures"]["QB<&>"] = {"count": 4, "notified": True, "tg_refs": [
        {"source": "bot", "chat_id": 2, "message_id": 3}]}
    plugin.chain.delete_message.return_value = False
    plugin.chain.run_module.return_value = False
    limiter._clear_downloader_failure(plugin, state, "QB<&>")
    assert "未能更新 1 条" in plugin.post_message.call_args.kwargs["text"]
