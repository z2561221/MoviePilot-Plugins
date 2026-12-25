"""观察通知与按钮的无外部副作用回归。"""

import copy
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from types import SimpleNamespace

import pytest
from app.plugins.doubancenter.adapter import notification as adapter
from app.plugins.doubancenter.model import notification as fmt
from app.plugins.doubancenter.model.config import default_config
from app.plugins.doubancenter.service import (
    dashboard,
    lifecycle,
    observation,
    rank_candidates,
    rank_pipeline,
)
from app.plugins.doubancenter.service import observation_actions as actions
from app.plugins.doubancenter.service import rank_notifications as notices
from app.plugins.doubancenter.storage import records as storage
from app.schemas.types import MediaSource, MediaType, MessageType, NotificationChannel

RANK = {"key": "coming", "name": "即将上映", "coming": True}
ROUTE = {"id": "route-1", "name": "telegram-main", "type": "telegram"}


class NoticePlugin:
    def __init__(self):
        """初始化可记录通知、编辑与撤回副作用的内存插件替身。"""
        self._enabled = self._notify = True
        self._notification_type = "Plugin"
        self._observe_days = 3
        self._observe_rank_keys = ["coming", "tv_global"]
        self._custom_ranks = []
        self._rank_lock = threading.RLock()
        self.data, self.messages, self.edits, self.deletes, self.writes = {}, [], [], [], []
        self.chain = SimpleNamespace(run_module=self.run_module)
        lifecycle.start(self)

    def get_data(self, key, **_kwargs):
        return copy.deepcopy(self.data.get(key))

    def save_data(self, key, value):
        self.writes.append(key)
        self.data[key] = copy.deepcopy(value)

    def post_message(self, **message):
        self.messages.append(message)

    def run_module(self, name, **message):
        """按宿主方法名分派到撤回或编辑替身。"""
        if name == "delete_message":
            return self.delete_message(**message)
        return self.edit_message(name, **message)

    def delete_message(self, **message):
        """记录 Telegram 撤回调用并默认返回成功。"""
        self.deletes.append(message)
        return True

    def edit_message(self, name, **message):
        """记录 Telegram 编辑调用并默认返回成功。"""
        assert name == "edit_message"
        self.edits.append(message)
        return True


@pytest.fixture
def plugin(monkeypatch):
    instance = NoticePlugin()
    monkeypatch.setattr(adapter, "destinations", lambda _mtype: [dict(ROUTE)])
    monkeypatch.setattr(adapter, "telegram_userid", lambda: "123456")
    monkeypatch.setattr(adapter, "detail_link", lambda _plugin: "https://mp.test/#/plugins?id=NoticePlugin")
    return instance


def create_observation(plugin, *, season=2, unique="dc2_coming:https://example.test/42", rank=RANK):
    history = storage.read_rank_history(plugin, rank["key"])
    assert observation.check_observe(plugin, unique, history, title="同名剧集", rank_key=rank["key"])
    item = next(item for item in history if item["unique"] == unique)
    item.update(media_source=MediaSource.TMDB.value, media_id="42", media_type="tv", year="2026",
                season=season, rank_name=rank["name"], link="https://example.test/42")
    storage.save_rank_history(plugin, rank["key"], history)
    return item


def send_notice(plugin, **kwargs):
    item = create_observation(plugin, **kwargs)
    notices.send_pending(plugin, kwargs.get("rank", RANK))
    return item


def callback(plugin, action="s", **changes):
    button = next(message["buttons"][0][0] for message in reversed(plugin.messages) if message.get("buttons"))
    text = button["callback_data"].split("|", 1)[1][:-1] + action
    data = {"plugin_id": plugin.__class__.__name__, "channel": NotificationChannel.Telegram,
            "source": ROUTE["name"], "userid": "123456", "text": text,
            "original_message_id": 99, "original_chat_id": "-1005678"}
    data.update(changes)
    return SimpleNamespace(event_data=data)


def session_for(plugin, event):
    token = event.event_data["text"].split(":")[1]
    return plugin.data[actions.SESSIONS_KEY][token]


def assert_retract_payload(plugin):
    """核对撤回调用固定走 Telegram 原消息身份并转换为整数。"""
    assert len(plugin.deletes) == 1
    payload = plugin.deletes[0]
    assert payload["channel"] is NotificationChannel.Telegram
    assert payload["source"] == ROUTE["name"]
    assert type(payload["message_id"]) is int and payload["message_id"] == 99
    assert type(payload["chat_id"]) is int and payload["chat_id"] == -1005678


