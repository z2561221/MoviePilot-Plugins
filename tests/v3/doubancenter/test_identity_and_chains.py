"""豆瓣中心 V3 媒体身份与链参数测试。"""

import threading
from types import SimpleNamespace

from app.schemas.types import MediaSource, MediaType

from app.plugins.doubancenter.model.identity import identity_from_media, legacy_identity, recognize_media
from app.plugins.doubancenter.service import dashboard_rank_subscription, rank_media, subscription


class CaptureMediaChain:
    """记录 V3 媒体链调用参数。"""

    def __init__(self):
        self.kwargs = None

    def recognize_media(self, **kwargs):
        """保存调用参数并返回占位对象。"""
        self.kwargs = kwargs
        return SimpleNamespace(media_source=kwargs.get("media_source"), media_id=kwargs.get("media_id"))


def test_legacy_identity_normalizes_builtin_dynamic_and_invalid_pairs():
    """统一身份优先并支持动态来源，半对和零值必须无效。"""
    assert legacy_identity(tmdb_id=123) == (MediaSource.TMDB, "123")
    assert legacy_identity(media_source="acme.video", media_id="x-9") == (MediaSource("acme.video"), "x-9")
    assert legacy_identity(media_source="douban", media_id="0") == (None, None)
    assert legacy_identity(media_source="douban", media_id=None, tmdb_id=123) == (None, None)


def test_identity_from_media_preserves_dynamic_source():
    """媒体对象中的动态来源身份保持原样。"""
    source, media_id = identity_from_media({"media_source": "vendor_1", "media_id": 88})
    assert source == MediaSource("vendor_1")
    assert media_id == "88"


def test_recognize_media_calls_only_v3_identity_parameters():
    """通用媒体链仅接收 V3 来源与 ID 参数。"""
    chain = CaptureMediaChain()
    recognize_media(chain, meta="meta", mtype="movie", tmdb_id=321)
    assert chain.kwargs["media_source"] == MediaSource.TMDB
    assert chain.kwargs["media_id"] == "321"
    assert "tmdbid" not in chain.kwargs
    assert "doubanid" not in chain.kwargs
    assert "bangumiid" not in chain.kwargs


def test_silent_subscription_calls_v3_subscribe_chain_contract():
    """手动订阅向订阅链传递不可拆分的媒体身份对。"""
    captured = {}

    class SubscribeChain:
        """记录订阅添加参数。"""

        def add(self, **kwargs):
            """保存参数并返回成功。"""
            captured.update(kwargs)
            return 1, ""

    sid, message = dashboard_rank_subscription.add_silent_subscription(
        SubscribeChain(),
        "测试条目",
        "2026",
        "movie",
        media_source="douban",
        media_id=1295644,
    )
    assert sid == 1
    assert message == ""
    assert captured["media_source"] == MediaSource.Douban
    assert captured["media_id"] == "1295644"
    assert "tmdbid" not in captured
    assert "doubanid" not in captured
    assert "bangumiid" not in captured


def test_completed_subscription_check_uses_v3_history_signature():
    """订阅历史去重按来源、ID、季和剧集组查询。"""
    captured = {}
    media = SimpleNamespace(
        media_source=MediaSource.Bangumi,
        media_id="42",
        episode_group="group-a",
    )
    meta = SimpleNamespace(begin_season=2)

    class SubscribeChain:
        """模拟没有活动订阅。"""

        def exists(self, mediainfo, meta):
            """返回无活动订阅。"""
            return False

    class SubscribeOper:
        """记录完成订阅查询参数。"""

        def exist_history(self, **kwargs):
            """保存参数并返回已存在。"""
            captured.update(kwargs)
            return True

    assert subscription.is_existing_media(
        media,
        meta,
        subscribe_chain_cls=SubscribeChain,
        subscribe_oper_cls=SubscribeOper,
    )
    assert captured == {
        "media_source": MediaSource.Bangumi,
        "media_id": "42",
        "season": 2,
        "episode_group": "group-a",
    }


def test_library_media_check_uses_v3_identity_and_type():
    """媒体库已有条目按规范身份和媒体类型命中。"""
    captured = []
    media = SimpleNamespace(
        title="媒体库电影",
        year="2026",
        type=MediaType.MOVIE,
        media_source=MediaSource.TMDB,
        media_id="789",
        episode_group=None,
    )

    class SubscribeChain:
        """模拟没有活动订阅。"""

        def exists(self, mediainfo, meta):
            """返回没有活动订阅。"""
            return False

    class SubscribeOper:
        """模拟没有订阅历史。"""

        def exists(self, **kwargs):
            """返回没有活动订阅。"""
            return False

        def exist_history(self, **kwargs):
            """返回没有完成订阅历史。"""
            return False

    class MediaServerOper:
        """记录媒体库查询并命中规范身份。"""

        def exists(self, **kwargs):
            """首次身份查询命中，标题回退不应执行。"""
            captured.append(kwargs)
            return object() if kwargs.get("media_id") == "789" else None

    assert subscription.is_existing_media(
        media,
        subscribe_chain_cls=SubscribeChain,
        subscribe_oper_cls=SubscribeOper,
        media_server_oper_cls=MediaServerOper,
    ) is True
    assert captured == [{
        "media_source": MediaSource.TMDB,
        "media_id": "789",
        "mtype": MediaType.MOVIE.value,
        "season": None,
    }]


