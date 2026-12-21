from __future__ import annotations

import importlib
import os
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

import pytest

PLUGIN_DIR = Path(
    os.environ.get("DOWNLOADMANAGERLOCAL_PLUGIN_DIR")
    or Path(__file__).resolve().parents[1]
)


class NotificationType(Enum):
    """动作卡片测试使用的最小通知分类。"""

    Plugin = "插件"


def _prepare_imports() -> None:
    """安装不执行插件入口的 downloadmanagerlocal 包壳。"""
    for name in list(sys.modules):
        if name == "downloadmanagerlocal" or name.startswith("downloadmanagerlocal."):
            sys.modules.pop(name)
    package = types.ModuleType("downloadmanagerlocal")
    package.__path__ = [str(PLUGIN_DIR)]
    sys.modules["downloadmanagerlocal"] = package


@pytest.fixture(autouse=True)
def legacy_notifications(monkeypatch):
    """每次重建包壳后固定旧宿主，再让动作模块绑定能力探测。"""
    prepare_imports = _prepare_imports

    def prepare_legacy_imports():
        prepare_imports()
        notification_format = importlib.import_module("downloadmanagerlocal.service.notification_format")
        monkeypatch.setattr(notification_format, "supports_rich_plugin_notice", lambda: False)

    monkeypatch.setattr(sys.modules[__name__], "_prepare_imports", prepare_legacy_imports)


def _load(module_name: str):
    """加载指定下载中心纯 Python 模块。"""
    _prepare_imports()
    return importlib.import_module(f"downloadmanagerlocal.{module_name}")


class FakeDownloader:
    """记录全量删除参数并可模拟失败或并发阻塞。"""

    def __init__(self, *, error=None, started=None, release=None):
        """保存删除行为控制参数。"""
        self.error = error
        self.started = started
        self.release = release
        self.delete_calls = []

    def get_torrents(self, ids):
        """返回测试告警绑定的未完成任务。"""
        return [{"hash": ids[0], "state": "downloading", "added_on": 12, "save_path": "/downloads",
                 "total_size": 1000, "downloaded": 100}], None

    def delete_torrents(self, ids, delete_file):
        """记录删除调用并按测试设置返回或抛错。"""
        self.delete_calls.append((list(ids), delete_file))
        if self.started:
            self.started.set()
        if self.release:
            assert self.release.wait(timeout=2)
        if self.error:
            raise self.error
        return True


class FakePlugin:
    """提供回调动作所需的运行态、下载器和消息接口。"""

    _speed_monitor_notify = True

    def __init__(self, runtime, downloader, downloader_type="qbittorrent"):
        """绑定速度监控运行态和 fake 下载器。"""
        self._speed_monitor_runtime = runtime
        self.downloader = downloader
        self.downloader_type = downloader_type
        self.data = {}
        self.messages = []

    def service_info(self, name):
        """返回 fake qB/TR 服务。"""
        return SimpleNamespace(
            type=self.downloader_type,
            instance=self.downloader,
        )

    def get_data(self, key):
        """读取内存插件数据。"""
        return self.data.get(key)

    def save_data(self, key, value):
        """保存内存插件数据。"""
        self.data[key] = value

    def post_message(self, **kwargs):
        """记录原消息编辑参数。"""
        self.messages.append(kwargs)


class EditingChain:
    """记录通过 MoviePilot 消息链发起的原消息编辑。"""

    def __init__(self):
        """初始化编辑调用记录。"""
        self.calls = []

    def run_module(self, method, **kwargs):
        """按当前宿主入口记录支持 parse_mode 的原消息编辑。"""
        assert method == "edit_message"
        self.calls.append(kwargs)
        return True


class EditingPlugin(FakePlugin):
    """为终态收束测试提供可成功编辑原消息的处理链。"""

    def __init__(self, runtime, downloader, downloader_type="qbittorrent"):
        """初始化带消息链记录器的 fake 插件。"""
        super().__init__(runtime, downloader, downloader_type)
        self.chain = EditingChain()


