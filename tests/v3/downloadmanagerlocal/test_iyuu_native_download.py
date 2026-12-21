"""issue #52 的宿主配方、辅种路径、认证隔离和失败缓存回归。"""

import base64
import hashlib
import json
import threading
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from app.plugins.downloadmanagerlocal.adapter import hddolby
from app.plugins.downloadmanagerlocal.adapter import iyuu_download as routes
from app.plugins.downloadmanagerlocal.adapter import moviepilot as adapter
from app.plugins.downloadmanagerlocal.service import iyuu, pieces
from app.plugins.downloadmanagerlocal.utils.sensitive import mask_sensitive_url
from bencode import bencode

TARGET_HASH = "a" * 40


def site(kind):
    """提供不连接网络的站点认证替身。"""
    return {"id": 1, "name": kind, "url": "https://piggo.me/" if kind == "piggo" else "https://www.hxpt.org/",
            "apikey": "test-api-key", "cookie": "test-browser-cookie", "ua": "test-UA", "proxy": False}


def test_piggo_recipe_uses_host_post_protocol_and_does_not_expose_credentials():
    value = adapter.native_iyuu_download_url(site("piggo"), 29664)
    encoded, url = value[1:].split("]", 1)
    recipe = json.loads(base64.b64decode(encoded))
    assert url == "https://api.piggo.me/v1/api/torrents/29664/download-link"
    assert recipe["method"] == "post" and recipe["json"] == {}
    assert recipe["header"]["Authorization"] == "Bearer test-api-key"
    assert recipe["header"]["User-Agent"] == "test-UA"
    assert recipe["cookie"] is False and recipe["allow_redirects"] is False
    assert recipe["protocol"] == "Piggo" and recipe["result"] == "data.url"
    masked = mask_sensitive_url(value)
    assert encoded not in masked and "test-api-key" not in masked
    assert masked == "[下载配方已隐藏]" + url


@pytest.mark.parametrize("apikey,token", [("", "fallback-token"), ("   ", "fallback-token")])
def test_native_sites_use_token_when_api_key_is_empty(apikey, token):
    for kind in ("piggo", "hxpt"):
        value = adapter.native_iyuu_download_url(dict(site(kind), apikey=apikey, token=token), 12)
        if kind == "piggo":
            encoded = value[1:].split("]", 1)[0]
            assert json.loads(base64.b64decode(encoded))["header"]["Authorization"] == "Bearer " + token
        else:
            assert value.endswith("id=12&apikey=" + token)


def test_hxpt_uses_v326_compat_download_builder_and_masks_api_key():
    value = adapter.native_iyuu_download_url(site("hxpt"), "29664")
    assert value == "https://www.hxpt.org/api/v1/compat/nexusphp/download.php?id=29664&apikey=test-api-key"
    assert "apikey=***" in mask_sensitive_url(value) and "test-api-key" not in mask_sensitive_url(value)


@pytest.mark.parametrize("tid", [None, "0", -1, "1&apikey=other", True])
def test_invalid_native_torrent_id_does_not_generate_authenticated_url(tid):
    with pytest.raises(ValueError):
        adapter.native_iyuu_download_url(site("piggo"), tid)


@pytest.mark.parametrize("url", ["https://piggo.me.evil.invalid/", "https://piggo.me@evil.invalid/", "https://example.invalid/"])
def test_native_routing_requires_exact_site_host(url):
    assert adapter.native_iyuu_site({"url": url}) == ""


def test_indirect_content_uses_host_content_stage_and_preserves_failure_reason(monkeypatch):
    calls = []

    def download(torrent):
        """模拟宿主取内容阶段回传具体鉴权失败，不发送消息。"""
        calls.append(torrent)
        return None, "", [], "换票失败：猪猪存取令牌已过期或无效"

    monkeypatch.setattr(adapter, "DownloadChain", lambda: SimpleNamespace(_get_torrent_content=download))
    monkeypatch.setattr(adapter, "TorrentHelper", lambda: pytest.fail("编码配方不能直接进入二进制下载 helper"))
    result = adapter.download_torrent_content("[encoded]https://api.piggo.me/", cookie=None,
                                             ua="test-UA", site_id=1, site_name="猪猪")
    assert result[1] is None and "存取令牌" in result[4]
    assert calls[0].enclosure.startswith("[") and calls[0].site == 1
    assert not calls[0].site_cookie and calls[0].site_ua == "test-UA"


