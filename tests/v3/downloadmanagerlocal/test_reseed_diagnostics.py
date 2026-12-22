"""归因契约、响应隐私、失败重试与全量结果筛选的离线回归。"""

import json
import threading
from contextlib import contextmanager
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
    iyuu_postprocess,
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
    assert second["retry_at"] == now + 3 * 86400
    assert plugin._iyuu_error_caches == [] and plugin._iyuu_permanent_error_caches == ["a" * 40]
    iyuu.update_iyuu_config(plugin)
    assert config["iyuu_failure_cache_times"]["details"]["a" * 40]["streak"] == 2
    for count, days in [(3, 7), (4, 30), (5, None)]:
        now = second["retry_at"] + 60
        assert iyuu_cache.expire_failures(plugin) == 1
        second = iyuu_cache.remember_failure(plugin, "a" * 40, site=site, diagnostics=diagnostics)
        assert second["failure_count"] == count
        assert second["retry_at"] == (now + days * 86400 if days else None)
    now += 400 * 86400
    assert iyuu_cache.expire_failures(plugin) == 0
    assert iyuu_cache.failure_entry(plugin, "a" * 40, site)["retry_state"] == "stopped"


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


@pytest.mark.parametrize("retry_state, expected", [
    ("configuration", "等待配置更新"), ("stopped", "已停止重试"), ("disabled", "自动重试已关闭"),
])
def test_failure_summary_distinguishes_holds_without_advertising_an_eta(retry_state, expected):
    row = project_row({"state": "failed", "stage": "fetch", "message": "站点返回网页",
                       "retry_state": retry_state, "failure_count": 5}, {"task_id": "a" * 32}, {}, {})
    assert expected in row["summary"] and row["retry_at"] is None


def test_result_projection_drops_stale_retry_after_receipt_and_handles_old_time():
    task = {"task_id": "d" * 32}
    item = {"state": "pending", "target_hash": "item", "downloader": "QB", "recorded_at": 100,
            "retry_state": "scheduled", "failure_count": 2, "retry_at": 200}
    added = project_row(dict(item), task, {"QB::item": {"state": "added"}}, {})
    assert not added.get("failure_count") and not added.get("retry_state") and not added["retry_at"]
    old = project_row({**item, "state": "failed", "retry_at": "bad"}, task, {}, {})
    assert old["retry_at"] is None and "重试" not in old["summary"]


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


@pytest.fixture
def download_loop(monkeypatch):
    """保留真实取种循环、HTTP 分类、详情页解析与提交登记，只替换外部端口。"""
    plugin, stored, _ = owner()
    content = binary_torrent()
    target_hash = pieces.torrent_info_hash(content)
    site = {"id": 1, "url": "https://tracker.invalid/", "cookie": "fixture-cookie", "name": "fixture"}
    seed = {"sid": 1, "torrent_id": 7, "info_hash": target_hash}
    template = ["download.php?id={id}"]
    plugin.iyuu_helper = SimpleNamespace(get_torrent_url=lambda _: (site["url"], template[0]),
                                         get_site_info=lambda _: {})
    plugin._iyuu_sites = []
    for key in ("_iyuu_total", "_iyuu_realtotal", "_iyuu_fail", "_iyuu_cached", "_iyuu_exist"):
        setattr(plugin, key, 0)
    service = SimpleNamespace(name="TR", type="transmission", instance=SimpleNamespace(
        get_torrents=lambda ids=None: ([{"hashString": "mother", "addedDate": 12, "downloadDir": "/seed",
                                        "percentDone": 1}] if ids == ["mother"] else [], None),
    ))
    plugin.service_info = lambda _: service
    responses, requests, additions = {}, [], []

    def fetch(url, **_):
        requests.append(url)
        status, body = responses[url]
        return SimpleNamespace(status_code=status, content=body, close=Mock())

    @contextmanager
    def page_response(method, url, **kwargs):
        assert method == "GET"
        yield fetch(url, **kwargs)

    def client(**_):
        return SimpleNamespace(get_res=fetch, response_manager=page_response, close=Mock())

    def submit(*_, **kwargs):
        return kwargs["submit"](lambda _dl: additions.append(kwargs["content"]) or target_hash)

    monkeypatch.setattr(moviepilot, "RequestUtils", client)
    monkeypatch.setattr(iyuu_download, "RequestUtils", client)
    monkeypatch.setattr(iyuu, "get_url_domain", lambda _: "tracker.invalid")
    monkeypatch.setattr(iyuu, "check_site", lambda _: (False, ""))
    monkeypatch.setattr(iyuu, "iyuu_download", submit)
    monkeypatch.setattr(iyuu, "_finish_iyuu_pending", lambda *_: True)

    def run():
        return iyuu.iyuu_download_torrent(plugin, seed, service, "/seed", "",
                                          source_hash="mother", site_info=site)

    return SimpleNamespace(plugin=plugin, stored=stored, seed=seed, content=content, site=site,
                           template=template, responses=responses, requests=requests, additions=additions, run=run)


