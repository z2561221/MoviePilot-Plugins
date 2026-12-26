"""3.1.0 观察决策、真实趋势和发现投影的后端回归。"""

import datetime
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.plugins.doubancenter import DoubanCenter
from app.plugins.doubancenter.adapter import subscription_query
from app.plugins.doubancenter.controller.security import require_admin
from app.plugins.doubancenter.service import dashboard, dashboard_folio, dashboard_rank_history
from app.plugins.doubancenter.service import observation, observation_decision, rank_pipeline, rank_snapshot, status_radar
from app.plugins.doubancenter.storage import records as storage
from app.sdk.security import verify_token


@pytest.fixture
def backend(monkeypatch):
    """用真实插件入口和内存存储隔离所有业务写入。"""
    monkeypatch.setattr(DoubanCenter.__mro__[1], "__init__", lambda self: None)
    plugin = DoubanCenter()
    state, writes, configs = {}, [], []

    def read(key, plugin_id=""):
        """模拟宿主按实例读取持久化副本。"""
        return deepcopy(state.get((plugin_id, key) if plugin_id else key))

    def save(key, value):
        """记录写入并避免引用共享掩盖修改。"""
        writes.append(key)
        state[key] = deepcopy(value)

    plugin.get_data, plugin.save_data = read, save
    plugin.update_config = lambda config: configs.append(deepcopy(config))
    active = Mock(return_value=set())
    monkeypatch.setattr(subscription_query, "list_active_identities", active)
    return SimpleNamespace(plugin=plugin, state=state, writes=writes, configs=configs, active=active)


def _client(backend, admin=True):
    """挂载真实路由与权限依赖，读取操作和管理操作共用入口。"""
    app = FastAPI()

    def identity():
        """只替换登录身份，保留真实管理员判断。"""
        if admin is None:
            raise HTTPException(401, "Not authenticated")
        return SimpleNamespace(super_user=admin)

    app.dependency_overrides[verify_token] = identity
    for route in backend.plugin.get_api():
        app.add_api_route(**{key: value for key, value in route.items() if key != "auth"})
    return TestClient(app)


def _seed_observation(backend, **updates):
    """建立可观察的跨来源条目和同名但不同榜单的对照日志。"""
    item = {"unique": "u1", "title": "测试剧", "year": "2026", "observing": True,
            "rank_key": "coming", "media_type": "tv", "first_seen": "2026-12-01 00:00:00",
            "media_source": "douban", "media_id": "99", "season": 2, "link": "https://example.test/99",
            **updates}
    storage.save_rank_history(backend.plugin, "coming", [item])
    backend.state["anti_cheat_logs"] = [
        {"reason": "开始观察", "unique": "u1", "rank_key": "coming", "title": "测试剧"},
        {"reason": "继续观察", "title": "测试剧"},
        {"reason": "开始观察", "unique": "u1", "rank_key": "other", "title": "测试剧"},
        {"reason": "开始观察", "unique": "u2", "rank_key": "coming", "title": "测试剧"},
        {"reason": "黑名拦截", "title": "测试剧"},
    ]
    backend.writes.clear()
    return item


def test_snapshot_tracks_distinct_refreshes_and_preserves_observation_baseline():
    """相同批次不重复计轮，名次与零想看基线跨刷新保留。"""
    entry = rank_snapshot._snapshot_entry("coming", {"name": "待播"},
        {"title": "测试剧", "wish_count": 0}, 9, "t1", infer_media_type=lambda *_: "tv")
    assert entry["seen_count"] == 1
    existing = {**entry, "observing": True, "first_seen": "start"}
    merged = rank_snapshot._merge_existing(existing, {**entry, "rank_order": 7, "rank_refreshed_at": "t2", "wish_count": 20}, "coming")
    assert {key: merged[key] for key in ("seen_count", "first_rank_order", "prev_rank_order", "first_wish_count", "first_seen")} == {
        "seen_count": 2, "first_rank_order": 10, "prev_rank_order": 10, "first_wish_count": 0, "first_seen": "start"}
    assert existing == {**entry, "observing": True, "first_seen": "start"}
    same = rank_snapshot._merge_existing(merged, {**entry, "rank_order": 7, "rank_refreshed_at": "t2"}, "coming")
    assert same["seen_count"] == 2 and same["prev_rank_order"] == 10 and same["first_wish_count"] == 0
    third = rank_snapshot._merge_existing(same, {**entry, "rank_order": 8, "rank_refreshed_at": "t3"}, "coming")
    assert third["seen_count"] == 3 and third["first_rank_order"] == 10 and third["prev_rank_order"] == 7
    assert rank_snapshot._merge_existing(third, {"rank_refreshed_at": ""}, "coming")["seen_count"] == 3
    assert rank_snapshot._merge_existing({}, {"rank_refreshed_at": "new"}, "other")["seen_count"] == 2


