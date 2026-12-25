"""辅种短原因、重试档位与各自独立的整轮筛选计数。"""

from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.controller import reseed as controller
from app.plugins.downloadmanagerlocal.model.reseed import ResultItem, ResultPage
from app.plugins.downloadmanagerlocal.service import reseed
from app.plugins.downloadmanagerlocal.service.reseed_results import project_row
from app.plugins.downloadmanagerlocal.storage import reseed_history

TASK_ID = "e" * 32


def result_store(rows, *, archived=False):
    task = {"task_id": TASK_ID, "created_at": 1, "result_count": len(rows)}
    stored = {reseed.TASK_KEY: task}
    if archived:
        stored[reseed.TASK_KEY] = {"task_id": "f" * 32}
        stored[reseed_history.INDEX_KEY] = {"items": [task]}
    for start in range(0, len(rows), 100):
        key = reseed_history.page_key(TASK_ID, start // 100) if archived else f"reseed_result_{start // 100}"
        stored[key] = {"task_id": TASK_ID, "items": deepcopy(rows[start:start + 100])}
    reads = Counter()

    def load(key):
        reads[key] += 1
        return deepcopy(stored.get(key))

    return SimpleNamespace(get_data=load), stored, reads


def failed(site="甲站", kind="html_other", days=1, name="Example"):
    row = {"state": "failed", "message": "旧文案", "source_name": name, "site": site,
           "reason_code": "torrent_unavailable", "response_kind": kind, "recorded_at": 1000}
    if days:
        row.update(retry_at=1000 + days * 86400, retry_state="scheduled")
    return row


@pytest.mark.parametrize("row,label", [
    ({"state": "skipped", "reason_code": "already_exists"}, "下载任务已存在"),
    ({"state": "skipped", "reason_code": "duplicate"}, "本轮已经处理"),
    ({"state": "skipped", "reason_code": "limit"}, "本轮名额已满"),
    ({"state": "skipped", "reason_code": "site_wait"}, "站点冷却中"),
    ({"state": "skipped", "message": "torrent 包含不安全的文件路径"}, "文件路径异常"),
    (failed(), "站点返回网页"),
    (failed(kind="empty"), "站点返回空内容"),
    ({"state": "failed", "reason_code": "torrent_fetch_failed"}, "未获取种子文件"),
    ({"state": "failed", "reason_code": "site_unavailable"}, "站点暂时不可用"),
    ({"state": "added"}, "下载器已添加"),
    ({"state": "skipped", "message": "目标任务已存在"}, "下载任务已存在"),
    ({"state": "pending", "message": "未保存原因"}, "未保存原因"),
])
def test_projection_exposes_short_reason_without_parsing_saved_summary(row, label):
    row = {"message": "明细", "summary": "此摘要不能用于识别原因，3 天后可重试", **row}
    projected = project_row(deepcopy(row), {"task_id": TASK_ID}, {}, {})
    assert projected["reason_label"] == label
    assert ResultItem(**projected).reason_label == label


@pytest.mark.parametrize("changes,tier", [
    ({}, "24 小时后"),
    ({"retry_at": 1000 + 3 * 86400}, "3 天后"),
    ({"retry_at": 1000 + 7 * 86400}, "7 天后"),
    ({"retry_at": 1000 + 30 * 86400}, "30 天后"),
    ({"retry_at": None}, "未记录"),
    ({"retry_at": "bad"}, "未记录"),
    ({"recorded_at": "bad"}, "未记录"),
    ({"recorded_at": 0}, "未记录"),
    ({"retry_at": 900}, "未记录"),
    ({"retry_state": "stopped"}, "已停止重试"),
    ({"retry_state": "configuration"}, "等待配置更新"),
    ({"retry_state": "disabled"}, "自动重试已关闭"),
    ({"state": "skipped", "reason_code": "limit", "retry_at": None, "retry_state": ""}, ""),
    ({"state": "skipped", "reason_code": "duplicate"}, ""),
    ({"state": "added", "retry_state": "scheduled"}, ""),
    ({"state": "skipped", "reason_code": "failure_cache"}, "24 小时后"),
])
def test_retry_tier_uses_saved_times_and_state(changes, tier):
    projected = project_row({**failed(), **changes}, {"task_id": TASK_ID}, {}, {})
    assert projected["retry_tier"] == tier


@pytest.mark.parametrize("archived", [False, True])
def test_full_round_breakdown_preserves_legacy_groups_and_exact_drilldown(archived):
    rows = [failed() for _ in range(22)] + [failed(days=3) for _ in range(3)]
    rows += [failed(kind="empty") for _ in range(9)] + [failed(kind="empty", days=3)]
    rows += [{"state": "failed", "message": "未取到种子文件", "reason_code": "torrent_fetch_failed",
              "recorded_at": 1000, "retry_at": 87400} for _ in range(3)]
    rows += [{"state": "failed", "message": "临时故障", "reason_code": "site_unavailable",
              "recorded_at": 1000, "retry_at": 87400} for _ in range(2)]
    rows += [{"state": "added", "message": "确认", "downloader": "QB", "target_hash": str(n)} for n in range(50)]
    rows += [{"state": "skipped", "message": "上限", "reason_code": "limit"} for _ in range(57)]
    rows += [{"state": "skipped", "message": "已存在", "reason_code": "already_exists"} for _ in range(1072)]
    rows += [{"state": "skipped", "message": "本轮处理过", "reason_code": "duplicate"} for _ in range(195)]
    rows += [{"state": "skipped", "message": "冷却", "reason_code": "site_wait"} for _ in range(2)]
    rows += [{"state": "skipped", "message": "torrent 包含不安全的文件路径",
              "provider": "pieces", "recorded_at": 1000, "retry_at": 87400}]
    plugin, stored, _ = result_store(rows, archived=archived)
    original = deepcopy(stored)
    all_rows = reseed.results(plugin, TASK_ID)
    assert all_rows["total"] == 1417
    assert all_rows["counts"] == {"added": 50, "failed": 40, "pending": 0, "skipped": 1327}
    assert sum(item["count"] for item in all_rows["breakdown"]) == len(rows)
    assert {"state": "failed", "reason": "站点返回网页", "tier": "24 小时后", "count": 22} in all_rows["breakdown"]
    assert {"state": "failed", "reason": "站点返回网页", "tier": "3 天后", "count": 3} in all_rows["breakdown"]
    assert {"state": "skipped", "reason": "本轮名额已满", "tier": "", "count": 57} in all_rows["breakdown"]
    for group in all_rows["breakdown"]:
        result = reseed.results(plugin, TASK_ID, state=group["state"],
                                reason_label=group["reason"], retry_tier=group["tier"])
        assert result["total"] == group["count"]
        assert result["breakdown"] == all_rows["breakdown"]
    old = "站点返回网页，3 天后可重试"
    assert {"state": "failed", "reason": old, "count": 3} in all_rows["reason_groups"]
    assert reseed.results(plugin, TASK_ID, reason=old)["total"] == 3
    validated = ResultPage(**all_rows).model_dump()
    assert validated["breakdown"] == all_rows["breakdown"]
    assert validated["items"][0]["retry_tier"] == "24 小时后"
    assert stored == original


def test_missing_failed_time_is_a_separate_exact_tier_and_blank_tier_is_not_invented():
    plugin, _, _ = result_store([failed(days=0), failed()])
    page = reseed.results(plugin, TASK_ID, reason_label="站点返回网页", retry_tier="未记录")
    assert page["total"] == 1
    assert page["items"][0]["retry_at"] is None
    assert page["reason_counts"] == {"站点返回网页": 2}
    assert {"state": "failed", "reason": "站点返回网页", "tier": "未记录", "count": 1} in page["breakdown"]
    assert reseed.results(plugin, TASK_ID, retry_tier="24 小时")["total"] == 0


def test_empty_round_returns_all_empty_facets_and_zero_state_counts():
    plugin, _, _ = result_store([])
    page = reseed.results(plugin, TASK_ID)
    assert page["total"] == 0 and page["items"] == []
    assert page["breakdown"] == [] and page["reason_groups"] == []
    assert page["reason_counts"] == page["site_counts"] == {}
    assert page["state_counts"] == dict.fromkeys(("added", "failed", "pending", "skipped"), 0)


def facet_rows():
    return [failed(), failed(days=3), failed(kind="empty"), failed(site="乙站", days=3),
            failed(site="乙站", kind="empty"), failed(site="甲站", days=3, name="Other"),
            {"state": "added", "message": "完成", "site": "甲站", "source_name": "Example"},
            {"state": "skipped", "message": "上限", "reason_code": "limit", "site": "乙站", "source_name": "Example"}]


def test_facet_counts_ignore_only_their_own_dimensions():
    plugin, _, _ = result_store(facet_rows())
    page = reseed.results(plugin, TASK_ID, state="failed", site="甲站", keyword="EXAMPLE",
                          reason_label="站点返回网页", retry_tier="3 天后")
    assert page["total"] == 1
    assert page["reason_counts"] == {"站点返回网页": 2, "站点返回空内容": 1}
    assert page["site_counts"] == {"甲站": 1, "乙站": 1}
    assert page["state_counts"] == {"added": 1, "failed": 3, "pending": 0, "skipped": 0}
    assert page["counts"] == {"added": 1, "failed": 6, "pending": 0, "skipped": 1}
    assert sum(group["count"] for group in page["breakdown"]) == 8
    missing = reseed.results(plugin, TASK_ID, state="failed", site="不存在", reason_label="不存在")
    assert missing["total"] == 0 and missing["reason_counts"] == {}
    assert missing["site_counts"] == {} and not any(missing["state_counts"].values())


def test_short_reason_is_searchable_and_legacy_reason_does_not_shrink_reason_counts():
    rows = facet_rows() + [{"state": "skipped", "message": "目标任务已存在", "site": "甲站"}]
    plugin, _, _ = result_store(rows)
    short = reseed.results(plugin, TASK_ID, keyword="下载任务已存在")
    assert short["total"] == 1
    old = reseed.results(plugin, TASK_ID, state="failed", site="甲站", keyword="Example",
                         reason="站点返回网页，3 天后可重试", reason_label="站点返回网页", retry_tier="3 天后")
    assert old["total"] == 1
    assert old["reason_counts"] == {"站点返回网页": 2, "站点返回空内容": 1}
    assert old["site_counts"] == {"甲站": 1, "乙站": 1}


def test_structured_reason_takes_precedence_over_stale_legacy_message():
    projected = project_row({"state": "skipped", "reason_code": "limit", "message": "目标任务已存在"},
                            {"task_id": TASK_ID}, {}, {})
    assert projected["reason_label"] == "本轮名额已满"
    assert projected["summary"] == "任务已存在，无需重复添加"


def test_warm_facets_and_reverse_page_reuse_index():
    plugin, _, reads = result_store([failed(days=3) for _ in range(10000)])
    first = reseed.results(plugin, TASK_ID, limit=1)
    reads.clear()
    page = reseed.results(plugin, TASK_ID, limit=15, offset=100, state="failed", keyword="EXAMPLE",
                          reason_label="站点返回网页", retry_tier="3 天后", order="desc")
    assert page["total"] == 10000
    assert page["reason_counts"] == {"站点返回网页": 10000}
    assert page["site_counts"] == {"甲站": 10000}
    assert page["state_counts"]["failed"] == 10000
    assert page["breakdown"] == first["breakdown"]
    assert sum(n for key, n in reads.items() if key.startswith("reseed_result_")) == 1


def test_receipt_rebuilds_breakdown_and_clears_old_retry_fields():
    row = {**failed(), "state": "pending", "downloader": "QB", "target_hash": "hash"}
    plugin, stored, _ = result_store([row])
    reseed.results(plugin, TASK_ID)
    stored[reseed_history.page_key(TASK_ID, 0) + "_receipts"] = {"QB::hash": {"state": "added"}}
    result = reseed.results(plugin, TASK_ID)
    assert result["breakdown"] == [{"state": "added", "reason": "下载器已添加", "tier": "", "count": 1}]
    assert result["items"][0]["retry_tier"] == ""
    assert result["items"][0]["reason_label"] == "下载器已添加"


def test_results_route_forwards_new_filters_and_keeps_the_old_reason():
    plugin, _, _ = result_store([failed(days=3)])
    result = controller.results(plugin, TASK_ID, 0, 15, "failed", "all", reason="站点返回网页，3 天后可重试",
                                reason_label="站点返回网页", retry_tier="3 天后")
    assert result.total == 1
    assert result.items[0].reason_label == "站点返回网页"
    assert result.items[0].retry_tier == "3 天后"


@pytest.mark.parametrize("field", ["reason_label", "retry_tier"])
def test_new_filter_length_is_bounded(field):
    with pytest.raises(ValueError, match="筛选条件无效"):
        reseed.results(SimpleNamespace(), TASK_ID, **{field: "x" * 501})


def test_new_fields_have_compatible_empty_defaults():
    row = ResultItem(state="pending", message="旧记录")
    assert row.reason_label == row.retry_tier == ""
    page = ResultPage(task_id=TASK_ID)
    assert page.breakdown == []
    assert page.reason_counts == page.site_counts == page.state_counts == {}