def assert_terminal_edit(plugin, status):
    """核对原地编辑移除按钮并呈现指定终态。"""
    assert len(plugin.edits) == 1
    edit = plugin.edits[0]
    assert edit["buttons"] is None
    assert str(edit["message_id"]) == "99" and str(edit["chat_id"]) == "-1005678"
    assert edit["title"] == "豆瓣中心·待定回执"
    assert f"状态：{status}" in edit["text"]
    if fmt.supports_rich_plugin_notice():
        assert edit["metadata"]["telegram_wait_for_edit_interval"] is True
        assert status in edit["metadata"]["telegram_rich_message"]
    else:
        assert "metadata" not in edit


def test_notification_defaults_and_dynamic_host_types():
    assert default_config()["notify"] is False
    assert default_config()["notification_type"] == "Plugin"
    assert notices.normalize_notification_type("invalid") == "Plugin"
    assert notices.normalize_notification_type("Subscribe") == "Subscribe"
    assert notices.notification_type_options() == [{"title": item.value, "value": item.name} for item in MessageType]


def test_first_entry_sends_once_after_storage_and_reentry_has_new_cycle(plugin):
    item = create_observation(plugin)
    assert plugin.messages == []
    notices.send_pending(plugin, RANK)
    first_cycle = item["observation_notice"]["cycle"]
    assert len(plugin.messages) == 1
    message = plugin.messages[0]
    assert message["mtype"] is MessageType.Plugin
    if fmt.supports_rich_plugin_notice():
        assert message["notice_type"] == "observation_entry"
        assert message["rich_content"] is not None
        assert "parse_mode" not in message
    else:
        assert message["parse_mode"] == "plain"
    assert message["title"] == "⏳ 同名剧集 (2026) S02｜豆瓣中心·订阅待定"
    assert all(text in message["text"] for text in ("类型：剧集", "季号：S02", "榜单：即将上映", "待定期：3 天", "到期：", "TMDB:42"))
    assert "结果说明" not in message["text"]
    assert message["userid"] == "123456" and message["source"] == ROUTE["name"]
    assert all(len(button["callback_data"].encode()) <= 64 for button in message["buttons"][0])
    create_observation(plugin)
    notices.send_pending(plugin, RANK)
    assert len(plugin.messages) == 1
    history = storage.read_rank_history(plugin, RANK["key"])
    history[0].update(observing=False, observe_dropped_at="2026-01-01 00:00:00")
    storage.save_rank_history(plugin, RANK["key"], history)
    next_item = create_observation(plugin)
    notices.send_pending(plugin, RANK)
    assert len(plugin.messages) == 2
    assert next_item["observation_notice"]["cycle"] != first_cycle


@pytest.mark.parametrize("legacy", [False, True])
def test_disabled_or_legacy_observation_never_backfills(plugin, legacy):
    plugin._notify = False
    create_observation(plugin)
    if legacy:
        plugin.data["coming_history"][0].pop("observation_notice", None)
    plugin._notify = True
    create_observation(plugin)
    notices.send_pending(plugin, RANK)
    assert plugin.messages == []


def test_snapshot_existing_row_first_observation_still_notifies(plugin):
    plugin.data["coming_history"] = [{"unique": "dc2_coming:https://example.test/42", "title": "同名剧集",
                                      "time": "2099-01-01 00:00:00", "rank_key": "coming"}]
    send_notice(plugin)
    assert len(plugin.messages) == 1


def test_channels_are_split_without_duplicate_telegram_and_respect_type(plugin, monkeypatch):
    plugin._notification_type = "Subscribe"
    calls = []
    def destinations(mtype):
        calls.append(mtype)
        return [ROUTE, {"id": "web-1", "name": "web", "type": "webpush"}]
    monkeypatch.setattr(adapter, "destinations", destinations)
    send_notice(plugin)
    assert calls == [MessageType.Subscribe]
    assert len(plugin.messages) == 2
    web = plugin.messages[1]
    assert web["source"] == "web" and "userid" not in web and "buttons" not in web
    assert "token=" not in web["link"] and "apikey" not in web["link"]