def _runtime(status="notified", downloader_type="qbittorrent"):
    """构造一个已通知且可操作的异常会话。"""
    monitor = _load("service.speed_monitor")
    session = monitor.SpeedMonitorSession(
        downloader_id="qb-main",
        downloader_type=downloader_type,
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
        target_identity=[monitor.binding_of(SimpleNamespace(type=downloader_type)), 12, "/downloads"],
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
        "expires_at": 200,
        "created_at": 10,
        "updated_at": 10,
        "handled_at": 0,
        "decision": {"is_anomalous": True},
    }
    if status == "confirming":
        alert["confirmation_nonce"] = "fixture-nonce"
    return monitor.SpeedMonitorRuntime(
        sessions={"qb-main:abc123": session},
        alerts={"qb-main:abc123:1": alert},
    )


def _event(action, **overrides):
    """构造当前插件的 Telegram MessageAction 数据。"""
    data = {
        "plugin_id": "FakePlugin",
        "channel": "telegram",
        "userid": "10001",
        "text": f"dmsm:abc123:{action}",
        "source": "telegram-bot",
        "original_message_id": 77,
        "original_chat_id": 88,
    }
    data.update(overrides)
    return data


def _process(actions, plugin, action, now=100, **overrides):
    """以固定通知分类处理一次回调。"""
    if action in {"confirm", "cancel"} and "text" not in overrides:
        alert = plugin._speed_monitor_runtime.alerts["qb-main:abc123:1"]
        nonce = alert.get("confirmation_nonce")
        if nonce:
            overrides["text"] = f"dmsm:abc123:{action}.{nonce}"
    return actions.process_speed_message_action(
        plugin,
        _event(action, **overrides),
        now=now,
        notification_type=NotificationType,
    )


@pytest.mark.parametrize("downloader_type", ["qbittorrent", "transmission"])
def test_close_and_cancel_never_call_downloader_delete(downloader_type):
    """关闭与取消删除只收束卡片，不能改变下载器任务。"""
    actions = _load("service.speed_actions")

    close_runtime = _runtime(downloader_type=downloader_type)
    close_downloader = FakeDownloader()
    close_plugin = FakePlugin(close_runtime, close_downloader, downloader_type)
    assert _process(actions, close_plugin, "close") is True
    close_session = close_runtime.sessions["qb-main:abc123"]
    assert close_downloader.delete_calls == []
    assert close_session.status == "active"
    assert close_session.anomaly_active is True
    assert close_runtime.alerts["qb-main:abc123:1"]["status"] == "closed"
    assert close_plugin.messages[-1]["buttons"] is None
    assert "[qb-main] Example" in close_plugin.messages[-1]["text"]

    cancel_runtime = _runtime(downloader_type=downloader_type)
    cancel_downloader = FakeDownloader()
    cancel_plugin = FakePlugin(cancel_runtime, cancel_downloader, downloader_type)
    _process(actions, cancel_plugin, "delete")
    assert "[qb-main] Example" in cancel_plugin.messages[-1]["text"]
    assert "<blockquote>" in cancel_plugin.messages[-1]["text"]
    assert cancel_runtime.alerts["qb-main:abc123:1"]["status"] == "confirming"
    assert cancel_downloader.delete_calls == []
    confirm_callbacks = [
        button["callback_data"]
        for button in cancel_plugin.messages[-1]["buttons"][0]
    ]
    assert all(
        len(callback.encode("utf-8")) <= 64
        for callback in confirm_callbacks
    )
    _process(actions, cancel_plugin, "cancel")
    assert "[qb-main] Example" in cancel_plugin.messages[-1]["text"]
    assert cancel_downloader.delete_calls == []
    assert cancel_runtime.sessions["qb-main:abc123"].status == "active"
    assert cancel_runtime.alerts["qb-main:abc123:1"]["status"] == "notified"


@pytest.mark.parametrize("downloader_type", ["qbittorrent", "transmission"])
def test_confirm_delete_calls_qb_and_tr_with_delete_file_true(downloader_type):
    """qB/TR 确认删除都必须固定传 delete_file=True 并进入删除终态。"""
    actions = _load("service.speed_actions")
    runtime = _runtime(downloader_type=downloader_type)
    downloader = FakeDownloader()
    plugin = FakePlugin(runtime, downloader, downloader_type)

    _process(actions, plugin, "delete")
    assert downloader.delete_calls == []
    _process(actions, plugin, "confirm")
    session = runtime.sessions["qb-main:abc123"]
    alert = runtime.alerts["qb-main:abc123:1"]

    assert downloader.delete_calls == [(["abc123"], True)]
    assert session.status == "deleted"
    assert session.sample_eligible is False
    assert alert["status"] == "deleted"
    assert alert["deletion_result"] == {
        "success": True,
        "delete_file": True,
        "completed_at": 100,
    }
    assert plugin.data["speed_monitor_sessions"]["items"]["qb-main:abc123"]["status"] == "deleted"