@pytest.mark.parametrize("fields,delta,wish_delta,label", [
    ({"first_rank_order": 10, "rank_order": 4, "seen_count": 2}, 6, None, "名次上升 6 位"),
    ({"first_rank_order": 4, "rank_order": 10, "seen_count": 3}, -6, None, "名次下降 6 位"),
    ({"first_rank_order": 4, "rank_order": 4, "seen_count": 2}, 0, None, "连续在榜 2 轮"),
    ({"first_rank_order": 4, "rank_order": 4, "seen_count": 1}, None, None, ""),
    ({"rank_order": 4}, None, None, ""),
    ({"rank_order": "2", "seen_count": "3"}, None, None, "连续在榜 3 轮"),
    ({"first_wish_count": 0, "wish_count": 120}, None, 120, "想看 +120"),
    ({"first_wish_count": 120, "wish_count": 100, "seen_count": 2}, None, -20, "连续在榜 2 轮"),
    ({"first_wish_count": "0", "wish_count": 120}, None, None, ""),
    ({"first_wish_count": False, "wish_count": 120}, None, None, ""),
    ({"first_rank_order": 9, "rank_order": 2, "first_wish_count": 0, "wish_count": 120}, 7, 120, "名次上升 7 位"),
])
def test_pending_trends_are_factual_read_only_projections(backend, fields, delta, wish_delta, label):
    """真实字段决定趋势，旧记录不补造首榜数据且读取不写盘。"""
    item = _seed_observation(backend, **fields)
    before = deepcopy(backend.state)
    checker, archive = Mock(side_effect=AssertionError("只读查询不得识别或归档")), Mock()
    backend.plugin._observe_days = 7
    result = observation.pending_observations(backend.plugin, ranks=[{"key": "coming"}],
        rank_history_reader=lambda *_: [item], item_existing_subscription_checker=lambda _: False,
        observed_subscription_exists_checker=checker, archive_record_callback=archive,
        now=datetime.datetime(2026, 12, 3), read_only=True)
    pending = result["data"][0]
    assert (pending["rank_delta"], pending["wish_delta"], pending["trend_label"]) == (delta, wish_delta, label)
    assert pending["rank_order"] == (int(fields["rank_order"]) if fields.get("rank_order") else None)
    assert pending["seen_count"] == (int(fields["seen_count"]) if fields.get("seen_count") else None)
    assert pending["progress_ratio"] == 0.2857
    assert "rank_delta" not in item and backend.state == before and backend.writes == []
    checker.assert_not_called()
    archive.assert_not_called()


@pytest.mark.parametrize("invalid", [None, "", "bad", 0, -1, 1.5, True, "2.5"])
def test_invalid_trend_numbers_degrade_to_unknown(invalid):
    """非法名次与轮次不截断、不伪装为零变化。"""
    from app.plugins.doubancenter.service.observation_query import _trend_fields
    result = _trend_fields({"rank_order": invalid, "first_rank_order": 3, "seen_count": invalid}, "coming", 3, 0)
    assert result == {"rank_order": None, "rank_delta": None, "wish_delta": None, "seen_count": None,
                      "progress_ratio": 0.0, "trend_label": ""}
    assert _trend_fields({"wish_count": 100, "first_wish_count": 10}, "movie_weekly", 9, 7)["wish_delta"] is None
    assert _trend_fields({}, "coming", 9, 7)["progress_ratio"] == 1.0


