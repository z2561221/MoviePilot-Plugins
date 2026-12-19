"""归因契约、响应隐私、失败重试与全量结果筛选的离线回归。"""

import json
import threading
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.plugins.downloadmanagerlocal.adapter import hddolby, iyuu_download, moviepilot
from app.plugins.downloadmanagerlocal.model.reseed import (
    ResultItem,
    ResultPage,
    TaskResult,
)
from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture
from app.plugins.downloadmanagerlocal.service import (
    iyuu,
    iyuu_cache,
    pieces,
    reseed,
    reseed_notification,
)
from app.plugins.downloadmanagerlocal.service.reseed_results import project_row
from app.plugins.downloadmanagerlocal.utils.reseed_diagnostics import (
    CAUSES,
    classify_response,
)
from bencode import bencode


def binary_torrent():
    return bencode({b"info": {b"name": b"fixture", b"length": 1,
                               b"piece length": 16, b"pieces": b"x" * 20}})


def owner():
    stored, config = {}, {}
    plugin = SimpleNamespace(
        _iyuu_error_caches=[], _iyuu_permanent_error_caches=[], _iyuu_success_caches=[],
        _iyuu_failure_cache_times={}, _event=threading.Event(), _reseed_cancel=threading.Event(),
        _transfer_stop_generation=0, _iyuu_retry_failed=True, _iyuu_auto_downloader="",
        get_data=lambda key=None: deepcopy(stored.get(key)),
        save_data=lambda key, value: stored.__setitem__(key, deepcopy(value)),
        get_config=lambda: deepcopy(config),
        update_config=lambda **kwargs: config.update(deepcopy(kwargs["config"])) or True,
    )
    return plugin, stored, config


@pytest.mark.parametrize("body,status,kind,cause", [
    (b"", 200, "empty", "unknown"),
    (b"not a torrent", 200, "invalid_torrent", "unknown"),
    (b"<html>login</html>", 200, "html_login", "configuration"),
    (b'<form><input type="password"></form>', 200, "html_login", "configuration"),
    (b"<html>Just a moment Cloudflare</html>", 403, "html_waf", "transient"),
    (b"<html>404 Not Found<footer>Cloudflare</footer></html>", 404, "html_other", "unknown"),
    (b"<html>torrent not found</html>", 404, "html_deleted", "not_applicable"),
    (b"<html>torrent deleted</html>", 410, "html_deleted", "not_applicable"),
    (b"<html>maintenance</html>", 200, "html_other", "unknown"),
    (b"<html>maintenance</html>", 503, "html_other", "transient"),
    (b"{}", 401, "json_error", "configuration"),
    (b'{"code":401}', 200, "json_error", "configuration"),
    (b'{"ret":429}', 200, "json_error", "transient"),
    (b'{"status":"torrent_deleted"}', 200, "json_error", "not_applicable"),
    (b'{"code":-1}', 200, "json_error", "unknown"),
    (b"{", 200, "invalid_torrent", "unknown"),
    (b"", 404, "empty", "unknown"),
    (b"", 410, "empty", "unknown"),
    (b"", 403, "empty", "unknown"),
    (b"", 429, "empty", "transient"),
])
def test_response_classification(body, status, kind, cause):
    result = classify_response(body, status)
    assert result["response_kind"] == kind
    assert result["cause_category"] == cause
    assert result["http_status"] == status
    assert f"HTTP {status}" in result["message"]


def test_torrent_priority_bounded_text_and_strict_bencode():
    assert classify_response(binary_torrent(), 200)["response_kind"] == "torrent"
    assert classify_response(binary_torrent() + b"junk")["response_kind"] == "invalid_torrent"
    assert classify_response(b"<html>" + b" " * 65536 + b"login")["response_kind"] == "html_other"


def test_response_output_never_contains_body_values(caplog):
    private = uuid4().hex
    for body in (json.dumps({"code": private, "token": private, "message": private}).encode(),
                 f'<html><form action="login"><input value="{private}"></form></html>'.encode()):
        result = classify_response(body, 200)
        assert private not in json.dumps(result)
        assert len(result["business_code"]) <= 64
    assert private not in caplog.text


@pytest.mark.parametrize("text", [
    "当前 MP 宿主缺少馒头取种配方", "IYUU 下载模板缺少 unknown_field",
    "原生取种 ImportError", "原生取种 AttributeError", "取种 API 与 MP 站点身份不符",
])
def test_missing_implementation_is_not_missing_credentials(text):
    assert iyuu._fetch_error_reason(text) == "adapter_incompatible"