def test_confirm_delete_edits_original_card_when_terminal_result_has_no_buttons():
    """确认删除成功时无按钮结果必须原地编辑，不能留下旧确认卡片。"""
    actions = _load("service.speed_actions")
    runtime = _runtime("confirming")
    downloader = FakeDownloader()
    plugin = EditingPlugin(runtime, downloader)

    _process(actions, plugin, "confirm", plugin_id="EditingPlugin")

    assert plugin.messages == []
    assert len(plugin.chain.calls) == 1
    edit = plugin.chain.calls[0]
    assert edit["message_id"] == 77
    assert edit["chat_id"] == 88
    assert edit["title"] == "✅ 下载中心 · 删除请求已执行"
    assert "[qb-main] Example" in edit["text"]
    assert "已通知 qb-main 删除该种子及本地全部数据。" in edit["text"]
    assert "delete_file" not in edit["text"]
    assert edit["buttons"] is None
    assert edit["parse_mode"] == "HTML"


def test_unauthorized_expired_terminal_and_repeated_callbacks_are_idempotent():
    """越权、过期、终态和重复点击均不得调用删除器。"""
    actions = _load("service.speed_actions")
    runtime = _runtime()
    downloader = FakeDownloader()
    plugin = FakePlugin(runtime, downloader)

    _process(actions, plugin, "delete", userid="99999")
    assert "[qb-main]" not in plugin.messages[-1]["text"]
    assert plugin.messages[-1]["original_message_id"] is None
    _process(actions, plugin, "delete", now=200)
    assert "[qb-main] Example" in plugin.messages[-1]["text"]
    assert runtime.alerts["qb-main:abc123:1"]["status"] == "expired"
    assert "confirmation_nonce" not in runtime.alerts["qb-main:abc123:1"]
    assert downloader.delete_calls == []

    runtime.sessions["qb-main:abc123"].status = "completed"
    _process(actions, plugin, "delete")
    _process(actions, plugin, "confirm")
    assert downloader.delete_calls == []

    deleted_runtime = _runtime("confirming")
    deleted_downloader = FakeDownloader()
    deleted_plugin = FakePlugin(deleted_runtime, deleted_downloader)
    _process(actions, deleted_plugin, "confirm")
    _process(actions, deleted_plugin, "confirm")
    assert deleted_downloader.delete_calls == [(["abc123"], True)]


def test_delete_failure_is_persisted_and_can_be_cancelled_without_second_call():
    """删除失败应保持确认态并持久化失败，取消后不自动重试。"""
    actions = _load("service.speed_actions")
    runtime = _runtime("confirming")
    downloader = FakeDownloader(error=RuntimeError("offline"))
    plugin = FakePlugin(runtime, downloader)

    _process(actions, plugin, "confirm")
    alert = runtime.alerts["qb-main:abc123:1"]
    assert alert["status"] == "confirming"
    assert alert["deletion_result"]["success"] is False
    assert alert["deletion_result"]["error"] == "offline"
    assert "[qb-main] Example" in plugin.messages[-1]["text"]
    assert "<blockquote expandable>offline</blockquote>" in plugin.messages[-1]["text"]
    persisted_alert = plugin.data["speed_monitor_alerts"]["items"]["qb-main:abc123:1"]
    assert persisted_alert["deletion_result"]["error"] == "offline"

    _process(actions, plugin, "cancel")
    assert downloader.delete_calls == [(["abc123"], True)]
    assert runtime.alerts["qb-main:abc123:1"]["status"] == "notified"