@pytest.mark.parametrize("status,body", [
    (200, b"<html>Site error</html>"), (200, b""),
    (200, b"not a torrent"), (404, b"<html>404 Not Found</html>"),
])
@pytest.mark.parametrize("cookie", ["fixture-cookie", ""])
def test_direct_candidate_failure_reaches_details_and_adds_torrent(download_loop, status, body, cookie):
    case = download_loop
    case.site["cookie"] = cookie
    base = case.site["url"]
    case.responses.update({
        base + "download.php?id=7": (status, body),
        base + "details.php?id=7&hit=1": (200, b'<a href="download.php?id=7&amp;ticket=second">download</a>'),
        base + "download.php?id=7&ticket=second": (200, case.content),
    })
    assert case.run() is True
    assert case.requests == list(case.responses)
    assert case.additions == [case.content]
    assert case.plugin._iyuu_fail == 0 and not case.plugin._iyuu_error_caches


@pytest.mark.parametrize("status,body", [
    (200, b"<html>Site error</html>"), (200, b""),
    (200, b"invalid torrent"), (404, b"not found"),
])
def test_details_candidate_failure_tries_second_download(download_loop, status, body):
    case = download_loop
    base = case.site["url"]
    case.template[0] = "download.php?id={id}&hash={hash}"
    case.responses.update({
        base + "details.php?id=7&hit=1": (200, (b'<a href="download.php?id=7&amp;n=1">one</a>'
                                                b'<a href="download.php?id=7&amp;n=2">two</a>')),
        base + "download.php?id=7&n=1": (status, body),
        base + "download.php?id=7&n=2": (200, case.content),
    })
    assert case.run() is True
    assert case.requests == list(case.responses)
    assert case.additions == [case.content]


@pytest.mark.parametrize("second_succeeds", [False, True])
def test_all_direct_candidates_precede_details_fallback(download_loop, monkeypatch, second_succeeds):
    case = download_loop
    base = case.site["url"]
    candidates = iyuu._iyuu_download_candidates

    def multiple_direct(*args, **kwargs):
        if kwargs.get("force_page"):
            return candidates(*args, **kwargs)
        return "direct", [(base + "download.php?id=7", True),
                          (base + "download.php?id=7&n=2", True)]

    monkeypatch.setattr(iyuu, "_iyuu_download_candidates", multiple_direct)
    case.responses.update({
        base + "download.php?id=7": (200, b"<html>error</html>"),
        base + "download.php?id=7&n=2": (200, case.content if second_succeeds else b"invalid"),
    })
    if not second_succeeds:
        case.responses.update({
            base + "details.php?id=7&hit=1": (200, b'<a href="download.php?id=7&amp;n=3">download</a>'),
            base + "download.php?id=7&n=3": (200, case.content),
        })
    assert case.run() is True
    assert case.requests == list(case.responses) and case.additions == [case.content]


@pytest.mark.parametrize("hold", ["cancelled", "cooldown"])
def test_candidate_failure_does_not_bypass_stop_or_cooldown(download_loop, monkeypatch, hold):
    case = download_loop
    base = case.site["url"]
    case.responses[base + "download.php?id=7"] = (200, b"<html>error</html>")
    if hold == "cancelled":
        download = iyuu.download_torrent_content

        def stop_after_response(**kwargs):
            try:
                return download(**kwargs)
            finally:
                case.plugin._event.set()

        monkeypatch.setattr(iyuu, "download_torrent_content", stop_after_response)
    else:
        case.plugin._reseed_execution = SimpleNamespace(
            wait_budget=Mock(side_effect=[True, False]), cooldown=Mock())
    assert case.run() is False
    assert case.requests == list(case.responses) and not case.additions
    assert case.plugin._iyuu_fail == 0 and not case.plugin._iyuu_error_caches