@pytest.mark.parametrize("status", ["success", "existing", "failed"])
def test_promote_http_settles_only_confirmed_subscription(backend, monkeypatch, status):
    """提前订阅复用完整身份，成功清日志，失败保持观察与日志原样。"""
    _seed_observation(backend, tmdb_id=12, bangumi_id=34)
    before = deepcopy(backend.state)
    callback = Mock(return_value={"status": status, "message": "订阅服务返回"})
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", callback)
    with _client(backend) as client:
        response = client.post("/promote_observation", params={"unique": "u1"})
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is (status != "failed")
    callback.assert_called_once_with(backend.plugin, tmdb_id=12, media_type="tv", title="测试剧", year="2026",
        bangumi_id=34, media_source="douban", media_id="99", rank_key="coming",
        rank_name=next(rank["name"] for rank in rank_pipeline.get_rank_definitions(backend.plugin) if rank["key"] == "coming"),
        source_link="https://example.test/99", season=2, with_result=True)
    if status == "failed":
        assert body["message"] == "订阅服务返回" and backend.state == before and backend.writes == []
        return
    saved = storage.read_rank_history(backend.plugin, "coming")[0]
    assert saved["observing"] is False and body["data"]["status"] == status
    if status == "success":
        assert saved["subscribed"] is True and saved["subscribed_at"]
        assert body["message"] == "已提前订阅并移出待定列表"
    else:
        assert saved["existing"] is True and saved["existing_reason"] == "subscribe" and saved["existing_at"]
        assert body["message"] == "订阅已存在，已移出待定列表"
    assert backend.state["anti_cheat_logs"] == before["anti_cheat_logs"][2:]


def test_promote_rereads_history_after_callback_and_validates_identity(backend):
    """订阅回调新增的字段保留，缺失或错误标识不会提交订阅。"""
    _seed_observation(backend)

    def subscribe(plugin, **kwargs):
        """模拟订阅服务在同一历史里补充真实媒体信息。"""
        history = storage.read_rank_history(plugin, "coming")
        history[0]["callback_fact"] = "preserved"
        storage.save_rank_history(plugin, "coming", history)
        return {"status": "success"}

    options = dict(ranks=[{"key": "coming"}], rank_history_reader=storage.read_rank_history, subscribe_callback=Mock(side_effect=subscribe))
    assert observation_decision.promote_observation(backend.plugin, **options)["message"] == "缺少待定条目标识"
    assert observation_decision.promote_observation(backend.plugin, unique="missing", **options)["message"] == "未找到待定条目"
    options["subscribe_callback"].assert_not_called()
    assert observation_decision.promote_observation(backend.plugin, unique="u1", **options)["success"] is True
    assert storage.read_rank_history(backend.plugin, "coming")[0]["callback_fact"] == "preserved"


@pytest.mark.parametrize("path", ["/promote_observation", "/blacklist_observation"])
@pytest.mark.parametrize("admin,code", [(False, 403), (None, 401)])
def test_observation_decisions_require_admin_before_side_effects(backend, monkeypatch, path, admin, code):
    """普通用户和未登录请求均在写入或订阅之前被拒绝。"""
    _seed_observation(backend)
    before = deepcopy(backend.state)
    callback = Mock()
    monkeypatch.setattr(dashboard, "api_subscribe_from_rank", callback)
    route = next(route for route in backend.plugin.get_api() if route["path"] == path)
    assert route["methods"] == ["POST"]
    assert any(dependency.dependency is require_admin for dependency in route["dependencies"])
    with _client(backend, admin) as client:
        response = client.post(path, params={"unique": "u1", "keyword": "拦截词"})
    assert response.status_code == code and backend.state == before
    assert backend.writes == [] and backend.configs == [] and backend.plugin._blacklist_keywords == ""
    callback.assert_not_called()


def test_blacklist_http_persists_sanitizes_archives_and_cleans_logs(backend):
    """加黑名按整行去重，保留完整配置并归档观察项与拦截事实。"""
    _seed_observation(backend)
    backend.plugin._blacklist_keywords = "Existing"
    backend.plugin._folio_user = "preserve-config"
    with _client(backend) as client:
        result = client.post("/blacklist_observation", params={"unique": "u1", "rank_key": "coming", "keyword": "  Alpha\r\nBeta  "}).json()
        duplicate = client.post("/blacklist_observation", params={"keyword": "alpha  beta"}).json()
    assert result["success"] is True and result["data"]["keyword"] == "Alpha  Beta"
    assert duplicate["success"] is True and backend.plugin._blacklist_keywords == "Existing\nAlpha  Beta"
    assert len(backend.configs) == 1 and backend.configs[0]["folio_user"] == "preserve-config"
    assert backend.configs[0]["blacklist_keywords"] == backend.plugin._blacklist_keywords
    saved = storage.read_rank_history(backend.plugin, "coming")[0]
    assert saved["observing"] is False and saved["observe_deleted"] is True
    assert saved["observe_deleted_reason"] == "黑名拦截" and saved["observe_deleted_at"]
    archive = next(record for record in backend.state["archive_records"] if record["id"] == result["data"]["archive_id"])
    assert archive["source"] == "observation" and archive["record"]["unique"] == "u1"
    logs = backend.state["anti_cheat_logs"]
    assert len(logs) == 4 and logs[-1]["reason"] == "黑名拦截"
    assert logs[-1]["detail"] == "手动加黑名：Alpha  Beta"
    assert logs[-1]["unique"] == "u1" and logs[-1]["rank_key"] == "coming"