def test_plain_content_keeps_existing_helper_contract(monkeypatch):
    calls = []
    monkeypatch.setattr(adapter, "TorrentHelper", lambda: SimpleNamespace(
        download_torrent=lambda **kwargs: calls.append(kwargs) or (None, b"torrent", "", [], "")))
    assert adapter.download_torrent_content("https://example.invalid/download", cookie="cookie")[1] == b"torrent"
    assert calls == [{"url": "https://example.invalid/download", "cookie": "cookie", "ua": None, "proxy": None}]


def test_missing_host_content_stage_returns_retryable_error(monkeypatch):
    """不支持该内容接口的宿主不能把编码地址交回旧 GET helper。"""
    monkeypatch.setattr(adapter, "DownloadChain", lambda: SimpleNamespace())
    monkeypatch.setattr(adapter, "TorrentHelper", lambda: pytest.fail("不能回退到旧 helper"))
    result = adapter.download_torrent_content("[encoded]https://api.piggo.me/", cookie=None)
    assert result[1] is None and result[4].startswith("换票失败：")


def runtime_case(monkeypatch, kind, error=""):
    """执行真实辅种方法，替换站点 HTTP 和目标提交边界。"""
    data, downloads, additions = {}, [], []
    config = site(kind)
    plugin = SimpleNamespace(
        _event=threading.Event(), _transfer_stop_generation=0, _iyuu_sites=[],
        _iyuu_total=0, _iyuu_realtotal=0, _iyuu_fail=0, _iyuu_cached=0, _iyuu_exist=0,
        _iyuu_error_caches=[], _iyuu_permanent_error_caches=[],
        iyuu_helper=SimpleNamespace(get_torrent_url=lambda _: (config["url"], "download.php?id={}&passkey={passkey}")),
        get_data=lambda key=None: deepcopy(data.get(key)),
        save_data=lambda key, value: data.__setitem__(key, deepcopy(value)),
    )
    service = SimpleNamespace(name="TR", type="transmission", instance=SimpleNamespace(get_torrents=lambda **_: ([], None)))

    service.instance.get_completed_torrents = lambda **_: [{"hash": "mother", "addedDate": 12,
                                                             "downloadDir": "/seed", "percentDone": 1}]
    service.instance.get_torrents = lambda ids=None: (
        service.instance.get_completed_torrents() if ids == ["mother"] else [], None,
    )
    plugin.service_info = lambda name: service

    def content(**kwargs):
        """只记录下载请求，测试不进行真实取种。"""
        downloads.append(kwargs)
        return None, None if error else b"torrent", "", [], error

    monkeypatch.setattr(iyuu, "check_site", lambda _: (False, ""))
    monkeypatch.setattr(iyuu, "get_url_domain", lambda url: urlsplit(url).hostname)
    monkeypatch.setattr(iyuu, "download_torrent_content", content)
    monkeypatch.setattr(iyuu, "is_torrent_content", lambda _: True)
    monkeypatch.setattr(iyuu, "torrent_info_hash", lambda _: TARGET_HASH)
    monkeypatch.setattr(routes, "RequestUtils", lambda **_: pytest.fail("API 站点不能回退 details.php"))
    monkeypatch.setattr(iyuu, "iyuu_download", lambda *_, **kwargs: kwargs["submit"](lambda dl: additions.append(kwargs) or "child"))
    monkeypatch.setattr(iyuu, "_finish_iyuu_pending", lambda *_: True)
    return plugin, service, config, downloads, additions


