"""杜比 IYUU 目标种子的 API 查找与下载。"""

import re
from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

from app.chain.torrents import TorrentsChain
from app.sdk.config import settings
from app.sdk.media import MetaInfo
from app.sdk.network import RequestUtils

from .moviepilot import SiteDownloadError

_HOSTS = {"uhddolby.com", "www.uhddolby.com"}
_MAX_TORRENT_BYTES = 16 * 1024 * 1024
_MAX_SEARCH_PAGES = 3


def is_hddolby_iyuu_site(site: dict | None) -> bool:
    """仅匹配杜比新域名，不根据可任意修改的站名路由。"""
    try:
        return urlsplit(str((site or {}).get("url") or "")).hostname in _HOSTS
    except ValueError:
        return False


def _https_site_url(url: str):
    """核验杜比 HTTPS 地址，不允许凭据、片段或其他端口。"""
    try:
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.hostname in _HOSTS
            and parts.port in (443, None)
            and parts.username is None
            and parts.password is None
            and not parts.fragment
        ):
            return parts
    except ValueError:
        return None
    return None


def _clean_display_title(title: str) -> str:
    """移除下载中心展示名末尾的季集和年份，保留片名中的数字。"""
    title = re.sub(r"\s*-\s*S\d{1,2}(?:E\d{1,3})?\s*$", "", title, flags=re.IGNORECASE)
    return re.sub(r"\s*[（(](?:19|20)\d{2}[）)]\s*$", "", title).strip()


def _english_search_term(release: str) -> str:
    """从年份或季号前提取英文发布片名，不依赖可选的元数据解析模块。"""
    parts = re.split(
        r"[.\s_]+(?:S\d{1,2}(?:E\d{1,3})?|(?:19|20)\d{2})(?=[.\s_-]|$)",
        release,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    if len(parts) != 2:
        return ""
    english = re.search(r"[A-Za-z][A-Za-z0-9 ._'’&!,:+\-]*$", parts[0])
    return re.sub(r"[._]+", " ", english[0]).strip() if english else ""


def _search_terms(source_name: str) -> Iterator[str]:
    """优先尝试干净展示名和英文发布片名，最多两个不重复关键词。"""
    name = source_name.strip()
    if not name or len(name) > 512 or not name.isprintable() or "://" in name:
        return
    renamed = re.fullmatch(r"\[\s*(?P<title>[^\]]+)\]\s*-\s*(?P<release>.+)", name)
    display = _clean_display_title(renamed["title"]) if renamed else ""
    release = renamed["release"] if renamed else name
    used = set()
    if 0 < len(display) <= 120:
        used.add(display)
        yield display
    english = _english_search_term(release)
    if 0 < len(english) <= 120 and english not in used:
        used.add(english)
        yield english
        if len(used) == 2:
            return
    try:
        meta = MetaInfo(title=release)
    except RuntimeError:
        return
    for title in (meta.cn_name, meta.en_name, meta.title):
        term = _clean_display_title(title or "")
        if 0 < len(term) <= 120 and term not in used:
            used.add(term)
            yield term
            if len(used) == 2:
                return


def _download_parameters(torrents, identity: str):
    """仅选择本站同编号且下载票据明确的种子链接。"""
    for torrent in torrents or ():
        parts = _https_site_url(str(getattr(torrent, "enclosure", "") or ""))
        if not parts or parts.path != "/download.php":
            continue
        try:
            query = parse_qs(parts.query, max_num_fields=12)
        except ValueError:
            continue
        tickets = query.get("downhash", [])
        if (
            query.get("id") == [identity]
            and len(tickets) == 1
            and 0 < len(tickets[0]) <= 2048
            and tickets[0].casefold() not in {"none", "null"}
            and tickets[0].isprintable()
        ):
            return parts._replace(query="").geturl(), {
                "id": identity,
                "downhash": tickets[0],
            }
    return None


def _page_ids(torrents) -> frozenset[str]:
    """用本站编号识别重复页面，避免站点忽略页码时持续翻页。"""
    identities = set()
    for torrent in torrents or ():
        parts = _https_site_url(str(getattr(torrent, "enclosure", "") or ""))
        if not parts or parts.path != "/download.php":
            continue
        try:
            values = parse_qs(parts.query, max_num_fields=12).get("id", [])
        except ValueError:
            continue
        if len(values) == 1 and re.fullmatch(r"[1-9][0-9]{0,17}", values[0]):
            identities.add(values[0])
    return frozenset(identities)


def request_hddolby_iyuu_torrent(
    site: dict, torrent_id, source_name: str, may_request
) -> bytes | None:
    """用宿主现有站点搜索签出对应编号的种子，不把 API Key 带到下载请求。"""
    source = _https_site_url(str(site.get("url") or ""))
    if not source or source.query or not str(site.get("apikey") or "").strip():
        raise SiteDownloadError("杜比取种需要已配置 API Key 的 HTTPS 站点", 300)
    identity = str(torrent_id)
    if not re.fullmatch(r"[1-9][0-9]{0,17}", identity):
        raise SiteDownloadError("杜比站内种子编号无效", 0)
    chain = TorrentsChain()
    parameters = None
    searched = False
    for term in _search_terms(source_name):
        seen_pages = set()
        for page in range(_MAX_SEARCH_PAGES):
            if not may_request():
                return None
            try:
                results = chain.browse(domain="uhddolby.com", keyword=term, page=page)
            except (RuntimeError, OSError, ValueError):
                raise SiteDownloadError("杜比 API 搜索失败", 300) from None
            searched = True
            parameters = _download_parameters(results, identity)
            if parameters:
                break
            identities = _page_ids(results)
            if not identities or identities in seen_pages:
                break
            seen_pages.add(identities)
        if parameters:
            break
    if not parameters:
        if not searched:
            raise SiteDownloadError("缺少可用于杜比 API 搜索的母种标题", 0)
        raise SiteDownloadError("杜比 API 未返回对应编号的可用下载链接", 0)
    if not may_request():
        return None
    client = RequestUtils(
        ua=site.get("ua") or settings.USER_AGENT,
        verify=True,
        timeout=25,
        proxies=settings.PROXY if site.get("proxy") else None,
        referer=source._replace(path="/").geturl(),
    )
    try:
        with client.get_stream(
            parameters[0], params=parameters[1], allow_redirects=False
        ) as response:
            if response is None:
                raise SiteDownloadError("杜比种子下载无响应", 300)
            if response.status_code != 200:
                delay = (
                    300
                    if response.status_code in (401, 403, 429)
                    or response.status_code >= 500
                    else 0
                )
                retry_after = str(response.headers.get("Retry-After") or "")
                if response.status_code == 429 and re.fullmatch(
                    r"[0-9]{1,7}", retry_after
                ):
                    delay = max(delay, int(retry_after))
                raise SiteDownloadError(
                    f"杜比种子下载返回 HTTP {response.status_code}", delay
                )
            content = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                content.extend(chunk)
                if len(content) > _MAX_TORRENT_BYTES:
                    raise SiteDownloadError("杜比返回的种子文件超过大小限制", 0)
            return bytes(content)
    except OSError:
        raise SiteDownloadError("杜比种子下载连接中断", 300) from None
    finally:
        client.close()
