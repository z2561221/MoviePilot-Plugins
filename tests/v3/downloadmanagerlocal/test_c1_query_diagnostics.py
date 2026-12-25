"""C1 查询结果与诊断收口的独立回归。"""

import json
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.adapter import hddolby
from app.plugins.downloadmanagerlocal.adapter.moviepilot import SiteDownloadError
from app.plugins.downloadmanagerlocal.iyuu_helper import IyuuHelper
from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture
from app.plugins.downloadmanagerlocal.service import pieces, reseed
from app.plugins.downloadmanagerlocal.utils.reseed_diagnostics import classify_response


def _response(payload):
    return SimpleNamespace(
        status_code=200,
        headers={},
        content=json.dumps(payload).encode(),
        json=lambda: payload,
    )


@pytest.mark.parametrize("flux", [False, True])
@pytest.mark.parametrize("errors", [[{"query": "b" * 40, "code": "temporary_error"}], "temporary"])
def test_pieces_partial_business_failure_is_not_an_empty_match(monkeypatch, flux, errors):
    """有候选但部分查询失败时，整批按查询失败退避，禁止缓存失败指纹为空。"""
    matched, failed = "a" * 40, "b" * 40
    if flux:
        payload = {"code": 0, "data": {"results": [
            {"query": matched, "match": "pieces_sha1", "torrent_id": 123},
        ], "errors": errors}}
    else:
        payload = {"code": 0, "data": {matched: 123}, "errors": errors}
    monkeypatch.setattr(pieces, "request_pieces_res", lambda *_: _response(payload))

    with capture() as outcome:
        matches, cooldown, error = pieces.query_site({"passkey": "fxo_fixture"} if flux else {}, [matched, failed])

    assert matches == {}
    assert cooldown > 0 and error
    assert outcome["state"] == "failed"
    assert outcome["reason_code"] == "site_business_error"
    assert "temporary" not in error


@pytest.mark.parametrize("flux", [False, True])
def test_pieces_successful_empty_query_remains_an_empty_success(monkeypatch, flux):
    """没有业务错误的正常空查询仍维持旧接口和缓存语义。"""
    fingerprints = ["a" * 40, "b" * 40]
    monkeypatch.setattr(
        pieces,
        "request_pieces_res",
        lambda *_: _response({"code": 0, "data": {"results": []} if flux else {}, "errors": []}),
    )

    matches, cooldown, error = pieces.query_site({"passkey": "fxo_fixture"} if flux else {}, fingerprints)

    assert matches == {}
    assert cooldown == 0 and error == ""


def test_partial_pieces_query_does_not_create_a_nine_hundred_second_empty_cache(monkeypatch):
    """走真实补查消费端，确认业务失败永不转成 900 秒空命中。"""
    fingerprint = "a" * 40
    source = {"hash": "b" * 40, "source_binding": "fixture-binding"}
    site = {"id": 1, "name": "fixture", "url": "https://tracker.invalid/",
            "query_path": "/lookup", "passkey": "fxo_fixture", "interval": 1}
    failures, cooldowns, caches = [], [], []
    execution = SimpleNamespace(
        plugin=SimpleNamespace(_pieces_torrent_paths=""),
        empty_matches={},
        stopped=lambda: False,
        limit_reached=lambda: False,
        save=lambda *_: None,
        wait_budget=lambda *_: True,
        cooldown=lambda key, delay: cooldowns.append((key, delay)),
    )

    def record_failure(message, **diagnostics):
        row = {"message": message, **diagnostics}
        failures.append(row)
        return row

    execution.pieces_failure = record_failure
    monkeypatch.setattr(reseed, "_pieces_cached", lambda *_: False)
    monkeypatch.setattr(reseed, "_source_metadata", lambda *_: {"pieces_hash": fingerprint})
    monkeypatch.setattr(reseed, "list_site_dicts", lambda: [site])
    monkeypatch.setattr(reseed, "_cache_pieces_failure", lambda *_: caches.append(True))
    monkeypatch.setattr(pieces, "request_pieces_res", lambda *_: _response({
        "code": 0, "data": {"results": [], "errors": [{"query": fingerprint, "code": -1}]},
    }))

    reseed._query_pieces(execution, SimpleNamespace(name="QB"), [source], {source["hash"]: {}}, [site], {})

    assert execution.empty_matches == {}
    assert len(failures) == len(cooldowns) == len(caches) == 1
    assert failures[0]["reason_code"] == "site_business_error"