@pytest.mark.parametrize(("cached_downloader", "expected_candidates"), [("TR", 0), ("QB", 1)])
def test_success_cache_is_scoped_to_the_target_downloader(monkeypatch, cached_downloader, expected_candidates):
    plugin, service, config, _, _ = runtime_case(monkeypatch, "piggo")
    plugin._iyuu_auto_downloader = ""
    plugin._iyuu_success_caches = [f"{cached_downloader}::{TARGET_HASH}"]
    seed = {"sid": 1, "torrent_id": 29664, "info_hash": TARGET_HASH}
    plugin.iyuu_helper.get_seed_info = lambda _: ({"mother": {"torrent": [seed]}}, "")
    plugin.iyuu_helper.get_torrent_url = lambda _: (config["url"], "download.php?id={}&passkey={passkey}")
    monkeypatch.setattr(iyuu, "load_iyuu_site_directory", lambda: lambda _: (config, ""))
    candidates = []

    iyuu.iyuu_seed_torrents(
        plugin, [{"hash": "mother", "save_path": "/seed"}], service,
        candidate_handler=lambda candidate, *_: candidates.append(candidate),
    )

    assert candidates == ([seed] if expected_candidates else [])


@pytest.mark.parametrize(('progress', 'expected'), [(1.0, True), (0.99, False)])
def test_tr_paused_source_is_eligible_only_when_complete(monkeypatch, progress, expected):
    from app.plugins.downloadmanagerlocal.service import reseed

    plugin, service, config, _, additions = runtime_case(monkeypatch, 'piggo')
    row = SimpleNamespace(hashString='mother', addedDate=12, downloadDir='/seed', status='stopped',
                          percent_done=progress, left_until_done=int(progress < 1))
    service.instance.get_completed_torrents = lambda **_: []
    service.instance.get_torrents = lambda ids=None: ([] if ids == [TARGET_HASH] else [row], None)
    assert bool(reseed._completed_sources(service)) is expected
    accepted = iyuu.iyuu_download_torrent(plugin, {'sid': 1, 'torrent_id': 1, 'info_hash': TARGET_HASH},
                                           service, '/seed', '', source_hash='mother', site_info=config)
    assert bool(accepted) is expected
    assert len(additions) == int(expected)


@pytest.mark.parametrize('change', ['path', 'hash', 'incomplete'])
def test_iyuu_rechecks_separate_target_before_intent(monkeypatch, change):
    from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture

    plugin, source, config, _, additions = runtime_case(monkeypatch, 'piggo')
    row = {'hash': 'other' if change == 'hash' else 'mother', 'progress': 0 if change == 'incomplete' else 1,
           'save_path': '/moved' if change == 'path' else '/seed', 'added_on': 15}
    target = SimpleNamespace(name='QB', type='qbittorrent', instance=SimpleNamespace(
        get_torrents=lambda ids: ([row] if ids == ['mother'] else [], None)))
    plugin.service_info = lambda name: target if name == 'QB' else source
    with capture() as outcome:
        accepted = iyuu.submit_verified_torrent(plugin, b'torrent', TARGET_HASH, target, '/seed', '', config,
                                                'mother', source, 12, iyuu.binding_of(source), 0)
    assert not accepted and not additions
    assert outcome['reason_code'] == 'target_source_changed'
    assert not plugin.get_data(iyuu.IYUU_PENDING_KEY)


def test_pre_submit_source_change_returns_a_structured_non_pending_reason(monkeypatch):
    from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture

    plugin, service, config, _, _ = runtime_case(monkeypatch, "piggo")
    service.instance.get_completed_torrents = lambda **_: []
    monkeypatch.setattr(iyuu, "iyuu_download", lambda *_, **kwargs: kwargs["submit"](
        lambda _downloader: pytest.fail("source change must stop before add")))

    with capture() as outcome:
        result = iyuu.submit_verified_torrent(
            plugin, b"torrent", TARGET_HASH, service, "/seed", "", config,
            "mother", service, 12, iyuu.binding_of(service), 0, source_path="/seed",
        )

    assert result is False
    assert outcome["state"] == "skipped"
    assert outcome["stage"] == "prepare"
    assert outcome["reason_code"] == "source_unavailable"
    assert "pending" not in outcome["state"]