@pytest.mark.parametrize("mode", ["unbound", "long_instance", "no_identity", "no_source_id"])
def test_unavailable_interaction_falls_back_to_plain_notice(plugin, monkeypatch, mode):
    if mode == "unbound":
        monkeypatch.setattr(adapter, "telegram_userid", lambda: "")
    if mode == "long_instance":
        plugin.__class__ = type("NoticePlugin" + "X" * 70, (NoticePlugin,), {})
    if mode == "no_source_id":
        monkeypatch.setattr(adapter, "destinations", lambda _mtype: [{**ROUTE, "id": ""}])
    create_observation(plugin)
    if mode == "no_identity":
        plugin.data["coming_history"][0]["media_id"] = ""
        plugin.data["coming_history"][0].pop("tmdbid", None)
    notices.send_pending(plugin, RANK)
    assert len(plugin.messages) == 1
    assert "buttons" not in plugin.messages[0] and "userid" not in plugin.messages[0]


def test_notification_failure_is_claimed_once_and_does_not_stop_rank(plugin, monkeypatch):
    calls = []
    def fail(**message):
        calls.append(message)
        raise RuntimeError("transport failed")
    monkeypatch.setattr(plugin, "post_message", fail)
    create_observation(plugin)
    notices.send_pending(plugin, RANK)
    notices.send_pending(plugin, RANK)
    assert len(calls) == 1
    assert plugin.data["coming_history"][0]["observation_notice"]["state"] == "failed"


@pytest.mark.parametrize("field,value", [
    ("plugin_id", "OtherClone"), ("channel", "微信"), ("userid", "777"), ("source", "other-source"),
    ("text", "dco:bad:s"), ("text", "dco:abcdefghijklmnop:x"), ("original_message_id", ""),
    ("original_chat_id", ""),
])
def test_invalid_or_foreign_callback_never_writes_or_replies(plugin, monkeypatch, field, value):
    send_notice(plugin)
    before = copy.deepcopy(plugin.data)
    monkeypatch.setattr(actions, "_execute", lambda *_: pytest.fail("must not execute"))
    event = callback(plugin, **{field: value})
    assert actions.handle_callback(plugin, event) is False
    assert plugin.data == before and plugin.edits == [] and plugin.deletes == [] and len(plugin.messages) == 1


@pytest.mark.parametrize("changed", ["actor", "source_id", "expired", "season", "identity", "cycle", "deleted", "subscribed", "dropped", "disabled"])
def test_old_cards_cannot_act_on_changed_state(plugin, monkeypatch, changed):
    send_notice(plugin)
    event = callback(plugin)
    row = plugin.data["coming_history"][0]
    if changed == "actor":
        monkeypatch.setattr(adapter, "telegram_userid", lambda: "987")
    elif changed == "source_id":
        monkeypatch.setattr(adapter, "destinations", lambda _mtype: [{**ROUTE, "id": "new"}])
    elif changed == "expired":
        session_for(plugin, event)["expires_at"] = 0
    elif changed == "season":
        row["season"] = 3
    elif changed == "identity":
        row["media_id"] = "99"
    elif changed == "cycle":
        row["observation_notice"]["cycle"] = "next-cycle"
    elif changed == "disabled":
        plugin._enabled = False
    else:
        row[{"deleted": "observe_deleted", "subscribed": "subscribed", "dropped": "observe_dropped_at"}[changed]] = True
    before = copy.deepcopy(plugin.data)
    monkeypatch.setattr(actions, "_execute", lambda *_: pytest.fail("old card executed"))
    actions.handle_callback(plugin, event)
    assert plugin.data == before
    assert plugin.deletes == []
    if changed not in ("actor", "source_id"):
        assert plugin.edits[-1]["buttons"] is None


