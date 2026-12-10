"""HTTP 响应头的无状态解析。"""

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def retry_after_seconds(headers: dict, default: int = 300) -> int:
    """解析限流响应头，兼容秒数、HTTP 日期和重置时间戳。"""
    raw = str(headers.get("Retry-After") or "").strip()
    try:
        if raw.isdecimal():
            return max(1, int(raw))
        if raw:
            return max(1, int((parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds()))
        reset = float(headers.get("X-RateLimit-Reset") or 0)
        if reset > time.time():
            return max(1, int(reset - time.time()))
    except (ValueError, TypeError, OverflowError):
        pass
    return default