def test_completion_and_delete_share_session_lock_and_only_one_terminal_wins():
    """删除进行中遇到完成扫描时只能有一个终态动作获胜。"""
    actions = _load("service.speed_actions")
    monitor = importlib.import_module("downloadmanagerlocal.service.speed_monitor")
    runtime = _runtime("confirming")
    delete_started = threading.Event()
    allow_delete = threading.Event()
    downloader = FakeDownloader(started=delete_started, release=allow_delete)
    plugin = FakePlugin(runtime, downloader)

    with ThreadPoolExecutor(max_workers=2) as executor:
        delete_future = executor.submit(
            _process, actions, plugin, "confirm", 100
        )
        assert delete_started.wait(timeout=2)
        completion_future = executor.submit(
            monitor._finish_session,
            runtime,
            "qb-main:abc123",
            "completed",
            101,
        )
        allow_delete.set()
        assert delete_future.result(timeout=2) is True
        assert completion_future.result(timeout=2) is False

    assert downloader.delete_calls == [(["abc123"], True)]
    assert runtime.sessions["qb-main:abc123"].status == "deleted"
    assert len(runtime.alerts) == 1


@pytest.mark.parametrize("change", ["legacy", "replaced", "complete", "unknown_state", "protected"])
def test_obsolete_target_never_reaches_delete(change):
    """旧告警和已变更或受保护的任务均应在最终确认时失效。"""
    actions = _load("service.speed_actions")
    runtime = _runtime("confirming")
    downloader = FakeDownloader()
    plugin = FakePlugin(runtime, downloader)
    raw = downloader.get_torrents(["abc123"])[0][0]
    if change == "legacy":
        runtime.alerts["qb-main:abc123:1"].pop("target_identity")
    elif change == "replaced":
        raw["added_on"] += 1
    elif change == "unknown_state":
        raw["state"] = "moving"
    elif change == "complete":
        raw["state"] = "uploading"
    else:
        from downloadmanagerlocal.model.sync_delete import BLOCKS_KEY
        plugin.data[BLOCKS_KEY] = {"task": {"downloader": "qb-main", "identity": ["abc123", 12, "/downloads"]}}
    downloader.get_torrents = lambda ids: ([raw], None)
    _process(actions, plugin, "confirm")
    assert downloader.delete_calls == []
    assert runtime.alerts["qb-main:abc123:1"]["status"] == "expired"


def test_cancel_then_reopen_rejects_old_confirmation_button():
    actions = _load("service.speed_actions")
    runtime = _runtime()
    downloader = FakeDownloader()
    plugin = FakePlugin(runtime, downloader)
    _process(actions, plugin, "delete")
    alert = runtime.alerts["qb-main:abc123:1"]
    old_nonce = alert.get("confirmation_nonce")
    assert old_nonce
    old_text = f"dmsm:abc123:confirm.{old_nonce}"
    _process(actions, plugin, "cancel")
    assert not alert.get("confirmation_nonce")
    _process(actions, plugin, "delete")
    assert alert["confirmation_nonce"] != old_nonce
    _process(actions, plugin, "confirm", text=old_text)
    assert downloader.delete_calls == []
    assert alert["status"] == "confirming"
    _process(actions, plugin, "confirm")
    assert downloader.delete_calls == [(["abc123"], True)]
    assert not alert.get("confirmation_nonce")


def test_failed_delete_consumes_nonce_and_requires_fresh_retry():
    actions = _load("service.speed_actions")
    runtime = _runtime("confirming")
    downloader = FakeDownloader(error=RuntimeError("offline"))
    plugin = FakePlugin(runtime, downloader)
    alert = runtime.alerts["qb-main:abc123:1"]
    old_text = f"dmsm:abc123:confirm.{alert['confirmation_nonce']}"
    _process(actions, plugin, "confirm", text=old_text)
    assert len(downloader.delete_calls) == 1
    assert alert["confirmation_nonce"] != "fixture-nonce"
    _process(actions, plugin, "confirm", text=old_text)
    assert len(downloader.delete_calls) == 1


def test_legacy_confirmation_without_nonce_never_deletes():
    actions = _load("service.speed_actions")
    runtime = _runtime("confirming")
    downloader = FakeDownloader()
    plugin = FakePlugin(runtime, downloader)
    _process(actions, plugin, "confirm", text="dmsm:abc123:confirm")
    assert downloader.delete_calls == []
