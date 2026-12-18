"""保护拆分后的观察闭包、原门面依赖替换与纯候选筛选行为。"""

from types import SimpleNamespace

from app.plugins.doubancenter.model import bangumi_match
from app.plugins.doubancenter.service import observation, rank_media


def test_archived_completion_stays_suppressed_after_log_split():
    """归档标题经生成器投影后仍能阻止已完成日志再次出现。"""
    item = {
        "title": "已归档作品", "first_seen": "2026-12-01 00:00:00",
        "subscribed": True, "subscribed_at": "2026-12-02 00:00:00",
    }
    logs, changed = observation.append_observation_completion_logs(
        [], ranks=[{"key": "tv", "history": [item]}],
        archived_completion_titles={"已归档作品"},
    )
    assert logs == []
    assert changed is False


def test_log_projection_keeps_latest_per_group_and_original_order(monkeypatch):
    """排序闭包沿用原门面的时间读取能力，分类截断后保留输入顺序。"""
    calls = []

    def record_time(record):
        """为测试记录提供可核验的排序顺序。"""
        calls.append(record["title"])
        return record["position"]

    monkeypatch.setattr(observation.archive_service, "detail_record_time", record_time)
    logs = [
        {"title": "旧黑名", "reason": observation.BLACKLIST_REASON, "position": 1},
        {"title": "新观察", "reason": observation.OBSERVE_START_REASON, "position": 4},
        {"title": "新黑名", "reason": observation.BLACKLIST_REASON, "position": 3},
        {"title": "旧观察", "reason": observation.OBSERVE_WAIT_REASON, "position": 2},
    ]
    result = observation._limit_anti_cheat_logs_for_display(logs, 1)
    assert [item["title"] for item in result] == ["新观察", "新黑名"]
    assert sorted(calls) == sorted(item["title"] for item in logs)
    assert len(logs) == 4


def test_bangumi_facade_uses_current_subject_fetcher(monkeypatch):
    """迁移后仍读取原门面当前替换的 subject 查询能力。"""
    calls = []
    subject = {"id": 42, "name": "Original", "name_cn": "中文作品"}
    monkeypatch.setattr(rank_media, "_fetch_bangumi_subject",
                        lambda plugin, value: calls.append(value) or subject)
    monkeypatch.setattr(
        rank_media.bangumi_tmdb_service, "recognize_bangumi_tmdb",
        lambda *args, **kwargs: {"mediainfo": None, "subject": None},
    )
    entry = {}
    assert rank_media._apply_bangumi_recognition(
        SimpleNamespace(chain=object()), {"title": "原作品", "bangumi_id": 42}, entry,
    ) is None
    assert calls == ["42"]
    assert entry["title"] == "中文作品"


def test_tmdb_search_rejects_ambiguous_year_and_prefers_exact_title():
    """纯筛选仍拒绝同年歧义，精确标题优先于年份。"""
    first = {"id": 1, "title": "Other", "year": "2026"}
    second = {"id": 2, "title": "Target", "year": "2026"}
    assert bangumi_match._select_tmdb_search_media([first, second], "Missing", "2026") is None
    assert bangumi_match._select_tmdb_search_media((2, [first, second]), "Target", "2026") is second