@pytest.mark.parametrize("season,status", [(0, "success"), (2, "success"), (2, "existing")])
def test_subscribe_reuses_safe_chain_and_closes_only_exact_observation(plugin, monkeypatch, season, status):
    send_notice(plugin, season=season)
    other = copy.deepcopy(plugin.data["coming_history"][0])
    other.update(unique="other-season", season=season + 1)
    plugin.data["coming_history"].append(other)
    received = []
    def subscribe(_plugin, **kwargs):
        received.append(kwargs)
        return {"success": status == "success", "status": status, "message": "done"}
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", subscribe)
    event = callback(plugin, original_message_id="99")
    assert actions.handle_callback(plugin, event)
    assert received[0]["season"] == season and received[0]["with_result"] is True
    assert received[0]["media_source"] == MediaSource.TMDB.value and received[0]["media_id"] == "42"
    first, second = plugin.data["coming_history"]
    assert first["observing"] is False and second["observing"] is True
    assert first.get("existing") is True if status == "existing" else first.get("subscribed") is True
    assert session_for(plugin, event)["state"] == "done"
    if status == "success":
        assert_retract_payload(plugin)
        assert plugin.edits == []
    else:
        assert plugin.deletes == []
        assert_terminal_edit(plugin, "已存在")
    assert len(plugin.messages) == 1
    actions.handle_callback(plugin, event)
    assert len(received) == 1
    assert len(plugin.messages) == 1
    if status == "success":
        assert len(plugin.deletes) == 1 and plugin.edits == []
    else:
        assert plugin.deletes == [] and len(plugin.edits) == 1


@pytest.mark.parametrize("status,retract,success", [
    ("success", True, True), ("existing", False, True), ("failed", False, False),
])
def test_execute_marks_retract_only_for_confirmed_new_subscription(plugin, monkeypatch, status, retract, success):
    send_notice(plugin)
    event = callback(plugin)
    session = session_for(plugin, event)
    item = plugin.data["coming_history"][0]
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", lambda *_args, **_kwargs: {
        "success": status == "success", "status": status, "message": "已确认订阅，已移出待定列表",
    })
    monkeypatch.setattr(actions, "_settle_subscription", lambda *_args: None)
    result = actions._execute(plugin, session, item, "s")
    assert result["success"] is success
    assert result["retract"] is retract


@pytest.mark.parametrize("failure", ["false", "none", "exception"])
def test_subscribe_retract_failure_falls_back_to_in_place_edit(plugin, monkeypatch, failure):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", lambda *_args, **_kwargs: {
        "success": True, "status": "success", "message": "done",
    })

    def delete_message(**payload):
        plugin.deletes.append(payload)
        if failure == "exception":
            raise RuntimeError("delete unavailable")
        return False if failure == "false" else None

    monkeypatch.setattr(plugin, "delete_message", delete_message)
    assert actions.handle_callback(plugin, event)
    assert_retract_payload(plugin)
    assert_terminal_edit(plugin, "已订阅")
    assert len(plugin.messages) == 1
    assert session_for(plugin, event)["state"] == "done"
    assert session_for(plugin, event)["cleanup_state"] == "edited"


@pytest.mark.parametrize("mode", ["both_false", "delete_exception_edit_false", "delete_false_edit_exception", "missing"])
def test_subscribe_retract_and_edit_failure_never_posts_receipt(plugin, monkeypatch, mode):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", lambda *_args, **_kwargs: {
        "success": True, "status": "success", "message": "done",
    })
    warnings = []
    monkeypatch.setattr(adapter.logger, "warning", warnings.append)
    if mode == "missing":
        monkeypatch.setattr(plugin.chain, "run_module", None)
    else:
        def delete_message(**payload):
            plugin.deletes.append(payload)
            if mode == "delete_exception_edit_false":
                raise RuntimeError("delete unavailable")
            return False

        def edit_message(name, **payload):
            assert name == "edit_message"
            plugin.edits.append(payload)
            if mode == "delete_false_edit_exception":
                raise RuntimeError("edit unavailable")
            return False

        monkeypatch.setattr(plugin, "delete_message", delete_message)
        monkeypatch.setattr(plugin, "edit_message", edit_message)
    assert actions.handle_callback(plugin, event)
    assert len(plugin.messages) == 1
    assert session_for(plugin, event)["state"] == "done"
    assert session_for(plugin, event)["cleanup_state"] == "failed"
    assert session_for(plugin, event)["cleanup_attempts"] == 1
    assert any("清理最终失败" in entry for entry in warnings)
    if mode == "missing":
        assert plugin.deletes == [] and plugin.edits == []
    else:
        assert len(plugin.deletes) == 1 and len(plugin.edits) == 1