@pytest.mark.parametrize("kind", ["piggo", "hxpt"])
def test_native_seeding_downloads_once_without_cookie_or_https_suffix(monkeypatch, kind):
    plugin, service, config, downloads, additions = runtime_case(monkeypatch, kind)
    assert iyuu.iyuu_download_torrent(plugin, {"sid": 1, "torrent_id": 29664, "info_hash": TARGET_HASH},
                                    service, "/seed", "", source_hash="mother", site_info=config)
    assert len(downloads) == len(additions) == 1
    assert downloads[0]["cookie"] is None and downloads[0]["site_id"] == 1
    assert "https=1" not in downloads[0]["url"]
    assert not plugin._iyuu_error_caches and not plugin._iyuu_permanent_error_caches


@pytest.mark.parametrize("error", ["下载种子出错，状态码：403", "换票失败：猪猪存取令牌已过期或无效",
                                  "站点限流：HTTP 429", "换票失败：有未读必读公告，请到网页端阅读后重试"])
def test_native_auth_and_rate_errors_remain_retryable_without_html_fallback(monkeypatch, error):
    plugin, service, config, downloads, additions = runtime_case(monkeypatch, "piggo", error)
    assert not iyuu.iyuu_download_torrent(plugin, {"sid": 1, "torrent_id": 29664, "info_hash": TARGET_HASH},
                                        service, "/seed", "", source_hash="mother", site_info=config)
    assert plugin._iyuu_error_caches == [TARGET_HASH] and not plugin._iyuu_permanent_error_caches
    assert len(downloads) == 1 and not additions


def test_force_page_cannot_send_native_site_to_legacy_details(monkeypatch):
    monkeypatch.setattr(routes, "RequestUtils", lambda **_: pytest.fail("不能请求网页"))
    for kind in ("piggo", "hxpt"):
        expected = iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site(kind), "obsolete/{}")
        assert iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site(kind), "obsolete/{}", force_page=True) == expected


def test_unterminated_recipe_is_hidden_even_when_url_parsing_fails():
    assert mask_sensitive_url("[test-private-recipe") == "[下载配方已隐藏]"


def test_nonsecret_query_is_preserved_and_malformed_address_cannot_echo_api_key():
    """脱敏不能把正常地址替换成末尾查询值，也不能回显无法解析地址中的凭据。"""
    value = "https://example.invalid/download.php?id=5&https=1"
    assert mask_sensitive_url(value) == value
    assert mask_sensitive_url("[test-private-recipe]" + value) == "[下载配方已隐藏]" + value
    assert "test-api-key" not in mask_sensitive_url("[test-private-recipe]https://[bad?apikey=test-api-key")