def test_blacklist_handles_title_fallback_and_minimal_plugins():
    """仅标题或最小插件仍可维护关键词，不访问不存在的存储。"""
    options = dict(ranks=[], rank_history_reader=Mock(return_value=[]), archive_record_callback=Mock())
    plugin = SimpleNamespace()
    assert observation_decision.blacklist_observation(plugin, keyword=" ", **options)["message"] == "缺少黑名单关键词"
    assert observation_decision.blacklist_observation(plugin, keyword="a" * 201, **options)["message"] == "黑名单关键词过长"
    assert observation_decision.blacklist_observation(plugin, title="Title", **options)["keyword"] == "Title"
    plugin.update_config, plugin.get_config = Mock(), Mock(return_value={"keep": True})
    observation_decision.blacklist_observation(plugin, keyword="Other", unique="missing", **options)
    plugin.update_config.assert_called_once_with({"keep": True, "blacklist_keywords": "Title\nOther"})
    options["archive_record_callback"].assert_not_called()


@pytest.mark.parametrize("item,expected", [
    ({"existing": True, "existing_reason": "library", "subscribed": True, "observing": True}, "subscribed"),
    ({"media_type": "movie", "tmdbid": 12, "subscribed": True}, "in_library"),
    ({"tmdbid": 11, "subscribed": True, "observing": True}, "watched"),
    ({"existing": True, "existing_reason": "subscribe", "observing": True}, "subscribed"),
    ({"subscribed_at": "now", "observing": True}, "subscribed"),
    ({"observing": True}, "observing"),
    ({"observing": True, "observe_deleted": True}, "new"),
    ({"existing": True, "existing_reason": ""}, "new"),
    ({}, "new"),
])
def test_radar_priority_and_zero_mutation(item, expected):
    """状态优先级由真实事实决定，响应富化不修改历史或上下文。"""
    context = {"watched_keys": {("unknown", "themoviedb", "11")}, "subscribed_keys": set(),
               "library_lookup": lambda source, mid, *args: mid == "12"}
    before, context_before = deepcopy(item), deepcopy(context)
    annotated = status_radar.annotate_rank_item(item, context)
    assert annotated["radar_status"] == expected and annotated is not item
    assert item == before and context == context_before
    assert set(("is_observing", "in_library", "is_watched", "is_subscribed")) <= annotated.keys()


def test_radar_context_merges_local_batch_and_legacy_folio_evidence(backend):
    """不同来源身份和档案标题可匹配，失败订阅、不同年份或类型不误报。"""
    backend.state["subscribe_records"] = [{"bangumi_id": 22}, {"tmdb_id": 33, "status": "failed"},
        {"title": " Titled  Work ", "media_type": "tv", "year": 2026}]
    backend.active.return_value = {("tv", "vendor.one", "77")}
    backend.state[("DoubanCenter", "folio_data")] = {
        "one": {"subject_id": "44", "library_poster": "poster"},
        "two": {"subject_name": " Legacy  Title "},
        "three": {"origin": {"tmdb_id": 55, "mediaserver": {"server": "Emby"}}},
        "four": {"title": "哈利·波特与魔法石", "media_type": "movie", "library_poster": "poster"},
    }
    before = deepcopy(backend.state)
    context = status_radar.build_radar_context(backend.plugin)
    for item, status in [({"bangumiid": 22}, "subscribed"), ({"tmdbid": 33}, "new"),
            ({"media_source": "vendor.one", "media_id": "77", "type": "tv"}, "subscribed"),
            ({"media_source": "vendor.one", "media_id": "77", "type": "movie"}, "new"),
            ({"douban_id": 44}, "watched"), ({"tmdb_id": 55}, "watched"),
            ({"title": "legacy title", "year": "2026"}, "watched"),
            ({"title": "titled work", "media_type": "电视剧", "year": "2026"}, "subscribed"),
            ({"title": "titled work", "media_type": "movie", "year": "2026"}, "new"),
            ({"title": "titled work", "media_type": "tv", "year": "2025"}, "new"),
            ({"title": "哈利·波特与魔法石", "media_type": "tv"}, "new"),
            ({"title": "哈利·波特与魔法石", "media_type": "movie"}, "watched")]:
        assert status_radar.annotate_rank_item(item, context)["radar_status"] == status
    backend.active.assert_called_once_with()
    assert backend.state == before and backend.writes == []


