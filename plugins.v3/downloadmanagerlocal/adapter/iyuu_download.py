"""IYUU 模板的取种方式及本站链接边界。"""

import re
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from app.sdk.config import settings
from app.sdk.network import RequestUtils
from lxml import etree

from .moviepilot import SiteDownloadError, response_error

_FIELDS = re.compile(r"\{(\w*)\}")
_PAGE_FIELDS = {"hash", "downHash", "downhash", "sign", "cuhash", "authkey", "torrent_pass", "torrent_key"}
_PAGE_LIMIT = 4
_DOWNLOAD_LINKS = "//a[@href]/@href | //form[@action]/@action"
_DOWNLOAD_PATH = re.compile(r"(?:^|/)(?:download(?:\.php$|/|$)|dl/)", re.IGNORECASE)


def same_site_url(value: str, base: str) -> str:
    """Accept a URL only on the configured origin."""
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        return ""
    try:
        target = urlsplit(urljoin(base, value))
        origin = urlsplit(base)
        if (target.scheme not in {"http", "https"} or not origin.hostname
                or target.scheme != origin.scheme or target.hostname != origin.hostname
                or target.port != origin.port or target.username is not None
                or target.password is not None or target.fragment):
            return ""
        return target.geturl()
    except ValueError:
        return ""


def torrent_number(value) -> str:
    """Normalize the positive numeric tracker ID before constructing any request."""
    identity = str(value or "")
    if not re.fullmatch(r"[1-9][0-9]{0,17}", identity):
        raise SiteDownloadError("IYUU 站内种子编号无效", 0)
    return identity


def template_kind(template: str) -> str:
    """Choose a path using the IYUU template and recognized API contracts."""
    try:
        parsed = urlsplit(template)
    except ValueError:
        raise SiteDownloadError("IYUU 下载模板无效", 0) from None
    if (parsed.scheme or parsed.netloc or parsed.fragment or "\\" in template
            or not parsed.path or re.search(r"[\x00-\x20]", template)
            or any(part in {".", ".."} for part in parsed.path.split("/"))):
        raise SiteDownloadError("IYUU 下载模板无效", 0)
    if parsed.path.strip("/") == "api/torrent/genDlToken" and not parsed.query:
        return "mteam"
    fields = {field or "id" for field in _FIELDS.findall(template)}
    if not fields:
        raise SiteDownloadError("IYUU 下载模板没有可确认的取种方式", 0)
    if fields & _PAGE_FIELDS:
        return "details"
    return "direct"


def configured_rss_key(site: dict) -> str:
    """Read the configured RSS only when it belongs to the site's known origin."""
    rss = str(site.get("rss") or "").strip()
    if not same_site_url(rss, site["url"]):
        return ""
    parts = urlsplit(rss)
    keys = [value for key, value in parse_qsl(parts.query) if key.casefold() == "rsskey"]
    if match := re.search(r"/rss/\d+\.(\w+)(?:/|$)", parts.path):
        keys.append(match[1])
    return keys[0] if len(keys) == 1 and re.fullmatch(r"[a-zA-Z0-9_-]{6,256}", keys[0]) else ""


def direct_url(site: dict, template: str, identity: str) -> tuple[str, bool]:
    """Expand a direct template with MP's current site configuration."""
    parts = urlsplit(template.replace("{}", "{id}"))
    values = {
        "id": identity,
        "uid": str(site.get("uid") or "").strip(),
        "passkey": str(site.get("passkey") or "").strip(),
        "rsskey": configured_rss_key(site) if "{rsskey}" in template else "",
    }
    use_cookie = bool(site.get("cookie"))

    def replace(match):
        field = match[1]
        if not values.get(field):
            known = field in values
            raise SiteDownloadError("IYUU 下载模板缺少所需站点配置" if known else "IYUU 下载模板含有未知占位符", 0,
                                    reason_code="site_credentials" if known else "adapter_incompatible")
        return values[field]

    path = _FIELDS.sub(lambda match: quote(replace(match), safe=""), parts.path)
    parameters = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if (use_cookie and parts.path.lower().endswith("download.php")
                and key in {"uid", "passkey"} and value == "{" + key + "}" and not values[key]):
            continue
        parameters.append((key, _FIELDS.sub(replace, value)))
    url = same_site_url(urlunsplit(("", "", path, urlencode(parameters), "")), site["url"].rstrip("/") + "/")
    if not url or re.search(r"[{}]", url):
        raise SiteDownloadError("IYUU 下载模板含有未识别的占位符", 0)
    return url, use_cookie and not (("{passkey}" in template and values["passkey"]) or "{rsskey}" in template)


def _download_link(url: str) -> bool:
    parts = urlsplit(url)
    return bool(_DOWNLOAD_PATH.search(parts.path) or (
        parts.path.lower().endswith("/torrents.php") and ("action", "download") in parse_qsl(parts.query)
    ))


def detail_urls(site: dict, detail_template: str, identity: str, may_request) -> list[str]:
    """Read the target's details and return a bounded set of same-origin download links."""
    template = detail_template or "details.php?id={id}&hit=1"
    try:
        parts = urlsplit(template)
    except ValueError:
        raise SiteDownloadError("IYUU 详情页模板无效", 0) from None
    path = template.replace("{}", identity).replace("{id}", identity)
    if parts.scheme or parts.netloc or re.search(r"[{}]", path) or path == template:
        raise SiteDownloadError("IYUU 详情页模板无效", 0)
    page = same_site_url(path, site["url"].rstrip("/") + "/")
    if not page:
        raise SiteDownloadError("IYUU 详情页地址不在本站", 0)
    if not may_request():
        raise SiteDownloadError("站点正在冷却", 0)
    client = RequestUtils(cookies=site.get("cookie"), ua=site.get("ua") or settings.USER_AGENT,
                          proxies=settings.PROXY if site.get("proxy") else None, timeout=15)
    try:
        with client.response_manager(method="GET", url=page, allow_redirects=False) as response:
            if response is None:
                raise SiteDownloadError("IYUU 详情页请求无响应", 300, reason_code="site_unavailable")
            if response.status_code != 200:
                raise response_error(response.content, response.status_code)
            error = response_error(response.content, 200)
            if error.response_kind in {"html_login", "html_waf", "html_deleted", "json_error", "empty"}:
                raise error
            document = etree.HTML(response.content)
    finally:
        client.close()
    if document is None:
        return []
    candidates = {}
    for value in document.xpath(_DOWNLOAD_LINKS):
        url = same_site_url(value, page)
        if url and _download_link(url):
            candidates.setdefault(url, None)
            if len(candidates) == _PAGE_LIMIT:
                break
    return list(candidates)
