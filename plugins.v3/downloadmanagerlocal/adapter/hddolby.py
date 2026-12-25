"""使用杜比站点下载票据按 IYUU 指定编号取种。"""

import re
from urllib.parse import parse_qs, urlsplit

from app.chain.torrents import TorrentsChain
from app.sdk.config import settings
from app.sdk.network import RequestUtils

from .moviepilot import SiteDownloadError, response_error

_HOSTS = {"uhddolby.com", "www.uhddolby.com"}
_MAX_TORRENT_BYTES = 16 * 1024 * 1024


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


def _download_parameters(torrents, identity: str):
    """优先选择同编号票据，否则复用本站票据并固定目标编号。"""
    reusable = None
    for torrent in torrents or ():
        parts = _https_site_url(str(getattr(torrent, "enclosure", "") or ""))
        if not parts or parts.path != "/download.php":
            continue
        try:
            query = parse_qs(parts.query, max_num_fields=12)
        except ValueError:
            continue
        source_ids = query.get("id", [])
        tickets = query.get("downhash", [])
        if (
            len(source_ids) == 1
            and re.fullmatch(r"[1-9][0-9]{0,17}", source_ids[0])
            and len(tickets) == 1
            and 0 < len(tickets[0]) <= 2048
            and tickets[0].casefold() not in {"none", "null"}
            and tickets[0].isprintable()
        ):
            parameters = (
                parts._replace(query="").geturl(),
                {
                    "id": identity,
                    "downhash": tickets[0],
                },
            )
            if source_ids == [identity]:
                return parameters
            if reusable is None:
                reusable = parameters
    return reusable


def _blocked_request(stop_reason):
    """把调用方提供的停止/冷却原因转成可落盘的结构化结果。"""
    reason = stop_reason() if callable(stop_reason) else ""
    if reason in {"stopped", "site_wait"}:
        message = "任务已停止，未继续处理" if reason == "stopped" else "站点正在冷却"
        raise SiteDownloadError(message, 0, reason_code=reason, cause_category="deferred")


def request_hddolby_iyuu_torrent(
    site: dict, torrent_id, source_name: str, may_request, *, stop_reason=None
) -> bytes | None:
    """用本站最新票据按编号取种，保留调用签名以兼容现有调用方。"""
    source = _https_site_url(str(site.get("url") or ""))
    if not source or source.query or not str(site.get("apikey") or "").strip():
        raise SiteDownloadError("杜比取种需要已配置 API Key 的 HTTPS 站点", 300,
                                reason_code="site_credentials", cause_category="configuration")
    identity = str(torrent_id)
    if not re.fullmatch(r"[1-9][0-9]{0,17}", identity):
        raise SiteDownloadError("杜比站内种子编号无效", 0)
    if not may_request():
        return _blocked_request(stop_reason)
    chain = TorrentsChain()
    try:
        latest = chain.browse(domain="uhddolby.com", page=0)
    except (RuntimeError, OSError, ValueError, TimeoutError):
        raise SiteDownloadError("杜比 API 首页列表获取失败", 300, reason_code="site_unavailable") from None
    parameters = _download_parameters(latest, identity)
    if not parameters:
        raise SiteDownloadError("杜比 API 首页列表未返回有效下载票据", 0,
                                reason_code="download_ticket_missing", cause_category="unknown")
    if not may_request():
        return _blocked_request(stop_reason)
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
                raise SiteDownloadError("杜比种子下载无响应", 300, reason_code="site_unavailable")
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
                prefix = bytearray()
                for chunk in response.iter_content(chunk_size=4096):
                    prefix.extend(chunk[:65536 - len(prefix)])
                    if len(prefix) >= 65536:
                        break
                raise response_error(bytes(prefix), response.status_code, delay)
            content = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                content.extend(chunk)
                if len(content) > _MAX_TORRENT_BYTES:
                    raise SiteDownloadError("杜比返回的种子文件超过大小限制", 0)
            error = response_error(bytes(content), response.status_code)
            if error.response_kind != "torrent":
                raise error
            return bytes(content)
    except (OSError, TimeoutError):
        raise SiteDownloadError("杜比种子下载连接中断", 300, reason_code="site_unavailable") from None
    finally:
        client.close()