@pytest.mark.parametrize("status", [200, 401])
def test_host_chain_redeems_piggo_recipe_and_never_forwards_bearer_to_final_get(monkeypatch, status):
    """运行真实 DownloadChain，只替换 HTTP、额度等待和二进制下载端口。"""
    from app.chain.download import submission
    from app.modules.indexer.spider.piggo import PiggoSpider

    calls, closed, notifications = [], [], []
    recipe = adapter.native_iyuu_download_url(site("piggo"), 29664)
    final_url = "https://download.piggo.me/29664.torrent?token=test-ticket"
    response = SimpleNamespace(
        status_code=status, headers={"Content-Type": "application/json"},
        text=json.dumps({"code": "0" if status == 200 else "401", "data": {"url": final_url}}),
        content=json.dumps({"code": "0" if status == 200 else "401", "data": {"url": final_url}}).encode(),
        url="https://api.piggo.me/v1/api/torrents/29664/download-link",
        json=lambda: {"code": "0" if status == 200 else "401", "data": {"url": final_url}},
        close=lambda: closed.append(True),
    )

    def post(url, **kwargs):
        """保存换票参数并返回隔离 JSON 响应。"""
        calls.append(("POST", url, kwargs))
        return response

    def binary(**kwargs):
        """保存最终下载参数，提供替身种子内容。"""
        calls.append(("GET", kwargs["url"], kwargs))
        return None, b"test-torrent", "folder", ["A.mkv"], ""

    def parse(_method, **kwargs):
        """保持真实 Piggo 响应验证，替换宿主模块派发边界。"""
        return PiggoSpider.parse_download_response(
            status_code=kwargs["status_code"], payload=kwargs["payload"], request_params=kwargs["request_params"])

    chain = object.__new__(adapter.DownloadChain)
    monkeypatch.setattr(chain, "run_module", parse)
    monkeypatch.setattr(chain, "post_message", lambda value: notifications.append(value))
    monkeypatch.setattr(adapter, "DownloadChain", lambda: chain)
    monkeypatch.setattr(submission, "_download_ports_snapshot", lambda: (SimpleNamespace(post=post), None))
    monkeypatch.setattr(submission, "site_request_config", lambda *_: {"domain": "piggo.me"})
    monkeypatch.setattr(submission, "wait_for_site_request", lambda _: None)
    monkeypatch.setattr(submission, "get_chain_runtime_config_snapshot", lambda: SimpleNamespace(
        proxy={}, site_user_agent=None, user_agent="test-host-UA"))
    monkeypatch.setattr(submission, "is_expiring_download_url", lambda _: False)
    monkeypatch.setattr(submission, "torrent_resource_identity", lambda _: None)
    monkeypatch.setattr(submission, "TorrentHelper", lambda: SimpleNamespace(is_invalid=lambda _: False, download_torrent=binary))
    result = adapter.download_torrent_content(recipe, cookie=None, ua="test-UA", site_name="猪猪")
    assert calls[0][0:2] == ("POST", "https://api.piggo.me/v1/api/torrents/29664/download-link")
    assert calls[0][2]["headers"]["Authorization"] == "Bearer test-api-key"
    assert calls[0][2]["headers"]["User-Agent"] == "test-UA"
    assert calls[0][2]["cookies"] is None and calls[0][2]["json_body"] == {}
    assert calls[0][2]["allow_redirects"] is False and closed == [True]
    assert not notifications
    if status == 200:
        assert result[1] == b"test-torrent" and len(calls) == 2
        assert calls[1][0:2] == ("GET", final_url)
        assert calls[1][2]["cookie"] is None and "headers" not in calls[1][2]
    else:
        assert result[1] is None and len(calls) == 1
        assert "存取令牌" in result[4] and "test-api-key" not in result[4]


@pytest.mark.parametrize("change", ["source_protected", "replaced", "target_present", "target_query_failed", "stop"])
def test_late_response_rechecks_identity_and_protection(monkeypatch, change):
    """外站返回的间隙可以保存，新保护、任务重建或停止都拦住提交。"""
    from app.plugins.downloadmanagerlocal.model.sync_delete import BLOCKS_KEY
    from app.plugins.downloadmanagerlocal.service.coordination import operation_lock

    plugin, service, config, _, additions = runtime_case(monkeypatch, "piggo")
    def late_response(**kwargs):
        def save_during_lookup():
            with operation_lock(plugin):
                if change == "source_protected":
                    plugin.save_data(BLOCKS_KEY, {"job": {"downloader": "TR", "identity": ["mother", 12, "/seed"]}})
                elif change == "replaced":
                    service.instance.get_completed_torrents = lambda **_: [{"hash": "mother", "addedDate": 13, "downloadDir": "/seed"}]
                elif change == "target_present":
                    service.instance.get_torrents = lambda **_: ([{"hash": "child"}], None)
                elif change == "target_query_failed":
                    service.instance.get_torrents = lambda **_: ([], True)
                else:
                    plugin._transfer_stop_generation += 1
        worker = threading.Thread(target=save_during_lookup)
        worker.start()
        worker.join(2)
        assert not worker.is_alive()
        return None, b"torrent", "", [], None
    monkeypatch.setattr(iyuu, "download_torrent_content", late_response)
    assert not iyuu.iyuu_download_torrent(plugin, {"sid": 1, "torrent_id": 29664, "info_hash": "child"},
                                          service, "/seed", "", source_hash="mother", site_info=config)
    assert additions == []


