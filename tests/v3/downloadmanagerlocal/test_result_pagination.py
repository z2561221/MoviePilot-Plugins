"""分页优化必须减少详情读取，并保留回执变化和数据损坏边界。"""

from collections import Counter
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import reseed, reseed_results
from app.plugins.downloadmanagerlocal.storage import reseed_history


def fixture_store():
    task_id = "a" * 32
    task = {"task_id": task_id, "created_at": 1, "updated_at": 2, "result_count": 10000}
    stored = {"reseed_task": task}
    for page in range(100):
        stored[f"reseed_result_{page}"] = {"task_id": task_id, "items": [
            {"state": "added", "target_hash": str(page * 100 + number), "downloader": "QB"}
            for number in range(100)]}
    reads = Counter()

    def load(key):
        reads[key] += 1
        return deepcopy(stored.get(key))

    return SimpleNamespace(get_data=load), stored, reads, task_id


def test_round_filters_cover_late_pages_and_warm_navigation_reads_only_selected_pages():
    plugin, stored, reads, task_id = fixture_store()
    for page, site in [(0, "甲站"), (56, "乙站"), (92, "甲站")]:
        stored[f"reseed_result_{page}"]["items"][0].update(
            source_name="Example 剧集", site=site, state="failed", recorded_at=1000, retry_at=260200,
            reason_code="torrent_unavailable", response_kind="html_other", http_status=404,
            retry_state="scheduled", failure_count=2, message="站点返回网页内容（HTTP 404）",
        )
    result = reseed.results(plugin, task_id, limit=1, state="failed", keyword="eXample 404", site="甲站", order="desc")
    assert result["total"] == 2 and result["counts"]["failed"] == 3
    assert result["items"][0]["target_hash"] == "9200"
    assert set(result["sites"]) == {"甲站", "乙站"}
    summary = result["items"][0]["summary"]
    assert summary == "站点返回网页，3 天后可重试"
    assert {"reason": summary, "state": "failed", "count": 3} in result["reason_groups"]
    assert sum(group["count"] for group in result["reason_groups"]) == 10000
    reads.clear()
    page = reseed.results(plugin, task_id, offset=1, limit=1, order="desc", reason=summary)
    assert page["total"] == 3 and page["items"][0]["target_hash"] == "5600"
    assert sum(n for key, n in reads.items() if key.startswith("reseed_result_")) == 1
    assert reseed.results(plugin, task_id, keyword="无结果")["total"] == 0


def test_warm_page_reads_one_detail_page_and_receipt_changes_rebuild_counts():
    plugin, stored, reads, task_id = fixture_store()
    first = reseed.results(plugin, task_id, 0, 15)
    assert first["counts"]["added"] == 10000
    reads.clear()
    second = reseed.results(plugin, task_id, 100, 15)
    assert second["items"][0]["target_hash"] == "100"
    assert sum(count for key, count in reads.items() if key.startswith("reseed_result_")) == 1
    stored[f"reseed_history_{task_id}_0_receipts"] = {
        "QB::100": {"state": "verification_failed", "stage": "verification", "message": "校验失败"}}
    changed = reseed.results(plugin, task_id, 0, 15, "failed")
    assert changed["total"] == 1 and changed["counts"]["added"] == 9999
    assert changed["items"][0]["target_hash"] == "100"


def test_progress_heartbeat_does_not_rebuild_result_page_index():
    """任务进度心跳变化不能触发所有结果页索引重建。"""
    plugin, stored, reads, task_id = fixture_store()
    reseed.results(plugin, task_id, 0, 15)
    reads.clear()
    stored["reseed_task"]["updated_at"] += 60
    stored["reseed_task"]["phase"] = "正在导出 Pieces 元数据"

    result = reseed.results(plugin, task_id, 100, 15)

    assert result["items"][0]["target_hash"] == "100"
    assert sum(count for key, count in reads.items() if key.startswith("reseed_result_")) == 1


def test_missing_selected_page_is_not_hidden_by_cached_index():
    plugin, stored, _, task_id = fixture_store()
    reseed.results(plugin, task_id, 0, 15)
    del stored["reseed_result_5"]
    with pytest.raises(ValueError, match="缺失"):
        reseed.results(plugin, task_id, 500, 15)


def history_store():
    """六轮各有一页结果，只有当前请求的轮次允许读取详情。"""
    tasks = [{"task_id": f"{number:032x}", "status": "completed", "result_count": 1,
              "created_at": number, "updated_at": number + 1} for number in range(1, 7)]
    stored = {reseed.TASK_KEY: tasks[0], reseed_history.INDEX_KEY: {"items": tasks}}
    for position, task in enumerate(tasks):
        key = reseed_history.page_key(task["task_id"], 0) if position else "reseed_result_0"
        stored[key] = {"task_id": task["task_id"], "items": [
            {"state": "pending", "downloader": "QB", "target_hash": "target"}]}
    reads = Counter()

    def load(key):
        reads[key] += 1
        return deepcopy(stored.get(key))

    return SimpleNamespace(get_data=load), stored, reads, tasks


