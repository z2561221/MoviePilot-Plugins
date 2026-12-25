"""敏感信息脱敏工具。"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SENSITIVE_QUERY_KEYS = {
    "apikey",
    "api_key",
    "auth",
    "authkey",
    "downhash",
    "passkey",
    "rsskey",
    "token",
    "uid",
    "cookie",
    "cookies",
    "session",
    "sessionid",
    "session_id",
    "access_token",
    "refresh_token",
    "password",
    "authorization",
}


def sanitize_error(value, limit: int = 1000) -> str:
    """在日志、持久化和响应边界隐藏认证信息及服务地址。"""
    text = str(value or "")
    text = re.sub(r"https?://[^\s<>\"']+", "[地址已隐藏]", text, flags=re.IGNORECASE)
    text = re.sub(r"(?i)\b(cookie|authorization)\b[\"']?\s*[:=][^\r\n]*", r"\1=[已隐藏]", text)
    text = re.sub(
        r"(?i)\b(passkey|api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|secret)"
        r"[\"']?\s*[:=]\s*[\"']?[^\s,，;\"'}]+",
        r"\1=[已隐藏]", text,
    )
    text = re.sub(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\w.])", "[地址已隐藏]", text)
    text = re.sub(r"\[[0-9a-fA-F:]+\](?::\d+)?", "[地址已隐藏]", text)
    return re.sub(r"[\x00-\x1f\x7f]", " ", text)[:limit]


def mask_sensitive_url(url: str) -> str:
    """隐藏下载配方中的认证配置和 URL 查询参数中的 PT 私密令牌。"""
    if not url:
        return url
    prefix = ""
    value = str(url)
    if value.startswith("["):
        end = value.find("]")
        if end < 0:
            return "[下载配方已隐藏]"
        prefix, value = "[下载配方已隐藏]", value[end + 1:]
    try:
        parts = urlsplit(value)
    except ValueError:
        return prefix + "[地址无法解析]"
    if not parts.query:
        return prefix + value
    masked = []
    changed = False
    for key, query_value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in SENSITIVE_QUERY_KEYS:
            masked.append((key, "***"))
            changed = True
        else:
            masked.append((key, query_value))
    if not changed:
        return prefix + value
    return prefix + urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(masked, doseq=True, safe="*"), parts.fragment))
