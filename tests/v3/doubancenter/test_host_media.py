"""隔离验证宿主适配门面的透传与运行状态发布合同。"""

from importlib import import_module
from threading import Event
from types import SimpleNamespace

import pytest

from app.plugins.doubancenter.adapter import host_media
from app.plugins.doubancenter.model.runtime import RuntimeState, publish_cache


@pytest.mark.parametrize("adapter, module, symbol, method", [
    (host_media.MediaChain, "app.chain.media", "MediaChain", "recognize_media"),
    (host_media.MediaChain, "app.chain.media", "MediaChain", "recognize_by_meta"),
    (host_media.MediaChain, "app.chain.media", "MediaChain", "convert_media_identity"),
    (host_media.MediaChain, "app.chain.media", "MediaChain", "search_medias"),
    (host_media.MediaChain, "app.chain.media", "MediaChain", "douban_info"),
    (host_media.SubscribeChain, "app.chain.subscribe", "SubscribeChain", "exists"),
    (host_media.SubscribeChain, "app.chain.subscribe", "SubscribeChain", "add"),
    (host_media.MediaServerChain, "app.chain.mediaserver", "MediaServerChain", "iteminfo"),
    (host_media.MediaServerOper, "app.db.oper.mediaserver", "MediaServerOper", "exists"),
    (host_media.MediaServerHelper, "app.sdk.services", "MediaServerHelper", "get_services"),
])
@pytest.mark.parametrize("fails", (False, True))
def test_host_calls_preserve_arguments_results_and_exceptions(monkeypatch, adapter, module, symbol, method, fails):
    """宿主依赖在调用时注入，原始参数、结果对象与异常均不改变。"""
    received, result = [], object()
    error = OSError("isolated host failure")

    def call(**kwargs):
        received.append(kwargs)
        if fails:
            raise error
        return result

    monkeypatch.setattr(import_module(module), symbol, lambda: SimpleNamespace(**{method: call}))
    wrapped = adapter()
    kwargs = {
        "recognize_media": {"media_source": "douban", "media_id": "123", "season": 2},
        "recognize_by_meta": {"meta": object()},
        "convert_media_identity": {"media_source": "douban", "media_id": "123", "target_source": "themoviedb"},
        "search_medias": {"meta": object(), "media_source": "douban"},
        "douban_info": {"doubanid": "123", "mtype": "tv"},
        "exists": {"mediainfo": object(), "meta": object()} if symbol == "SubscribeChain" else {"media_source": "douban", "media_id": "123", "season": 2},
        "add": {"title": "隔离测试", "media_source": "douban", "media_id": "123", "season": 2},
        "iteminfo": {"server": "test", "item_id": "series"},
        "get_services": {"type_filter": "emby"},
    }[method]
    if fails:
        with pytest.raises(OSError) as caught:
            getattr(wrapped, method)(**kwargs)
        assert caught.value is error
    else:
        assert getattr(wrapped, method)(**kwargs) is result
    assert received == [kwargs]


def test_media_chain_preserves_optional_capabilities_and_positional_queries(monkeypatch):
    """不凭适配层伪造旧宿主能力，位置参数和季集查询结果原样保留。"""
    meta, seasons = object(), {2: [1, 2]}
    native = SimpleNamespace(recognize_by_meta=lambda value: value, seasons=seasons)
    monkeypatch.setattr(import_module("app.chain.media"), "MediaChain", lambda: native)
    wrapped = host_media.MediaChain()
    assert wrapped.recognize_by_meta(meta) is meta
    assert wrapped.seasons is seasons
    assert getattr(wrapped, "convert_media_identity", None) is None
    with pytest.raises(AttributeError):
        wrapped.convert_media_identity


def test_media_server_identity_uses_public_sdk_without_changing_priority(monkeypatch):
    """身份解析委托公开 SDK，保留其优先级和返回的来源编号对。"""
    providers, expected, received = {"Tmdb": "123"}, ("themoviedb", "123"), []

    def resolve(value):
        received.append(value)
        return expected

    monkeypatch.setattr(import_module("app.sdk.services"), "MediaServerIdentityHelper",
                        SimpleNamespace(from_provider_ids=resolve))
    assert host_media.MediaServerIdentityHelper.from_provider_ids(providers) is expected
    assert received == [providers]


@pytest.mark.parametrize("field", ("series_cache", "poster_cache", "season_cache"))
@pytest.mark.parametrize("generation", ("current", "stopped", "replaced"))
def test_runtime_cache_publication_only_mutates_the_current_state(field, generation):
    """直接以纯运行状态验证三类缓存，已停用和旧代次均不能发布。"""
    event = Event()
    state = RuntimeState(stop_event=event)
    previous, candidate = {"newer": {}}, {"candidate": {}}
    setattr(state, field, previous)
    if generation == "stopped":
        event.set()
    elif generation == "replaced":
        state.stop_event = Event()
    assert publish_cache(state, event, field, candidate) is (generation == "current")
    assert getattr(state, field) is (candidate if generation == "current" else previous)