@pytest.mark.parametrize("route", ["direct", "details"])
@pytest.mark.parametrize("status,body,reason", [
    (401, b"", "site_credentials"), (200, b"<html>login</html>", "site_credentials"),
    (429, b"", "site_rate_limited"),
    (403, b"<html>Cloudflare challenge</html>", "site_rate_limited"),
    (503, b"<html>maintenance</html>", "site_unavailable"),
])
def test_site_failure_stops_candidates_and_applies_cooldown(download_loop, route, status, body, reason):
    case = download_loop
    base = case.site["url"]
    execution = SimpleNamespace(cooldown=Mock(), wait_budget=Mock(return_value=True))
    case.plugin._reseed_execution = execution
    if route == "details":
        case.template[0] = "download.php?id={id}&hash={hash}"
        case.responses[base + "details.php?id=7&hit=1"] = (
            200, b'<a href="download.php?id=7">one</a><a href="download.php?id=7&amp;n=2">two</a>')
    case.responses[base + "download.php?id=7"] = (status, body)
    with capture() as outcome:
        assert case.run() is False
    assert case.requests == list(case.responses)
    assert not case.additions and case.plugin._iyuu_fail == 1
    assert outcome["reason_code"] == reason and outcome["http_status"] == status
    execution.cooldown.assert_called_once_with("iyuu_site:1", 300)


def test_exhausted_details_keep_last_structured_diagnostics_and_four_link_bound(download_loop):
    case = download_loop
    base = case.site["url"]
    case.responses[base + "download.php?id=7"] = (200, b"<html>error</html>")
    case.responses[base + "details.php?id=7&hit=1"] = (200, b"".join(
        f'<a href="download.php?id=7&amp;n={n}">download</a>'.encode() for n in range(6)))
    for n in range(4):
        case.responses[base + f"download.php?id=7&n={n}"] = (200, b'{"code":-1}')
    with capture() as outcome:
        assert case.run() is False
    assert case.requests == list(case.responses)
    assert not case.additions and case.plugin._iyuu_fail == 1
    assert outcome["response_kind"] == "json_error" and outcome["business_code"] == "-1"
    assert outcome["http_status"] == 200 and outcome["reason_code"] == "site_business_error"
    assert outcome["retry_at"] is not None


def test_generic_details_error_preserves_structured_direct_diagnosis(download_loop, monkeypatch):
    case = download_loop
    base = case.site["url"]
    case.responses[base + "download.php?id=7"] = (404, b"<html>404 Not Found</html>")
    candidates = iyuu._iyuu_download_candidates

    def broken_fallback(*args, **kwargs):
        if kwargs.get("force_page"):
            raise moviepilot.SiteDownloadError("IYUU 详情页模板无效", 0)
        return candidates(*args, **kwargs)

    monkeypatch.setattr(iyuu, "_iyuu_download_candidates", broken_fallback)
    with capture() as outcome:
        assert case.run() is False
    assert outcome["http_status"] == 404 and outcome["response_kind"] == "html_other"
    assert outcome["reason_code"] == "torrent_unavailable"


@pytest.mark.parametrize("stage", ["rename", "tag"])
def test_postprocess_exception_logs_only_type(monkeypatch, stage):
    private = uuid4().hex
    error_log = Mock()
    monkeypatch.setattr(iyuu_postprocess.logger, "error", error_log)
    plugin = SimpleNamespace(
        _seed_skipverify=True, _seed_autostart=False,
        _rename_enabled=stage == "rename", _tag_enabled=stage == "tag",
        _register_seed_recheck=Mock(),
        _rename_iyuu_torrent_by_source_record=Mock(return_value=False),
        _rename_torrent=Mock(side_effect=RuntimeError(f"https://tracker.invalid/download?token={private}")),
        _tag_torrent=Mock(side_effect=RuntimeError(f"Cookie: session={private}")),
    )
    service = SimpleNamespace(name="QB", type="qbittorrent", instance=SimpleNamespace(
        get_torrents=lambda **_: ([{"name": "fixture", "save_path": "/seed"}], None)))
    assert iyuu_postprocess.finish_target(plugin, service, "target", "source", 0,
                                           stopped=lambda *_: False, is_downloader=lambda *_args, **_kw: True)
    getattr(plugin, "_rename_torrent" if stage == "rename" else "_tag_torrent").assert_called_once()
    error_log.assert_called_once()
    assert private not in str(error_log.call_args_list)
    assert "RuntimeError" in error_log.call_args.args[0]


def test_pending_postprocess_exception_does_not_log_private_message(monkeypatch):
    plugin, _, _ = owner()
    private = uuid4().hex
    error_log = Mock()
    monkeypatch.setattr(iyuu.logger, "error", error_log)
    service = SimpleNamespace(instance=SimpleNamespace(get_torrents=Mock(side_effect=RuntimeError(private))))
    assert iyuu._finish_iyuu_pending(plugin, "target", {"expected_hash": "a" * 40}, service, 0) is False
    error_log.assert_called_once()
    assert private not in str(error_log.call_args_list) and "RuntimeError" in error_log.call_args.args[0]