def test_template_distinguishes_unknown_field_from_missing_credential():
    site = {"url": "https://tracker.invalid/"}
    with pytest.raises(moviepilot.SiteDownloadError) as unknown:
        iyuu_download.direct_url(site, "download.php?id={id}&x={unknown}", "1")
    assert unknown.value.cause_category == "compatibility"
    with pytest.raises(moviepilot.SiteDownloadError) as credential:
        iyuu_download.direct_url(site, "download.php?id={id}&passkey={passkey}", "1")
    assert credential.value.cause_category == "configuration"


@pytest.mark.parametrize("payload,cause,reason,code", [
    ({"success": False, "code": 401}, "configuration", "site_credentials", "401"),
    ({"code": 429}, "transient", "site_rate_limited", "429"),
    ({"ret": -1}, "unknown", "site_business_error", "-1"),
    ({"success": False}, "unknown", "site_business_error", ""),
    ({"code": 0, "data": []}, "compatibility", "query_format_invalid", ""),
    ([1, 2], "compatibility", "query_format_invalid", ""),
])
def test_pieces_query_business_and_shape_are_distinct(monkeypatch, payload, cause, reason, code):
    response = SimpleNamespace(status_code=200, content=json.dumps(payload).encode(), json=lambda: payload)
    monkeypatch.setattr(pieces, "request_pieces_res", lambda *_: response)
    with capture() as outcome:
        matches, delay, error = pieces.query_site({}, ["a" * 40])
    assert matches == {} and delay > 0 and error
    assert outcome["cause_category"] == cause and outcome["reason_code"] == reason
    assert outcome["business_code"] == code


@pytest.mark.parametrize("status,body,cause", [
    (200, b"<html>login</html>", "configuration"),
    (403, b"<html>Cloudflare challenge</html>", "transient"),
    (404, b"", "unknown"), (410, b"<html>torrent deleted</html>", "not_applicable"),
    (200, b'{"code":401}', "configuration"), (503, b"", "transient"),
])
def test_pieces_and_plain_download_preserve_response(monkeypatch, status, body, cause):
    response = SimpleNamespace(status_code=status, content=body, headers={}, close=Mock())
    client = SimpleNamespace(get_res=Mock(return_value=response), close=Mock())
    monkeypatch.setattr(moviepilot, "RequestUtils", lambda **_: client)
    site = {"url": "https://tracker.invalid/", "passkey": uuid4().hex}
    for fetch in (lambda: moviepilot.request_pieces_torrent(site, "1"),
                  lambda: moviepilot.download_torrent_content(site["url"], inspect_response=True)):
        with pytest.raises(moviepilot.SiteDownloadError) as caught:
            fetch()
        assert caught.value.http_status == status
        assert caught.value.cause_category == cause
        assert site["passkey"] not in str(caught.value)
    assert client.close.call_count == 2


def test_legacy_error_constructor_and_new_fields_default():
    error = moviepilot.SiteDownloadError("legacy", 12)
    assert str(error) == "legacy" and error.cooldown == 12
    assert error.http_status is None and error.cause_category == "unknown"
    item = ResultItem(state="pending", message="legacy")
    assert item.result_id == "" and item.retry_at is None
    assert TaskResult().cause_counts == {} and ResultPage(task_id="x").filter_summary == {}


@pytest.mark.parametrize("raw", [
    {}, {"permanent": {}}, {"transient": {}},
    {"transient": None, "permanent": []}, {"details": None},
    {"details": {"legacy": None}}, None,
])
@pytest.mark.parametrize("attribute", ["_iyuu_error_caches", "_iyuu_permanent_error_caches"])
def test_legacy_failure_lookup_keeps_hold_without_timestamp_keys(raw, attribute):
    plugin, _, _ = owner()
    setattr(plugin, attribute, ["legacy"])
    plugin._iyuu_failure_cache_times = deepcopy(raw)
    cached = iyuu_cache.failure_entry(plugin, "legacy", {"url": "https://tracker.invalid/"})
    assert cached["cause_category"] == "unknown"
    assert cached["retry_at"] is None
    assert getattr(plugin, attribute) == ["legacy"]
    assert plugin._iyuu_failure_cache_times == raw