@pytest.fixture
def hddolby_case(monkeypatch):
    plugin, service, config, legacy_downloads, additions = runtime_case(monkeypatch, "hxpt")
    # 普通 API 替身固定返回 TARGET_HASH；杜比测试使用真实 bencode，必须核验真实原始 info 字节。
    monkeypatch.setattr(iyuu, "torrent_info_hash", pieces.torrent_info_hash)
    config.update(id=19, name="杜比", url="https://www.uhddolby.com/")
    plugin.iyuu_helper.get_torrent_url = lambda _: (config["url"], None)
    info = {b"name": b"Movie.mkv", b"length": 1024, b"piece length": 16384, b"pieces": b"a" * 20}
    content = bencode({b"info": info})
    seed = {"sid": 105, "torrent_id": 36577, "info_hash": hashlib.sha1(bencode(info)).hexdigest()}
    source = "[ 钢铁侠3 (2013) ] - 钢铁侠3.Iron.Man.3.2013.BluRay.2160p.x265-FRDS"
    return plugin, service, config, seed, source, content, legacy_downloads, additions


@pytest.mark.parametrize("outcome", ["matching", "invalid_torrent", "no_ticket", "rate_limited", "stop_before_get"])
def test_hddolby_selects_exact_id_and_checks_actual_info_hash(monkeypatch, hddolby_case, outcome):
    plugin, service, config, seed, source, content, legacy_downloads, additions = hddolby_case
    code = 429 if outcome == "rate_limited" else 200
    if outcome == "invalid_torrent":
        content = b"<html>Site error</html>"
    browse_calls, download_calls, budgets, cooldowns, closed = [], [], [], [], []
    ticket = "https://www.uhddolby.com/download.php?id=36577&downhash=test-ticket"

    def browse(**kwargs):
        browse_calls.append(kwargs)
        candidates = [
            "https://bad.invalid/download.php?id=36577&downhash=wrong-site",
            "https://www.uhddolby.com/download.php?id=36577&id=36578&downhash=ambiguous-id",
            "http://www.uhddolby.com/download.php?id=36577&downhash=plaintext",
        ]
        if outcome != "no_ticket":
            candidates.append(ticket)
        return [SimpleNamespace(enclosure=value) for value in candidates]

    def wait_for_request():
        budgets.append(True)
        return outcome != "stop_before_get" or len(budgets) == 1

    @contextmanager
    def stream(url, **kwargs):
        download_calls.append((url, kwargs))
        yield SimpleNamespace(status_code=code, headers={"Retry-After": "720"},
                              iter_content=lambda **_: iter([content[:8], content[8:]]))

    def get_client(**options):
        assert options["verify"] is True
        assert options["referer"] == "https://www.uhddolby.com/"
        assert "headers" not in options and "cookies" not in options
        return SimpleNamespace(get_stream=stream, close=lambda: closed.append(True))

    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: SimpleNamespace(browse=browse))
    monkeypatch.setattr(hddolby, "RequestUtils", get_client)
    result = iyuu.iyuu_download_torrent(
        plugin, seed, service, "/seed", "", source_hash="mother", site_info=config,
        source_name=source, wait_for_hddolby=wait_for_request, cooldown_hddolby=cooldowns.append,
    )

    assert result is (outcome == "matching")
    assert len(additions) == int(outcome == "matching")
    assert browse_calls == [{"domain": "uhddolby.com", "page": 0}]
    assert not legacy_downloads and not plugin._iyuu_permanent_error_caches
    assert bool(plugin._iyuu_error_caches) == (outcome in {"invalid_torrent", "no_ticket", "rate_limited"})
    if outcome in ("no_ticket", "stop_before_get"):
        assert not download_calls and not closed
    else:
        assert download_calls == [("https://www.uhddolby.com/download.php", {
            "params": {"id": "36577", "downhash": "test-ticket"}, "allow_redirects": False})]
        assert closed == [True]
    assert cooldowns == ([720] if outcome == "rate_limited" else [])


