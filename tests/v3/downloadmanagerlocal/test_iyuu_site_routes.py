"""IYUU 目录对应与取种路径回归。"""

from contextlib import contextmanager
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from app.plugins.downloadmanagerlocal.adapter import iyuu_download as route
from app.plugins.downloadmanagerlocal.adapter import moviepilot
from app.plugins.downloadmanagerlocal.service import iyuu


def test_alias_maps_to_unique_configured_site_and_never_matches_by_name(monkeypatch):
    templates = {
        "m-team.cc": {"id": "mteam", "url": "https://xp.m-team.io/"},
        "m-team.io": {"id": "mteam", "url": "https://xp.m-team.io/"},
        "u2.dmhy.org": {"id": "U2", "url": "https://u2.dmhy.org/"},
        "dmhy.org": {"id": "dmhy", "url": "https://dmhy.org/"},
    }
    rows = [
        {"id": 27, "url": "https://xp.m-team.io/", "domain": "m-team.io", "name": "馒头"},
        {"id": 28, "url": "https://dmhy.org/", "domain": "dmhy.org", "name": "幼儿园"},
    ]
    monkeypatch.setattr(moviepilot, "SitesHelper", lambda: SimpleNamespace(
        get_indexsites=lambda: templates, get_indexer=lambda _: {},
    ))
    monkeypatch.setattr(moviepilot, "list_site_dicts", lambda: rows)
    monkeypatch.setattr(moviepilot, "get_url_domain", lambda url: urlsplit(url).hostname)
    resolve = moviepilot.load_iyuu_site_directory()
    assert resolve("api.m-team.cc")[0]["id"] == 27
    assert resolve("u2.dmhy.org") == (None, "site_unconfigured")
    assert resolve("unknown.dmhy.org") == (None, "site_unmapped")
    rows.append({**rows[0], "id": 29})
    assert moviepilot.load_iyuu_site_directory()("api.m-team.cc") == (None, "site_ambiguous")


def test_cookie_route_omits_only_absent_key_and_never_appends_https_flag():
    site = {"url": "https://example.invalid/", "cookie": "test-cookie"}
    result = iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site, "download.php?id={}&passkey={passkey}&from=rss")
    assert parse_qs(urlsplit(result).query) == {"id": ["5"], "from": ["rss"]}


def test_download_route_cannot_send_site_credentials_to_absolute_template(monkeypatch):
    site = {"url": "https://example.invalid/", "cookie": "test-cookie", "passkey": "test-key"}
    monkeypatch.setattr(route, "RequestUtils", lambda **_: pytest.fail("不应联网"))
    assert not iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site, "https://other.invalid/download.php?id={}&passkey={passkey}")


def test_details_route_uses_catalog_id_and_rejects_cross_origin_links(monkeypatch):
    site = {"url": "https://example.invalid/", "cookie": "test-cookie"}
    helper = SimpleNamespace(get_site_info=lambda sid: {"details_page": "/detail/{}"})
    plugin = SimpleNamespace(iyuu_helper=helper)

    @contextmanager
    def request(**kwargs):
        assert kwargs == {"method": "GET", "url": "https://example.invalid/detail/5", "allow_redirects": False}
        yield SimpleNamespace(status_code=200, content=(
            b'<a href="https://unrelated.invalid/download.php?id=5">bad</a>'
            b'<a href="/download.php?id=5&amp;sign=example-signature">ok</a>'
        ))

    monkeypatch.setattr(route, "RequestUtils", lambda **_: SimpleNamespace(response_manager=request, close=lambda: None))
    assert iyuu.iyuu_get_download_url(
        plugin, {"sid": 2, "torrent_id": 5}, site, "download.php?id={}&hash={hash}",
    ) == "https://example.invalid/download.php?id=5&sign=example-signature"


def test_mteam_uses_configured_site_and_known_host_recipe(monkeypatch):
    from app.modules.indexer.spider import mtorrent

    def build(indexer):
        assert indexer["api_domain"] == "api.m-team.io"
        return SimpleNamespace(get_download_url=lambda identity: ("recipe:" + identity))

    monkeypatch.setattr(mtorrent, "MTorrentSpider", build)
    site = {"url": "https://xp.m-team.io/", "apikey": "test-key", "_iyuu_index_id": "mteam"}
    assert iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site, "api/torrent/genDlToken") == "recipe:5"
    site["url"] = "https://api.m-team.io.unrelated.invalid/"
    assert not iyuu.iyuu_get_download_url(None, {"torrent_id": 5}, site, "api/torrent/genDlToken")


def test_rss_and_passkey_stay_in_their_original_url_field():
    site = {"url": "https://example.invalid/", "rss": "https://example.invalid/rss/12.example123",
            "passkey": "test%&key", "cookie": "test-cookie"}
    assert route.direct_url(site, "/torrents/download/{}.{rsskey}", "5") == (
        "https://example.invalid/torrents/download/5.example123", False,
    )
    address, cookie = route.direct_url(site, "/download.php?id={}&passkey={passkey}", "5")
    assert parse_qs(urlsplit(address).query) == {"id": ["5"], "passkey": ["test%&key"]}
    assert cookie is False