def test_rank_library_uses_host_type_and_season_only_once_per_response(backend, monkeypatch):
    """同名电影有档案、剧集已订阅。榜单刷新后以 MP 当前库状态为准。"""
    title = "哈利·波特与魔法石"
    backend.state["folio_data"] = {"movie": {
        "subject_name": title, "type": "电影", "subject_id": "1295038",
        "origin": {"type": "movie", "tmdb_id": 671, "mediaserver": {"server": "Emby"}},
    }}
    tv = {"title": title, "year": "2026", "media_source": "themoviedb", "media_id": "224377",
          "douban_id": "36343738", "existing": True, "existing_reason": "subscribe"}
    movie = {"title": title, "year": "2001", "media_type": "movie", "tmdbid": 671}
    backend.plugin._dashboard_rank_keys = ["coming", "tv_global", "movie_weekly"]
    for key, row in zip(backend.plugin._dashboard_rank_keys, [tv, dict(tv, media_type="tv"), movie]):
        storage.save_rank_history(backend.plugin, key, [row])
    backend.writes.clear()
    library = Mock()
    library.exists.side_effect = lambda **query: query["mtype"] == "电影"
    monkeypatch.setattr(status_radar, "MediaServerOper", lambda: library)
    with _client(backend) as client:
        ranks = client.get("/rank_history").json()["data"]
        show = ranks["coming"][0]
        assert show["radar_status"] == "subscribed" and not show["in_library"] and not show["is_watched"]
        assert ranks["movie_weekly"][0]["radar_status"] == "in_library"
        assert library.exists.call_count == 2
        assert library.exists.call_args_list[0].kwargs == {
            "mtype": "电视剧", "media_source": "themoviedb", "media_id": "224377",
            "title": title, "year": "2026", "season": None,
        }
        library.exists.side_effect = lambda **query: query["mtype"] == "电视剧"
        refreshed = client.get("/rank_history").json()["data"]
        assert refreshed["coming"][0]["radar_status"] == "in_library"
        assert refreshed["movie_weekly"][0]["radar_status"] == "watched"
    assert backend.writes == []


def test_library_lookup_separates_same_id_and_specials_and_handles_failure(backend, monkeypatch):
    library = Mock()
    library.exists.side_effect = [True, False, RuntimeError("unavailable")]
    monkeypatch.setattr(status_radar, "MediaServerOper", lambda: library)
    backend.state["folio_data"] = {"film": {"type": "电影", "tmdbid": 123, "library_poster": "poster"}}
    context = status_radar.build_radar_context(backend.plugin)
    item = {"tmdb_id": "123", "media_type": "tv", "title": "同名"}
    for season, expected in [(0, "in_library"), (1, "new"), (2, "new")]:
        row = status_radar.annotate_rank_item(dict(item, season=season), context)
        assert row["radar_status"] == expected and not row["is_watched"]
    for row in [{"title": "同名", "type": "电影"}, {"title": "同名", "year": 2026, "tmdbid": 99}]:
        assert not status_radar.annotate_rank_item(row, context)["in_library"]
    assert [call.kwargs["season"] for call in library.exists.call_args_list] == [0, 1, 2]