def test_coming_rejects_movie_identity_before_updating_tv_snapshot():
    """识别类型冲突时不能把同名电影的 ID、海报或年份写入剧集快照。"""
    item = {"title": "哈利·波特与魔法石", "year": "2026"}
    entry = {**item, "media_type": "tv"}

    def recognize(**kwargs):
        assert kwargs["mtype"] == MediaType.TV
        return SimpleNamespace(type=MediaType.MOVIE, tmdb_id=671, year="2001")

    plugin = SimpleNamespace(chain=SimpleNamespace(recognize_media=recognize))
    assert rank_media._apply_display_recognition(plugin, item, entry, "coming", {"key": "coming"}) is None
    assert entry == {**item, "media_type": "tv"}


def test_library_media_check_falls_back_to_title_and_year():
    """媒体库旧记录缺少身份时回退标题、年份和类型查询。"""
    captured = []
    media = SimpleNamespace(
        title="旧媒体库电影",
        year="2025",
        type=MediaType.MOVIE,
        media_source=MediaSource.TMDB,
        media_id="654",
        episode_group=None,
    )

    class MediaServerOper:
        """模拟身份缺失的旧媒体库记录。"""

        def exists(self, **kwargs):
            """身份查询未命中，标题查询命中。"""
            captured.append(kwargs)
            return object() if kwargs.get("title") == "旧媒体库电影" else None

    assert subscription.is_existing_library_media(
        media,
        media_server_oper_cls=MediaServerOper,
    ) is True
    assert captured == [
        {
            "media_source": MediaSource.TMDB,
            "media_id": "654",
            "mtype": MediaType.MOVIE.value,
            "season": None,
        },
        {
            "title": "旧媒体库电影",
            "mtype": MediaType.MOVIE.value,
            "year": "2025",
            "season": None,
        },
    ]


def test_auto_subscription_stops_when_library_media_exists(monkeypatch):
    """媒体库已有媒体时自动订阅不得调用添加接口。"""
    media = SimpleNamespace(
        title="媒体库电视剧",
        year="2026",
        type=MediaType.TV,
        media_source=MediaSource.TMDB,
        media_id="987",
        tmdb_id=987,
        episode_group=None,
        get_poster_image=lambda: "",
    )
    cleaned = []

    class SubscribeChain:
        """模拟没有活动订阅且禁止新增。"""

        def exists(self, mediainfo, meta):
            """返回没有活动订阅。"""
            return False

        def add(self, **kwargs):
            """媒体库命中时不应进入添加。"""
            raise AssertionError("library media must stop before add")

    class SubscribeOper:
        """模拟没有订阅记录。"""

        def exists(self, **kwargs):
            """返回没有活动订阅。"""
            return False

        def exist_history(self, **kwargs):
            """返回没有完成订阅历史。"""
            return False

    class MediaServerOper:
        """模拟媒体库已存在该媒体。"""

        def exists(self, **kwargs):
            """按规范身份返回媒体库条目。"""
            return object() if kwargs.get("media_id") == "987" else None

    monkeypatch.setattr(
        subscription.observation,
        "cleanup_observe_logs",
        lambda *args, **kwargs: cleaned.append(kwargs),
    )
    assert subscription.add_subscription(
        object(),
        media,
        subscribe_chain_cls=SubscribeChain,
        subscribe_oper_cls=SubscribeOper,
        media_server_oper_cls=MediaServerOper,
    ) is False
    assert cleaned == [{"title": "媒体库电视剧"}]


def test_manual_subscription_stops_when_completed_history_exists():
    """手动榜单订阅不能绕过已完成订阅历史再次创建。"""
    media = SimpleNamespace(
        title="测试电影",
        year="2026",
        type=MediaType.MOVIE,
        media_source=MediaSource.TMDB,
        media_id="123",
        tmdb_id=123,
        episode_group=None,
        get_poster_image=lambda: "",
    )

    class MediaChain:
        """返回固定媒体识别结果。"""

        def recognize_media(self, **kwargs):
            """返回测试媒体。"""
            return media

    class SubscribeChain:
        """模拟没有活动订阅的链。"""

        def exists(self, mediainfo, meta):
            """返回没有活动订阅。"""
            return False

        def add(self, **kwargs):
            """不应被重复订阅路径调用。"""
            raise AssertionError("completed subscription must stop before add")

    class SubscribeOper:
        """模拟只有已完成订阅历史。"""

        def exists(self, **kwargs):
            """返回没有活动订阅。"""
            return False

        def exist_history(self, **kwargs):
            """返回已存在的完成历史。"""
            return True

    result = dashboard_rank_subscription.subscribe_from_rank(
        object(),
        123,
        "movie",
        "测试电影",
        "2026",
        media_chain_cls=MediaChain,
        subscribe_chain_cls=SubscribeChain,
        subscribe_oper_cls=SubscribeOper,
    )

    assert result == {"success": False, "message": "已订阅"}