def test_hddolby_legacy_target_error_cache_cannot_block_new_transport(monkeypatch, hddolby_case):
    plugin, service, config, seed, source, _, _, _ = hddolby_case
    plugin._iyuu_error_caches = [seed["info_hash"], "old-other-site"]
    plugin._iyuu_success_caches = []
    plugin.iyuu_helper = SimpleNamespace(
        get_seed_info=lambda _: ({"mother": {"torrent": [seed, {"sid": 2, "torrent_id": 5, "info_hash": "old-other-site"}]}}, ""),
        get_torrent_url=lambda sid: (config["url"] if sid == 105 else "https://www.hxpt.org/", None),
    )
    monkeypatch.setattr(iyuu, "load_iyuu_site_directory", lambda: lambda url: (
        config if url == config["url"] else site("hxpt"), "",
    ))
    calls = []
    iyuu.iyuu_seed_torrents(plugin, [{"hash": "mother", "source_name": source}], service,
                          candidate_handler=lambda candidate, *_: calls.append(candidate))
    assert calls == [seed] and plugin._iyuu_error_caches == [seed["info_hash"], "old-other-site"]


def test_hddolby_masks_ticket_but_keeps_identity():
    value = "https://www.uhddolby.com/download.php?id=36577&downhash=test-ticket"
    assert mask_sensitive_url(value) == "https://www.uhddolby.com/download.php?id=36577&downhash=***"


@pytest.mark.parametrize("outcome", ["matching", "mismatch", "not_found", "cancelled"])
def test_hddolby_latest_ticket_fetches_target_id_without_title(monkeypatch, hddolby_case, outcome):
    """从最新列表取到本站票据后按目标编号取种，始终核验 hash 和停止信号。"""
    plugin, service, config, seed, _source, content, legacy, additions = hddolby_case
    if outcome == "mismatch":
        seed["info_hash"] = "1" * 40
    browse_calls, downloads, closed = [], [], []
    budget = iter([True, outcome != "cancelled"])

    def browse(**kwargs):
        """最新列表只包含另一编号的有效本站票据。"""
        browse_calls.append(kwargs)
        return [SimpleNamespace(enclosure="https://www.uhddolby.com/download.php?id=221310&downhash=test-account-ticket")]

    @contextmanager
    def stream(url, **kwargs):
        """直接取目标编号，不添加提供票据的其他种子。"""
        downloads.append((url, kwargs))
        yield SimpleNamespace(status_code=404 if outcome == "not_found" else 200,
                              headers={}, iter_content=lambda **_: iter([content]))

    def make_client(**kwargs):
        """确认票据下载没有携带 API Key 或 Cookie。"""
        assert "headers" not in kwargs and "cookies" not in kwargs
        return SimpleNamespace(get_stream=stream, close=lambda: closed.append(True))

    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: SimpleNamespace(browse=browse))
    monkeypatch.setattr(hddolby, "RequestUtils", make_client)
    result = iyuu.iyuu_download_torrent(
        plugin, seed, service, "/seed", "", source_hash="mother", site_info=config,
        source_name="", wait_for_hddolby=lambda: next(budget),
    )
    assert result is (outcome == "matching")
    assert len(additions) == int(outcome == "matching") and not legacy
    assert browse_calls == [{"domain": "uhddolby.com", "page": 0}]
    if outcome == "cancelled":
        assert not downloads and not closed
    else:
        assert downloads == [("https://www.uhddolby.com/download.php", {
            "params": {"id": "36577", "downhash": "test-account-ticket"}, "allow_redirects": False})]
        assert closed == [True]