@pytest.mark.parametrize("data", [None, [], "invalid"])
def test_iyuu_non_dict_data_is_a_format_error(monkeypatch, data):
    """IYUU 成功包的 data/source 值不是对象时不得流入站点或种子解析。"""
    response = _response({"code": 0, "data": data})
    monkeypatch.setattr(
        "app.plugins.downloadmanagerlocal.iyuu_helper.request_get_res",
        lambda *_args, **_kwargs: response,
    )
    helper = IyuuHelper("fixture-token")

    value, message = helper._IyuuHelper__request_iyuu("/reseed/sites/index")

    assert value is None
    assert "格式" in message


def test_iyuu_dict_data_is_returned_without_mutation(monkeypatch):
    """合法对象响应仍按原契约返回，避免把正常 IYUU 查询改成空结果。"""
    data = {"sites": [{"id": 1}]}
    monkeypatch.setattr(
        "app.plugins.downloadmanagerlocal.iyuu_helper.request_get_res",
        lambda *_args, **_kwargs: _response({"code": 0, "data": data}),
    )
    helper = IyuuHelper("fixture-token")

    value, message = helper._IyuuHelper__request_iyuu("/reseed/sites/index")

    assert value == data and message == ""


@pytest.mark.parametrize("source_value", [None, [], "invalid", 7, False])
def test_iyuu_non_dict_source_is_a_format_error(monkeypatch, source_value):
    """来源 hash 对应的值必须是对象，禁止等到解析 torrent 时再抛属性错误。"""
    source_hash = "a" * 40
    helper = IyuuHelper("fixture-token")
    monkeypatch.setattr(helper, "ensure_ready", lambda: (True, ""))
    monkeypatch.setattr(
        "app.plugins.downloadmanagerlocal.iyuu_helper.request_post_res",
        lambda *_args, **_kwargs: _response({"code": 0, "data": {source_hash: source_value}}),
    )

    value, message = helper.get_seed_info([source_hash])

    assert value is None
    assert "格式" in message


def test_iyuu_valid_source_with_no_candidates_remains_a_success(monkeypatch):
    """来源结构合法但没有候选，仍是可用于补查的成功查询。"""
    source_hash = "a" * 40
    data = {source_hash: {"torrent": []}}
    helper = IyuuHelper("fixture-token")
    monkeypatch.setattr(helper, "ensure_ready", lambda: (True, ""))
    monkeypatch.setattr(
        "app.plugins.downloadmanagerlocal.iyuu_helper.request_post_res",
        lambda *_args, **_kwargs: _response({"code": 0, "data": data}),
    )

    value, message = helper.get_seed_info([source_hash])

    assert value == data
    assert message == ""


@pytest.mark.parametrize("reason", ["stopped", "site_wait"])
@pytest.mark.parametrize("after_browse", [False, True])
def test_hddolby_can_return_a_structured_stop_reason(monkeypatch, reason, after_browse):
    """列表查询前后拒绝请求均返回明确原因，未继续发种子下载请求。"""
    calls = []
    budget = iter([True, False] if after_browse else [False])

    def browse(**_kwargs):
        calls.append("browse")
        return [SimpleNamespace(enclosure="https://uhddolby.com/download.php?id=1&downhash=fixture")]

    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: SimpleNamespace(browse=browse))
    monkeypatch.setattr(hddolby, "RequestUtils", lambda **_kwargs: pytest.fail("blocked request must not download"))
    with pytest.raises(SiteDownloadError) as caught:
        hddolby.request_hddolby_iyuu_torrent(
            {"url": "https://uhddolby.com/", "apikey": "fixture"},
            1,
            "",
            lambda: next(budget),
            stop_reason=lambda: reason,
        )

    assert caught.value.reason_code == reason
    assert caught.value.cause_category == "deferred"
    assert calls == (["browse"] if after_browse else [])


def test_hddolby_legacy_caller_keeps_none_when_blocked(monkeypatch):
    """未提供原因闭包的旧调用维持 None，预算拒绝后不构造宿主链。"""
    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: pytest.fail("blocked request must not create chain"))
    assert hddolby.request_hddolby_iyuu_torrent(
        {"url": "https://uhddolby.com/", "apikey": "fixture"}, 1, "", lambda: False,
    ) is None


@pytest.mark.parametrize("body", [b"d", b"d1:a", b"d1:ai01ee", b"di1e1:xe", b"d01:a1:xe"])
def test_bencode_decode_failure_has_a_stable_diagnostic(body):
    """损坏 bencode 不能穿透，也不能和普通未知响应混成同一原因。"""
    result = classify_response(body, 200)

    assert result["response_kind"] == "invalid_torrent"
    assert result["reason_code"] == "torrent_decode_error"
    assert result["cause_category"] == "compatibility"
    assert result["message"] == "站点未返回有效种子文件（HTTP 200）"
