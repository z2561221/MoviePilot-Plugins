"""删除与转移按真实结果结算；模板不解释外部名称中的标点。"""

from threading import Event
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.service import (
    auto_delete,
    notification_format,
    sync_delete,
    transfer,
)
from app.schemas.types import MessageType
from app.sdk.services import ServiceConfigHelper


@pytest.fixture(autouse=True)
def legacy_notifications(monkeypatch):
    """本模块固定验证旧宿主的逐路由投递与 HTML 回退。"""
    monkeypatch.setattr(notification_format, "supports_rich_plugin_notice", lambda: False)


@pytest.fixture
def recipient(monkeypatch):
    monkeypatch.setattr(ServiceConfigHelper, "get_notification_configs", lambda: [
        SimpleNamespace(enabled=True, name="bot", type="telegram", switchs=["插件"])])
    messages = []
    return SimpleNamespace(post_message=lambda **msg: messages.append(msg), messages=messages,
                           get_data=lambda *args, **kwargs: {})


@pytest.mark.parametrize("state,emoji", [
    ("completed", "✅"), ("review", "⚠️"), ("failed", "❌"),
    ("failed_with_side_effects", "⚠️"), ("skipped", "ℹ️"),
])
def test_sync_delete_worker_uses_actual_outcomes(monkeypatch, recipient, state, emoji):
    has_effects = state in {"completed", "review", "failed_with_side_effects"}
    job = {"id": "job", "event": {"name": "_M*\n<&>", "paths": ["/a_*<&>"]},
           "records_done": [1] if has_effects else [],
           "plan": {"cloud_files": [{"path": "/a_*<&>", "status": "absent"}],
                    "source_files": [{"path": "/local", "status": "deleted" if has_effects else "pending"}],
                    "tasks": [{"status": "paused" if has_effects else "pending"}],
                    "skip_reason": "<跳过>" if state == "skipped" else ""}}
    recipient._sync_delete_notify = True
    # 这里只验证终态通知格式；退避重试由专门的重试用例覆盖。
    runtime = sync_delete.DeleteRuntime(recipient, retry_delays=(), settle_delay=0)
    monkeypatch.setattr(runtime.store, "get", lambda _: job)
    monkeypatch.setattr(runtime, "save", lambda _: None)

    def execute(current):
        if state == "review":
            raise sync_delete.DeleteRejected("<待核对>")
        if state in {"failed", "failed_with_side_effects"}:
            raise OSError("不可用")
        current["state"] = state

    monkeypatch.setattr(runtime, "execute", execute)
    get = runtime.queue.get

    def next_job(*args, **kwargs):
        # task_done 后在下一次取任务时退出，让静音与正常通知都独立于停机。
        if runtime.queue.unfinished_tasks == 0:
            runtime.stop.set()
            raise sync_delete.Empty
        return get(*args, **kwargs)

    monkeypatch.setattr(runtime.queue, "get", next_job)
    runtime.queue.put(job["id"])
    runtime.run()
    assert runtime.stop.is_set() and runtime.queue.unfinished_tasks == 0
    if state == "skipped":
        assert job["state"] == "skipped"
        assert recipient.messages == []
        return
    telegram, web = recipient.messages
    expected_title = {"completed": "✅ 下载中心 · 同步删除完成",
                      "failed": "❌ 下载中心 · 同步删除失败"}.get(state, "⚠️ 下载中心 · 同步删除待处理")
    assert telegram["title"] == web["title"] == expected_title
    assert telegram["title"].startswith(emoji) and telegram["mtype"] == MessageType.Plugin
    assert telegram["parse_mode"] == "HTML" and "<b>_M* &lt;&amp;&gt;</b>" in telegram["text"]
    assert "网盘删除 0（原已不存在 1）" in web["text"]
    count = int(has_effects)
    assert f"源文件删除 {count}" in web["text"]
    assert f"种子移除 0 · 保留并暂停 {count}" in web["text"]
    assert f"整理记录清理 {count}" in web["text"]
    assert "/a_*<&>" in web["text"] and "<blockquote expandable>" in telegram["text"]
    if state == "review":
        assert "&lt;待核对&gt;" in telegram["text"]
    if state in {"failed", "failed_with_side_effects"}:
        assert job["state"] == "failed" and job["needs_review"] is has_effects


def test_sync_delete_skipped_result_card_still_formats():
    card = sync_delete._result_card({"state": "skipped", "event": {"name": "媒体"},
                                     "plan": {"skip_reason": "<跳过>"}})
    assert card.title == "ℹ️ 下载中心 · 同步删除无需处理"
    assert "<跳过>" in card.details


@pytest.mark.parametrize("review", [True, False])
def test_auto_delete_uses_one_summary_with_rules_and_five_tasks(recipient, review):
    jobs = [{"name": f"任务<{index}>", "state": "paused", "rule_name": "规则&A",
             "matches": [{"rule_name": "规则<B>", "status": "match"}]} for index in range(7)]
    if review:
        jobs[-1].update(state="review", error="错误<末项>")
    auto_delete.send_notification(recipient, SimpleNamespace(reviewed=int(review), paused=7-int(review), removed=0), jobs)
    telegram, web = recipient.messages
    assert telegram["title"] == ("⚠️ 下载中心 · 自动删除待复核" if review else "✅ 下载中心 · 自动删除完成")
    assert "命中规则：规则&amp;A、规则&lt;B&gt;" in telegram["text"] and "任务<5>" not in web["text"]
    assert web["text"].count("任务<") == 5 and "命中依据" not in web["text"]
    if review:
        assert "错误&lt;末项&gt;" in telegram["text"]


@pytest.mark.parametrize("outcome,emoji", [("done", "✅"), ("missing", "⚠️"), ("stopped", "⏹")])
def test_transfer_batch_reports_failures_and_counts(monkeypatch, tmp_path, recipient, outcome, emoji):
    event = Event()
    recipient._event, recipient._notify, recipient._fromtorrentpath = event, True, str(tmp_path)
    recipient._retry_failed_renames = lambda _: None
    source = SimpleNamespace(name="源<&>", type="qbittorrent", instance=object())
    target = SimpleNamespace(name="目标", instance=object())
    rows = [{"hash": str(index), "torrent": {"name": f"任务<{index}>"}} for index in range(7)]
    monkeypatch.setattr(transfer, "validate_config", lambda _: True)
    monkeypatch.setattr(transfer, "select_candidates", lambda *args, **kwargs: rows)
    monkeypatch.setattr(transfer, "record_transfer_success", lambda *args, **kwargs: None)
    monkeypatch.setattr(transfer, "target_retired", lambda *args: False)
    if outcome == "done":
        monkeypatch.setattr(transfer, "_execute_transfer_item", lambda *args: (1, "", 0, 0, False))
    elif outcome == "stopped":
        def stop(*args):
            event.set()
            return 0, "", 0, 0, True
        monkeypatch.setattr(transfer, "_execute_transfer_item", stop)
    transfer._transfer_snapshot.__wrapped__(recipient, rows, source, target, "手动", 0)
    telegram, web = recipient.messages
    assert telegram["title"].startswith(emoji) and "源&lt;&amp;&gt; → 目标" in telegram["text"]
    assert "去重 0 · 共计 7" in web["text"]
    if outcome == "missing":
        assert "失败 7" in web["text"] and web["text"].count("种子文件不存在") == 5
        assert "任务&lt;4&gt;" in telegram["text"] and "任务&lt;5&gt;" not in telegram["text"]
    else:
        assert "blockquote" not in telegram["text"]