@pytest.mark.parametrize("status,body,expected", [
    (200, b"<html>Site error</html>", 0),
    (200, b"not a torrent", 0),
    (200, b"", 0),
    (200, b'{"code":-1}', 0),
    (404, b"not found", 0),
    (410, b"<html>torrent deleted</html>", 0),
    (403, b"<html>forbidden</html>", 0),
    (200, b"<html>login</html>", 720),
    (401, b"", 720),
    (403, b"<html>Cloudflare challenge</html>", 720),
    (429, b"", 720),
    (503, b"<html>Site error</html>", 720),
])
def test_response_error_only_holds_entire_site_with_site_failure_evidence(status, body, expected):
    error = moviepilot.response_error(body, status, 720)
    assert error.cooldown == expected
    assert error.http_status == status


@pytest.mark.parametrize("http_status", [404, 410])
def test_repeated_missing_resource_survives_expiry_and_promotes(monkeypatch, http_status):
    plugin, _, config = owner()
    now = 2_000_000_000
    monkeypatch.setattr(iyuu_cache, "time", lambda: now)
    site = {"url": "https://tracker.invalid/"}
    diagnostics = classify_response(b"", http_status)
    first = iyuu_cache.remember_failure(plugin, "a" * 40, site=site, diagnostics=diagnostics)
    assert first["retry_at"] == now + 86400
    now += 86400
    iyuu_cache.expire_failures(plugin)
    second = iyuu_cache.remember_failure(plugin, "a" * 40, site=site, diagnostics=diagnostics)
    assert second["retry_at"] == now + 7 * 86400
    assert plugin._iyuu_error_caches == [] and plugin._iyuu_permanent_error_caches == ["a" * 40]
    iyuu.update_iyuu_config(plugin)
    assert config["iyuu_failure_cache_times"]["details"]["a" * 40]["streak"] == 2


@pytest.mark.parametrize("category", ["configuration", "unknown", "transient", "not_applicable"])
@pytest.mark.parametrize("key", ["is_active", "url", "cookie", "apikey", "token", "passkey", "rss", "proxy"])
def test_config_fingerprint_invalidation_is_scoped_and_private(category, key):
    plugin, _, _ = owner()
    site = {"url": "https://tracker.invalid/", "is_active": True, "proxy": False}
    private = uuid4().hex
    site["cookie"] = private
    result = iyuu_cache.remember_failure(plugin, "a" * 40, site=site, diagnostics={"cause_category": category})
    assert result is not None
    assert private not in json.dumps(plugin._iyuu_failure_cache_times)
    site[key] = not site[key] if key in {"is_active", "proxy"} else uuid4().hex
    assert (iyuu_cache.failure_entry(plugin, "a" * 40, site) is None) == (category in {"configuration", "unknown"})


@pytest.mark.parametrize("row,cause", [
    ({"state": "skipped", "reason_code": "already_exists"}, "already_present"),
    ({"state": "skipped", "reason_code": "site_unconfigured"}, "configuration"),
    ({"state": "skipped", "reason_code": "limit"}, "deferred"),
    ({"state": "failed", "reason_code": "torrent_fetch_failed"}, "unknown"),
    ({"state": "pending", "reason_code": "legacy_unknown"}, "unknown"),
    ({"state": "verified"}, "success"),
    ({"state": "failed", "message": "目标分片、大小或文件布局与来源不一致"}, "not_applicable"),
    ({"state": "failed", "message": "种子缺少 v1 pieces，暂不支持纯 v2 种子"}, "not_applicable"),
])
def test_legacy_projection_is_conservative_and_identity_is_stable(row, cause):
    task = {"task_id": "a" * 32}
    first = project_row(dict(row), task, {}, {}, 1)
    assert first["cause_category"] == cause
    assert first["result_id"] == project_row(dict(row), task, {}, {}, 1)["result_id"]
    assert first["result_id"] != project_row(dict(row), task, {}, {}, 2)["result_id"]