def test_subscription_batch_query_is_bounded_normalized_and_safe(monkeypatch):
    """订阅批量查询只读一页，SDK 缺失或故障时降级为空。"""
    query = Mock(return_value=SimpleNamespace(items=[{"tmdb_id": 1, "type": "电影"}, SimpleNamespace(bangumi_id=2, type="tv"),
        {"douban_id": 3}, {"media_source": "vendor.one", "media_id": "4"}, {}]))
    monkeypatch.setattr(subscription_query, "_sdk_queries", lambda: SimpleNamespace(list_subscriptions=query))
    assert subscription_query.list_active_identities() == {
        ("movie", "themoviedb", "1"), ("tv", "bangumi", "2"), ("unknown", "douban", "3"), ("unknown", "vendor.one", "4"),
    }
    query.assert_called_once_with(page={"page": 1, "count": 500})
    query.side_effect = RuntimeError("host unavailable")
    assert subscription_query.list_active_identities(30) == set()
    monkeypatch.setattr(subscription_query, "_sdk_queries", lambda: None)
    assert subscription_query.list_active_identities() == set()


def test_rank_history_http_discovery_expands_in_definition_order(backend, monkeypatch):
    """发现大厅覆盖启用、首页及有历史榜单，首页仍取原来的五条。"""
    definitions = [{"key": key} for key in ("enabled", "dashboard", "history", "empty")]
    monkeypatch.setattr(rank_pipeline, "get_rank_definitions", lambda _: definitions)
    monkeypatch.setattr(dashboard_rank_history, "get_rank_definitions", lambda _: definitions)
    backend.plugin._rank_configs = {"enabled": {"enabled": True}}
    backend.plugin._dashboard_rank_keys = ["dashboard"]
    for key in ("dashboard", "history"):
        storage.save_rank_history(backend.plugin, key, [{"title": f"{key}-{index}", "rank_index": index,
            "rank_refreshed_at": "now", "observing": index == 0} for index in range(40)])
    backend.writes.clear()
    before = deepcopy(backend.state)
    with _client(backend) as client:
        default = client.get("/rank_history").json()["data"]
        discovery = client.get("/rank_history", params={"scope": "discovery", "limit": 30}).json()["data"]
        implicit = client.get("/rank_history", params={"scope": "discovery"}).json()["data"]
        clamped = client.get("/rank_history", params={"scope": "discovery", "limit": -5}).json()["data"]
    assert list(default) == ["dashboard"] and len(default["dashboard"]) == 5
    assert [item["title"] for item in default["dashboard"]] == [f"dashboard-{index}" for index in range(5)]
    assert list(discovery) == ["enabled", "dashboard", "history"] and discovery["enabled"] == []
    assert len(discovery["history"]) == 30 and len(implicit["history"]) == 30 and len(clamped["history"]) == 1
    assert discovery["history"][0]["radar_status"] == "observing"
    assert backend.state == before and backend.writes == []


@pytest.mark.parametrize("explicit,expected", [(None, 30), (5, 5), (0, 1), (-1, 1), (99, 50)])
def test_discovery_builder_limit_defaults_and_bounds(explicit, expected):
    """直接服务调用与 HTTP 一样区分发现默认数量和显式数量。"""
    reader = Mock(return_value=[])
    kwargs = {} if explicit is None else {"limit": explicit}
    dashboard_rank_history.build_rank_history_response(SimpleNamespace(), reader, scope="discovery",
        rank_keys=["one", "one"], radar_context={}, **kwargs)
    assert all(call.args[2] == expected for call in reader.call_args_list)


def test_folio_http_all_months_only_projects_recent_three(backend, monkeypatch):
    """历史月份全部返回，只有最近三个月进入媒体库补图。"""
    data = {str(month): {"timestamp": f"2026-{month:02d}-01 00:00:00", "subject_name": f"作品{month}",
                       "subject_id": str(month)} for month in range(1, 7)}
    backend.state["folio_data"] = data
    projected = []

    def project(plugin, records):
        """记录补图范围，并仅给返回副本添加模拟海报。"""
        projected.append(deepcopy(records))
        return {key: {**record, "library_poster": "projected"} for key, record in records.items()}

    monkeypatch.setattr(dashboard_folio.folio_library, "project_posters", project)
    with _client(backend) as client:
        default = client.get("/folio_data").json()["data"]
        all_months = client.get("/folio_data", params={"all_months": True}).json()["data"]
        raw = client.get("/folio_data", params={"raw": True, "all_months": True}).json()["data"]
    assert len(default) == 3 and len(all_months) == 6 and raw == data
    assert len(projected) == 2
    assert all({record["subject_id"] for record in batch.values()} == {"4", "5", "6"} for batch in projected)
    assert sum(record.get("library_poster") == "projected" for record in all_months.values()) == 3
    assert backend.state["folio_data"] == data and backend.writes == []