@pytest.mark.parametrize("retry_outcome", ["deleted", "edited"])
def test_done_callback_retries_only_cleanup_and_never_repeats_subscription(plugin, monkeypatch, retry_outcome):
    send_notice(plugin)
    event = callback(plugin)
    business_calls = []
    delete_results = iter([False, retry_outcome == "deleted"])
    edit_results = iter([False, retry_outcome == "edited"])
    warnings = []
    monkeypatch.setattr(actions, "_execute", lambda *_args: business_calls.append(1) or {
        "success": True, "status": "已订阅", "message": "完成", "retract": True,
    })
    monkeypatch.setattr(plugin, "delete_message", lambda **payload: (
        plugin.deletes.append(payload), next(delete_results)
    )[1])
    monkeypatch.setattr(plugin, "edit_message", lambda name, **payload: (
        plugin.edits.append(payload), next(edit_results)
    )[1])
    monkeypatch.setattr(adapter.logger, "warning", warnings.append)

    assert actions.handle_callback(plugin, event)
    session = session_for(plugin, event)
    assert session["state"] == "done" and session["cleanup_state"] == "failed"
    assert session["cleanup_attempts"] == 1 and business_calls == [1]
    assert len(plugin.messages) == 1 and any("清理最终失败" in entry for entry in warnings)

    assert actions.handle_callback(plugin, event)
    assert business_calls == [1] and len(plugin.messages) == 1
    session = session_for(plugin, event)
    assert session["cleanup_state"] == retry_outcome and session["cleanup_attempts"] == 2