@pytest.mark.parametrize("offset,limit", [(0, 2), (2, 2), (6, 2), (0, 0)])
def test_history_only_settles_requested_rounds(offset, limit):
    plugin, _, reads, tasks = history_store()
    page = reseed.history(plugin, offset, limit)
    expected = tasks[offset:offset + limit]
    assert page["total"] == len(tasks)
    assert [item["task_id"] for item in page["items"]] == [item["task_id"] for item in expected]
    assert page["retention_days"] == reseed_history.RETENTION_DAYS
    assert page["max_runs"] == reseed_history.MAX_RUNS
    allowed = {task["task_id"] for task in expected}
    for position, task in enumerate(tasks):
        key = reseed_history.page_key(task["task_id"], 0) if position else "reseed_result_0"
        assert bool(reads[key]) == (task["task_id"] in allowed)
        receipt_key = reseed_history.page_key(task["task_id"], 0) + "_receipts"
        assert bool(reads[receipt_key]) == (task["task_id"] in allowed)


def test_history_reuses_summaries_but_receipt_changes_recount_only_affected_round():
    plugin, stored, reads, tasks = history_store()
    first = reseed.history(plugin, limit=2)
    assert [item["pending"] for item in first["items"]] == [1, 1]
    reads.clear()
    assert reseed.history(plugin, limit=2) == first
    assert reads["reseed_result_0"] == 0
    assert all(reads[reseed_history.page_key(task["task_id"], 0)] == 0 for task in tasks[1:])
    task = tasks[1]
    stored[reseed_history.page_key(task["task_id"], 0) + "_receipts"] = {
        "QB::target": {"state": "verified", "message": "校验完成", "stage": "verification"}}
    reads.clear()
    changed = reseed.history(plugin, limit=2)
    assert changed["total"] == len(tasks)
    assert changed["items"][0] == first["items"][0]
    assert changed["items"][1]["pending"] == 0 and changed["items"][1]["added"] == 1
    assert changed["items"][1]["cause_counts"]["success"] == 1
    assert reads["reseed_result_0"] == 0
    assert reads[reseed_history.page_key(task["task_id"], 0)] == 1
    reads.clear()
    assert reseed.history(plugin, limit=2) == changed
    assert reads[reseed_history.page_key(task["task_id"], 0)] == 0


def test_history_reuses_complete_saved_summary_without_reading_result_pages():
    plugin, stored, reads, tasks = history_store()
    stored[reseed.TASK_KEY].update(added=0, failed=0, pending=1, skipped=0, cause_counts={"unknown": 1})
    result = reseed.history(plugin, limit=1)
    assert result["items"][0]["pending"] == 1
    assert result["items"][0]["cause_counts"]["unknown"] == 1
    assert reads["reseed_result_0"] == 0
    assert result["total"] == len(tasks)


def test_history_projects_rows_outside_task_lock(monkeypatch):
    plugin, _, _, _ = history_store()
    project = reseed_results.project_row
    held = False

    class TrackingLock:
        def __enter__(self):
            nonlocal held
            assert not held
            held = True

        def __exit__(self, *_):
            nonlocal held
            held = False

    def project_unlocked(*args, **kwargs):
        assert not held, "历史结果投影不能持有任务锁"
        return project(*args, **kwargs)

    plugin._reseed_lock = TrackingLock()
    projected = Mock(side_effect=project_unlocked)
    monkeypatch.setattr(reseed_results, "project_row", projected)
    assert len(reseed.history(plugin, limit=2)["items"]) == 2
    assert projected.call_count == 2


def test_history_follows_current_round_when_it_is_archived_during_query(monkeypatch):
    plugin, stored, _, tasks = history_store()
    receipts = reseed_history.receipts

    def archive_during_read(owner, task_id):
        if task_id == tasks[0]["task_id"]:
            stored[reseed_history.page_key(task_id, 0)] = stored.pop("reseed_result_0")
            stored[reseed.TASK_KEY] = {"task_id": "f" * 32, "result_count": 0}
        return receipts(owner, task_id)

    monkeypatch.setattr(reseed_history, "receipts", archive_during_read)
    result = reseed.history(plugin, limit=1)
    assert result["items"][0]["task_id"] == tasks[0]["task_id"]
    assert result["items"][0]["pending"] == 1