def test_cause_filter_combines_state_before_paging_and_counts_receipts():
    plugin, stored, _ = owner()
    task = {"task_id": "a" * 32, "created_at": 1, "result_count": 104}
    stored[reseed.TASK_KEY] = task
    rows = [{"state": "skipped", "message": "存在", "reason_code": "already_exists"} for _ in range(101)]
    rows += [{"state": "skipped", "message": "未配置", "reason_code": "site_unconfigured"},
             {"state": "failed", "message": "临时故障", "cause_category": "transient"},
             {"state": "pending", "message": "待核对", "downloader": "QB", "target_hash": "b" * 40}]
    for page in range(2):
        stored[f"reseed_result_{page}"] = {"task_id": task["task_id"], "items": rows[page * 100:(page + 1) * 100]}
    stored[f"reseed_history_{task['task_id']}_0_receipts"] = {"QB::" + "b" * 40: {"state": "verified", "message": "校验完成"}}
    page = reseed.results(plugin, task["task_id"], 1, 1, "important", "actionable")
    assert page["total"] == 2 and page["items"][0]["cause_category"] == "transient"
    assert page["cause_counts"]["success"] == 1 and sum(page["cause_counts"].values()) == 104
    assert reseed.results(plugin, task["task_id"], cause="configuration")["total"] == 1
    assert reseed.results(plugin, task["task_id"], state="failed", cause="configuration")["total"] == 0
    assert reseed.status(plugin)["cause_counts"] == page["cause_counts"]
    assert reseed.history(plugin)["items"][0]["cause_counts"] == page["cause_counts"]
    assert set(page["cause_counts"]) == set(CAUSES)


@pytest.mark.parametrize("category,stage,duplicate", [
    ("unknown", "prepare", False), ("not_applicable", "layout", False),
    ("configuration", "fetch", True), ("success", "postprocess", True),
])
def test_duplicate_links_original_without_claiming_failed_attempt_succeeded(category, stage, duplicate):
    plugin, _, _ = owner()
    task = {"task_id": "a" * 32, "preview": False, "addition_limit": 20}
    run = reseed.ReseedRun(plugin, task)
    source, site = {"hash": "b" * 40, "source_downloader": "QB"}, {"id": 1}
    assert reseed._allow_candidate(run, site, 1, source)
    original = run.record("added" if category == "success" else "failed", "首轮回执",
                          stage=stage, cause_category=category)
    reseed._remember_candidate(run, site, 1, source, original)
    assert reseed._allow_candidate(run, site, 1, source) is not duplicate
    if duplicate:
        row = run.buffer[-1]
        assert row["related_result_id"] == original["result_id"]
        assert row["cause_category"] == ("already_present" if category == "success" else category)


def test_unknown_action_hint_distinguishes_fetch_from_submission():
    fetched = classify_response(b"<html>404 Not Found<footer>Cloudflare</footer></html>", 404)
    assert fetched["response_kind"] == "html_other"
    assert fetched["action_hint"] == "查看站点记录或稍后重试"
    submitted = project_row({"state": "pending", "reason_code": "submission_unknown", "stage": "submit"},
                            {"task_id": "a" * 32}, {}, {}, 1)
    assert submitted["action_hint"] == "核对目标下载器任务"


def test_pending_only_notification_contains_pending_and_cause_groups(monkeypatch):
    send = Mock()
    monkeypatch.setattr(reseed_notification, "send_card", send)
    reseed_notification.notify_reseed_result(
        SimpleNamespace(), status="partial", added=0, failed=0, skipped=0,
        pending=2, source="IYUU",
        cause_counts={"success": 1, "already_present": 5, "deferred": 3, "configuration": 1, "unknown": 2},
    )
    card = send.call_args.args[1]
    assert card.variables["pending"] == 2
    assert card.variables["cause_counts"] == {"success": 1, "already_present": 5, "deferred": 3,
                                              "configuration": 1, "unknown": 2}
    assert ("待核实", 2, False) in card.fields
    assert ("异常归因", "配置待修 1 · 原因待查 2", True) in card.fields
    assert not any(label in {"成功", "目标已存在", "延后处理"} for label, _, _ in card.fields)


def test_hddolby_config_and_browse_failures_are_distinct(monkeypatch):
    with pytest.raises(moviepilot.SiteDownloadError) as config:
        hddolby.request_hddolby_iyuu_torrent({"url": "http://uhddolby.com/"}, 1, "", lambda: True)
    assert config.value.cause_category == "configuration"
    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: SimpleNamespace(browse=Mock(side_effect=TimeoutError)))
    with pytest.raises(moviepilot.SiteDownloadError) as transient:
        hddolby.request_hddolby_iyuu_torrent({"url": "https://uhddolby.com/", "apikey": uuid4().hex},
                                            1, "", lambda: True)
    assert transient.value.cause_category == "transient"