def test_bangumi_fallback_stops_when_completed_history_exists():
    """Bangumi 无 TMDB 识别时同样不能绕过已完成历史。"""
    fetched = False

    class SubscribeChain:
        """模拟没有活动订阅的链。"""

        def add(self, **kwargs):
            """不应被重复订阅路径调用。"""
            raise AssertionError("completed subscription must stop before add")

    class SubscribeOper:
        """模拟只有已完成 Bangumi 订阅历史。"""

        def exists(self, **kwargs):
            """返回没有活动订阅。"""
            return False

        def exist_history(self, **kwargs):
            """返回已存在的完成历史。"""
            return True

    def fetch_subject(*args, **kwargs):
        nonlocal fetched
        fetched = True
        return {"name_cn": "测试动画", "date": "2026-01-01"}

    result = dashboard_rank_subscription.subscribe_from_bangumi_subject(
        object(),
        SubscribeChain(),
        MediaType.TV,
        "测试动画",
        "2026",
        42,
        bangumi_subject_fetcher=fetch_subject,
        bangumi_subject_title=lambda subject, fallback="": subject["name_cn"],
        bangumi_subject_year=lambda subject, fallback="": subject["date"][:4],
        subscribe_oper_cls=SubscribeOper,
    )

    assert result == {"success": False, "message": "已订阅"}
    assert fetched is False


def test_concurrent_auto_subscriptions_create_one_subscription():
    """并发自动任务对同一媒体只允许一个订阅创建调用。"""
    media = SimpleNamespace(
        title="并发电影",
        year="2026",
        type=MediaType.MOVIE,
        media_source=MediaSource.TMDB,
        media_id="456",
        tmdb_id=456,
        episode_group=None,
        get_poster_image=lambda: "",
    )
    state = {"active": False, "add_calls": 0}
    state_lock = threading.Lock()
    plugin_data = {}
    plugin = SimpleNamespace(
        get_data=lambda key: plugin_data.get(key),
        save_data=lambda key, value: plugin_data.__setitem__(key, value),
    )

    class SubscribeChain:
        """模拟共享订阅表状态。"""

        def exists(self, mediainfo, meta):
            """读取当前活动订阅状态。"""
            with state_lock:
                return state["active"]

        def add(self, **kwargs):
            """记录创建调用并写入共享状态。"""
            with state_lock:
                state["add_calls"] += 1
                state["active"] = True
            return 1, ""

    class SubscribeOper:
        """模拟没有完成历史的操作类。"""

        def exists(self, **kwargs):
            """活动状态由 SubscribeChain 负责。"""
            return False

        def exist_history(self, **kwargs):
            """没有已完成订阅历史。"""
            return False

    barrier = threading.Barrier(2)

    def run():
        barrier.wait()
        return subscription.add_subscription(
            plugin,
            media,
            subscribe_chain_cls=SubscribeChain,
            subscribe_oper_cls=SubscribeOper,
        )

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert state["add_calls"] == 1


def test_auto_subscription_forwards_season_and_keeps_bangumi_record_title():
    """自动订阅复用 TMDB 身份和季号，历史保留 BGM 来源标题。"""
    captured = {}
    saved = {}
    source_title = "Re:ゼロから始める異世界生活 4th season 奪還編"
    media = SimpleNamespace(
        title="Re：从零开始的异世界生活",
        year="2016",
        type=MediaType.TV,
        media_source=MediaSource.TMDB,
        media_id="65942",
        tmdb_id=65942,
        episode_group=None,
        get_poster_image=lambda: "poster.jpg",
    )
    meta = SimpleNamespace(begin_season=4, org_string=source_title)
    plugin = SimpleNamespace(
        get_data=lambda key: saved.get(key),
        save_data=lambda key, value: saved.update({key: value}),
    )

    class SubscribeChain:
        """记录自动订阅参数。"""

        def exists(self, mediainfo, meta):
            """模拟没有活动订阅。"""
            return False

        def add(self, **kwargs):
            """保存订阅参数并返回成功。"""
            captured.update(kwargs)
            return 1, ""

    class SubscribeOper:
        """模拟没有已完成订阅。"""

        def exists(self, **kwargs):
            """返回完整的活动订阅空结果。"""
            return False

        def exist_history(self, **kwargs):
            """返回没有完成历史。"""
            return False

    assert subscription.add_subscription(
        plugin,
        media,
        meta=meta,
        rank_key="bangumi",
        rank_name="BangumiTV",
        record_title=source_title,
        subscribe_chain_cls=SubscribeChain,
        subscribe_oper_cls=SubscribeOper,
    )
    assert captured["media_source"] == MediaSource.TMDB
    assert captured["media_id"] == "65942"
    assert captured["season"] == 4
    assert saved["subscribe_records"][0]["title"] == source_title
    assert saved["subscribe_records"][0]["season"] == 4