@pytest.mark.parametrize("url", [
    "https://evil.invalid/download.php?id=7&downhash=ticket",
    "http://www.uhddolby.com/download.php?id=7&downhash=ticket",
    "https://www.uhddolby.com:8443/download.php?id=7&downhash=ticket",
    "https://user@www.uhddolby.com/download.php?id=7&downhash=ticket",
    "https://www.uhddolby.com/download.php?id=7&downhash=ticket#fragment",
    "https://www.uhddolby.com/details.php?id=7&downhash=ticket",
    "https://www.uhddolby.com/download.php?id=7&id=8&downhash=ticket",
    "https://www.uhddolby.com/download.php?downhash=ticket",
    "https://www.uhddolby.com/download.php?id=0&downhash=ticket",
    "https://www.uhddolby.com/download.php?id=7&downhash=ticket&downhash=other",
    "https://www.uhddolby.com/download.php?id=7&downhash=null",
    "https://www.uhddolby.com/download.php?id=7&downhash=%0A",
])
def test_hddolby_reusable_ticket_rejects_unsafe_source_link(url):
    """编号直取也只接受本站明确、非空且无歧义的合法票据来源。"""
    assert hddolby._download_parameters([SimpleNamespace(enclosure=url)], "36577") is None


def test_hddolby_exact_ticket_precedes_reusable_ticket():
    """列表同时出现目标编号时，优先使用它自身的有效票据。"""
    links = [SimpleNamespace(enclosure="https://www.uhddolby.com/download.php?id=221310&downhash=donor-ticket"),
             SimpleNamespace(enclosure="https://www.uhddolby.com/download.php?id=36577&downhash=exact-ticket")]
    assert hddolby._download_parameters(links, "36577") == (
        "https://www.uhddolby.com/download.php", {"id": "36577", "downhash": "exact-ticket"})


@pytest.mark.parametrize("browse_error,reason", [
    (False, "首页列表未返回有效下载票据"),
    (True, "首页列表获取失败"),
])
def test_hddolby_missing_ticket_ends_attempt_without_search(monkeypatch, hddolby_case, browse_error, reason):
    """母种即使带有可搜索的片名，取票失败也只请求一次首页。"""
    _plugin, _service, config, seed, source, _content, _legacy, _additions = hddolby_case
    calls = []

    def browse(**kwargs):
        calls.append(kwargs)
        if browse_error:
            raise RuntimeError("latest unavailable")
        return []

    monkeypatch.setattr(hddolby, "TorrentsChain", lambda: SimpleNamespace(browse=browse))
    monkeypatch.setattr(hddolby, "RequestUtils", lambda **_: pytest.fail("没有有效票据时不能取种"))
    with pytest.raises(adapter.SiteDownloadError, match=reason) as error:
        hddolby.request_hddolby_iyuu_torrent(config, seed["torrent_id"], source, lambda: True)
    assert error.value.cooldown == (300 if browse_error else 0)
    assert calls == [{"domain": "uhddolby.com", "page": 0}]


def test_fetch_error_exposes_typed_receipt_without_changing_boolean_contract(monkeypatch):
    """实际取种失败的 403 保留为获取阶段原因，不臆断认证失效。"""
    from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture
    plugin, service, config, _downloads, additions = runtime_case(monkeypatch, "piggo", "HTTP 403")
    with capture() as outcome:
        accepted = iyuu.iyuu_download_torrent(plugin, {"sid": 1, "torrent_id": 29664, "info_hash": TARGET_HASH},
                                             service, "/seed", "", source_hash="mother", site_info=config)
    assert accepted is False and not additions
    assert outcome["state"] == "failed" and outcome["stage"] == "fetch"
    assert outcome["reason_code"] == "site_forbidden"
    assert outcome["cause_category"] == "unknown" and outcome["http_status"] == 403
    assert "HTTP 403" in outcome["message"] and outcome["retry_at"] is not None


def test_wrong_torrent_cannot_reach_submission(monkeypatch):
    from app.plugins.downloadmanagerlocal.model.reseed_outcome import capture

    plugin, service, config, downloads, additions = runtime_case(monkeypatch, "hxpt")
    monkeypatch.setattr(iyuu, "torrent_info_hash", lambda _: "b" * 40)
    with capture() as outcome:
        accepted = iyuu.iyuu_download_torrent(
            plugin, {"sid": 1, "torrent_id": 29664, "info_hash": TARGET_HASH}, service, "/seed", "",
            source_hash="mother", site_info=config,
        )
    assert accepted is False
    assert len(downloads) == 1 and not additions
    assert outcome["reason_code"] == "torrent_hash_mismatch"