def test_cleanup_retries_stop_at_limit_and_reject_old_message_or_new_cycle(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    business_calls = []
    monkeypatch.setattr(actions, "_execute", lambda *_args: business_calls.append(1) or {
        "success": True, "status": "已订阅", "message": "完成", "retract": True,
    })
    monkeypatch.setattr(plugin, "delete_message", lambda **payload: plugin.deletes.append(payload) or False)
    monkeypatch.setattr(plugin, "edit_message", lambda name, **payload: plugin.edits.append(payload) or False)
    for _ in range(actions.MAX_CLEANUP_ATTEMPTS + 1):
        actions.handle_callback(plugin, event)
    session = session_for(plugin, event)
    assert session["state"] == "done" and session["cleanup_state"] == "failed"
    assert session["cleanup_attempts"] == actions.MAX_CLEANUP_ATTEMPTS
    assert business_calls == [1] and len(plugin.messages) == 1
    assert len(plugin.deletes) == actions.MAX_CLEANUP_ATTEMPTS

    wrong_message = copy.deepcopy(event)
    wrong_message.event_data["original_message_id"] = "100"
    actions.handle_callback(plugin, wrong_message)
    assert len(plugin.deletes) == actions.MAX_CLEANUP_ATTEMPTS


def test_done_cleanup_rejects_changed_observation_cycle(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(actions, "_execute", lambda *_args: {
        "success": True, "status": "已订阅", "message": "完成", "retract": True,
    })
    monkeypatch.setattr(plugin, "delete_message", lambda **payload: plugin.deletes.append(payload) or False)
    monkeypatch.setattr(plugin, "edit_message", lambda name, **payload: plugin.edits.append(payload) or False)
    actions.handle_callback(plugin, event)
    row = plugin.data["coming_history"][0]
    row["observation_notice"]["cycle"] = "new-cycle"
    actions.handle_callback(plugin, event)
    assert len(plugin.deletes) == 1 and len(plugin.edits) == 1
    assert session_for(plugin, event)["cleanup_attempts"] == 1


def test_message_older_than_48_hours_falls_back_to_terminal_edit(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(actions, "_execute", lambda *_args: {
        "success": True, "status": "已订阅", "message": "完成", "retract": True,
    })

    def too_old(**payload):
        plugin.deletes.append(payload)
        raise RuntimeError('message is too old to delete')

    monkeypatch.setattr(plugin, "delete_message", too_old)
    assert actions.handle_callback(plugin, event)
    assert len(plugin.deletes) == 1
    assert_terminal_edit(plugin, "已订阅")
    assert session_for(plugin, event)["state"] == "done"
    assert session_for(plugin, event)["cleanup_state"] == "edited"


def test_completed_failed_edit_does_not_resend_receipt_on_cleanup_retry(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin, "r")
    business_calls = []
    edit_results = iter([False, True])
    monkeypatch.setattr(actions, "_execute", lambda *_args: business_calls.append(1) or {
        "success": True, "status": "已移出", "message": "已移出",
    })
    monkeypatch.setattr(plugin, "edit_message", lambda name, **payload: (
        plugin.edits.append(payload), next(edit_results)
    )[1])
    actions.handle_callback(plugin, event)
    session = session_for(plugin, event)
    assert session["state"] == "done" and session["cleanup_state"] == "failed"
    assert len(plugin.messages) == 2
    actions.handle_callback(plugin, event)
    session = session_for(plugin, event)
    assert business_calls == [1] and session["cleanup_state"] == "edited"
    assert session["cleanup_attempts"] == 2 and len(plugin.messages) == 2


def test_missing_run_module_cleanup_retry_is_bounded_and_never_replies(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    business_calls = []
    warnings = []
    monkeypatch.setattr(actions, "_execute", lambda *_args: business_calls.append(1) or {
        "success": True, "status": "已订阅", "message": "完成", "retract": True,
    })
    monkeypatch.setattr(plugin.chain, "run_module", None)
    monkeypatch.setattr(adapter.logger, "warning", warnings.append)
    for _ in range(actions.MAX_CLEANUP_ATTEMPTS + 1):
        actions.handle_callback(plugin, event)
    session = session_for(plugin, event)
    assert session["state"] == "done" and session["cleanup_state"] == "failed"
    assert session["cleanup_attempts"] == actions.MAX_CLEANUP_ATTEMPTS
    assert business_calls == [1] and plugin.deletes == [] and plugin.edits == []
    assert len(plugin.messages) == 1 and any("缺少可调用的 run_module" in entry for entry in warnings)


def test_two_tokens_and_message_ids_clean_only_their_own_observation_cards(plugin, monkeypatch):
    send_notice(plugin)
    first_event = callback(plugin)
    second_item = create_observation(plugin, unique="dc2_coming:separate-token")
    second_buttons = actions.prepare_buttons(plugin, second_item, ROUTE, "123456")
    second_token = second_buttons[0][0]["callback_data"].rsplit("|dco:", 1)[1].split(":", 1)[0]
    second_event = copy.deepcopy(first_event)
    second_event.event_data["text"] = f"dco:{second_token}:r"
    second_event.event_data["original_message_id"] = "100"
    second_event.event_data["original_chat_id"] = "-1005678"
    monkeypatch.setattr(actions, "_execute", lambda _plugin, _session, _item, action: {
        "success": True, "status": "已订阅" if action == "s" else "已移出",
        "message": "完成", "retract": action == "s",
    })
    assert actions.handle_callback(plugin, first_event)
    assert actions.handle_callback(plugin, second_event)
    assert [payload["message_id"] for payload in plugin.deletes] == [99]
    assert str(plugin.edits[0]["message_id"]) == "100"
    assert session_for(plugin, first_event)["cleanup_state"] == "deleted"
    assert plugin.data[actions.SESSIONS_KEY][second_token]["cleanup_state"] == "edited"
    assert actions.handle_callback(plugin, first_event)
    assert actions.handle_callback(plugin, second_event)
    assert [payload["message_id"] for payload in plugin.deletes] == [99]
    assert len(plugin.edits) == 1


def test_lifecycle_stop_during_retract_prevents_edit_fallback(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", lambda *_args, **_kwargs: {
        "success": True, "status": "success", "message": "done",
    })

    def delete_message(**payload):
        plugin.deletes.append(payload)
        lifecycle.start(plugin)
        return False

    monkeypatch.setattr(plugin, "delete_message", delete_message)
    actions.handle_callback(plugin, event)
    assert_retract_payload(plugin)
    assert plugin.edits == []
    assert len(plugin.messages) == 1
    assert session_for(plugin, event)["state"] == "done"


def test_remove_archives_only_target_and_is_idempotent(plugin):
    send_notice(plugin)
    event = callback(plugin, "r")
    assert actions.handle_callback(plugin, event)
    assert plugin.data["coming_history"][0]["observe_deleted"] is True
    assert plugin.data["coming_history"][0]["observing"] is False
    assert len(plugin.data["archive_records"]) == 1
    assert plugin.deletes == []
    assert_terminal_edit(plugin, "已移出")
    assert len(plugin.messages) == 1
    actions.handle_callback(plugin, event)
    assert len(plugin.data["archive_records"]) == 1
    assert plugin.deletes == [] and len(plugin.edits) == 1
    assert "subscribe_records" not in plugin.data


def test_business_failure_keeps_original_buttons_but_uncertain_exception_never_retries(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(actions, "_execute", lambda *_: {"success": False, "message": "状态未知，未提交"})
    actions.handle_callback(plugin, event)
    assert session_for(plugin, event)["state"] == "open"
    assert plugin.edits[-1]["buttons"] and plugin.data["coming_history"][0]["observing"]
    assert plugin.deletes == []
    attempts = []
    def uncertain(*_args):
        attempts.append(1)
        raise RuntimeError("failed after external write")
    monkeypatch.setattr(actions, "_execute", uncertain)
    actions.handle_callback(plugin, event)
    actions.handle_callback(plugin, event)
    assert attempts == [1] and session_for(plugin, event)["state"] == "uncertain"
    assert plugin.edits[-1]["buttons"] is None
    assert plugin.deletes == []


def test_edit_failure_posts_noninteractive_receipt_without_new_token(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin, "r")
    monkeypatch.setattr(plugin.chain, "run_module", lambda *_args, **_kwargs: False)
    actions.handle_callback(plugin, event)
    assert plugin.deletes == []
    assert len(plugin.messages) == 2 and plugin.messages[-1]["buttons"] is None
    assert session_for(plugin, event)["state"] == "done" and len(plugin.data[actions.SESSIONS_KEY]) == 1


def test_lifecycle_stop_during_action_keeps_claim_and_prevents_replay(plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    calls = []
    def stop(*_args):
        calls.append(1)
        lifecycle.stop(plugin)
        return {"success": True}
    monkeypatch.setattr(actions, "_execute", stop)
    actions.handle_callback(plugin, event)
    assert session_for(plugin, event)["state"] == "processing" and plugin.edits == [] and plugin.deletes == []
    lifecycle.start(plugin)
    actions.handle_callback(plugin, event)
    assert calls == [1]


def pipeline_input(plugin, monkeypatch, name):
    rank = RANK if "coming" in name else {"key": "tv_global", "name": "全球口碑", "coming": False}
    raw = {"title": "测试 第二季", "link": "https://example.test/42", "year": "2026", "media_type": "tv"}
    meta = SimpleNamespace(begin_season=2)
    media = SimpleNamespace(media_source=MediaSource.TMDB, media_id="42", tmdb_id=42, title="测试", year="2026", type=MediaType.TV)
    monkeypatch.setattr(rank_candidates, "_rc", lambda *_: {})
    monkeypatch.setattr(rank_candidates, "_check_blacklist", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(rank_candidates, "_check_rank_region", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(rank_candidates, "_is_existing_media", lambda *_: False)
    monkeypatch.setattr(rank_candidates, "_snapshot_meta", lambda *_: meta)
    monkeypatch.setattr(rank_candidates, "_fetch_coming_rss", lambda *_: [dict(raw)])
    monkeypatch.setattr(rank_candidates, "_fetch_rss", lambda *_: [dict(raw)])
    monkeypatch.setattr(rank_pipeline, "_recognize_rss_item", lambda *_: (meta, media, "tv"))
    monkeypatch.setattr(rank_pipeline.utils, "get_tmdb_air_date", lambda *_args, **_kwargs: "2026-12-01")
    monkeypatch.setattr(rank_candidates.rank_timing, "resolve_release", lambda *_args, **_kwargs: ("2026", "2026-12-01"))
    monkeypatch.setattr(rank_candidates, "_add_sub", lambda *_args, **_kwargs: pytest.fail("observed item must not subscribe"))
    plugin.chain.recognize_media = lambda **_kwargs: media
    argument = [{"raw": raw, "entry": dict(raw), "mediainfo": media}] if name.endswith("snapshots") else "https://rss.test/feed"
    return rank, argument


@pytest.mark.parametrize("name", ["_process_coming_snapshots", "_process_general_snapshots", "_process_coming", "_process_general"])
def test_all_four_paths_notify_after_save_and_respect_removed_without_observation(plugin, monkeypatch, name):
    rank, argument = pipeline_input(plugin, monkeypatch, name)
    processor = getattr(rank_pipeline, name)
    processor(plugin, argument, rank)
    processor(plugin, argument, rank)
    assert len(plugin.messages) == 1 and "S02" in plugin.messages[0]["text"]
    assert "订阅待定" in plugin.messages[0]["title"] and "S02" in plugin.messages[0]["title"]
    row = plugin.data[storage.rank_history_key(rank["key"])][0]
    row.update(observe_deleted=True, observing=False)
    plugin._observe_days = 0
    processor(plugin, argument, rank)
    assert row["observe_deleted"] is True and len(plugin.messages) == 1


def test_failed_rank_save_never_sends_notification(plugin, monkeypatch):
    rank, argument = pipeline_input(plugin, monkeypatch, "_process_coming_snapshots")
    original = plugin.save_data
    def fail(key, value):
        if key == "coming_history":
            raise RuntimeError("storage unavailable")
        original(key, value)
    monkeypatch.setattr(plugin, "save_data", fail)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        rank_candidates._process_coming_snapshots(plugin, argument, rank)
    assert plugin.messages == []


@pytest.mark.parametrize("name", ["_process_coming_snapshots", "_process_general_snapshots", "_process_coming", "_process_general"])
def test_refresh_serializes_remove_and_busy_callback_does_not_consume_card(plugin, monkeypatch, name):
    rank, argument = pipeline_input(plugin, monkeypatch, name)
    send_notice(plugin, rank=rank, unique=("dc2_coming:" if rank["coming"] else "dc2_rank:") + "https://example.test/42")
    event = callback(plugin, "r")
    entered, release, removing = threading.Event(), threading.Event(), threading.Event()
    original = rank_candidates._check_observe

    def pause(*args, **kwargs):
        entered.set()
        assert release.wait(3)
        return original(*args, **kwargs)

    def remove():
        removing.set()
        return dashboard.api_delete_observation(plugin, unique=session_for(plugin, event)["unique"], rank_key=rank["key"])

    monkeypatch.setattr(rank_candidates, "_check_observe", pause)
    with ThreadPoolExecutor(max_workers=2) as pool:
        refresh = pool.submit(getattr(rank_pipeline, name), plugin, argument, rank)
        try:
            assert entered.wait(3)
            assert actions.handle_callback(plugin, event)
            assert session_for(plugin, event)["state"] == "open" and not plugin.edits and not plugin.deletes
            assert plugin.messages[-1]["buttons"] is None
            deletion = pool.submit(remove)
            assert removing.wait(3)
            with pytest.raises(FutureTimeout):
                deletion.result(timeout=0.05)
        finally:
            release.set()
        refresh.result(timeout=3)
        assert deletion.result(timeout=3)["success"] is True
    row = storage.read_rank_history(plugin, rank["key"])[0]
    assert row["observe_deleted"] is True and row["observing"] is False


def test_notice_claim_storage_failure_never_reaches_transport(plugin, monkeypatch):
    create_observation(plugin)
    original = plugin.save_data

    def fail_claim(key, value):
        if key == "coming_history" and value[0]["observation_notice"]["attempted"]:
            raise RuntimeError("claim not persisted")
        original(key, value)

    monkeypatch.setattr(plugin, "save_data", fail_claim)
    notices.send_pending(plugin, RANK)
    assert not plugin.messages
    assert not plugin.data["coming_history"][0]["observation_notice"]["attempted"]


def test_route_filter_uses_enabled_and_current_category(monkeypatch):
    from app.sdk.services import ServiceConfigHelper

    def route(name, *, enabled=True, switchs=None):
        return SimpleNamespace(id=name, name=name, type="Telegram", enabled=enabled,
                               switchs=[MessageType.Subscribe.value] if switchs is None else switchs)

    monkeypatch.setattr(ServiceConfigHelper, "get_notification_configs", lambda: [
        route("allowed"), route("disabled", enabled=False), route("other", switchs=[MessageType.Plugin.value]),
        route("empty", switchs=[]),
    ])
    assert adapter.destinations(MessageType.Subscribe) == [{"id": "allowed", "name": "allowed", "type": "telegram"}]


@pytest.mark.parametrize("active,admin,userid,expected", [
    (True, True, "123456", "123456"), (False, True, "123456", ""), (True, False, "123456", ""),
    (True, True, "-1005678", ""), (True, True, "", ""), (True, True, "not-an-id", ""),
])
def test_actor_lookup_requires_active_superuser_personal_binding(monkeypatch, active, admin, userid, expected):
    from app.db.oper.user import UserOper

    user = SimpleNamespace(is_active=active, is_superuser=admin, settings={"telegram_userid": userid})
    monkeypatch.setattr(UserOper, "get_by_name", lambda *_args, **_kwargs: user)
    assert adapter.telegram_userid() == expected
