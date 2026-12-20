"""IYUU 失败缓存的时间索引；与原列表一起保存，兼容旧版缓存格式。"""

import hashlib
import json
from copy import deepcopy
from math import isfinite
from time import time

from ..model.state import IYUU_FAILURE_CACHE_TIMES_KEY
from ..utils.config import safe_int
from ..utils.indexed_cache import ensure_iyuu_indexes
from ..utils.reseed_diagnostics import fields

_KINDS = (
    ("transient", "_iyuu_error_caches", "_iyuu_retry_hours", 24, 3600, 8760),
    (
        "permanent",
        "_iyuu_permanent_error_caches",
        "_iyuu_permanent_retry_days",
        7,
        86400,
        365,
    ),
)


def cache_times(plugin):
    """仅保留当前失败列表的时间索引，不在初始化或普通保存时重计时。"""
    raw = getattr(plugin, "_iyuu_failure_cache_times", {})
    raw = raw if isinstance(raw, dict) else {}
    result = {}
    for kind, attr, *_ in _KINDS:
        times = raw.get(kind)
        times = times if isinstance(times, dict) else {}
        result[kind] = {
            key: deepcopy(times[key])
            for key in getattr(plugin, attr, [])
            if isinstance(key, str) and key in times
        }
    if isinstance(raw.get("details"), dict):
        result["details"] = deepcopy(dict(list(raw["details"].items())[-10000:]))
    return result


def remember_failure(plugin, info_hash, *, permanent=False, site=None, diagnostics=None):
    """由调用方持实例锁并检查停止代次；实际重试再次失败才刷新时间。"""
    ensure_iyuu_indexes(plugin)
    if not isinstance(info_hash, str) or not info_hash:
        return None
    # This cache is instance-owned mutable runtime state. Updating its bounded
    # indexes in place avoids cloning every existing hash and diagnostic on
    # each new failure in a large library.
    times = getattr(plugin, "_iyuu_failure_cache_times", None)
    if not isinstance(times, dict):
        times = {}
        plugin._iyuu_failure_cache_times = times
    for cache_kind, *_ in _KINDS:
        if not isinstance(times.get(cache_kind), dict):
            times[cache_kind] = {}
    if diagnostics is not None:
        detail = fields(diagnostics)
        reason = diagnostics.get("reason_code", "torrent_fetch_failed")
        previous = times.get("details", {}).get(info_hash, {})
        fingerprint = site_fingerprint(site) if site else ""
        same = (previous.get("reason_code") == reason
                and previous.get("http_status") == detail["http_status"]
                and previous.get("site_fingerprint", "") == fingerprint)
        streak = min(10000, safe_int(previous.get("streak", 0), 0, 0, 10000) + 1) if same else 1
        permanent = permanent or detail["cause_category"] == "not_applicable" or (
            reason == "torrent_unavailable" and detail["http_status"] in (404, 410) and streak >= 2
        )
        detail.update(reason_code=reason, streak=streak, site_fingerprint=fingerprint)
        details = times.get("details")
        if not isinstance(details, dict):
            details = {}
            times["details"] = details
        details[info_hash] = detail
        while len(details) > 10000:
            del details[next(iter(details))]
    kind, attr, *_ = _KINDS[int(permanent)]
    values = getattr(plugin, attr)
    if info_hash not in values:
        values.append(info_hash)
    evicted = values[:-10000]
    if evicted:
        del values[:-10000]
    for key in evicted:
        if isinstance(key, str) and key not in values:
            times[kind].pop(key, None)
    times[kind][info_hash] = time()
    other_kind, other_attr, *_ = _KINDS[int(not permanent)]
    other = getattr(plugin, other_attr)
    if info_hash in other:
        other.remove(info_hash)
    times[other_kind].pop(info_hash, None)
    plugin._iyuu_failure_cache_times = times
    return failure_entry(plugin, info_hash, site)


def site_fingerprint(site):
    """只持久化不可逆摘要；字段值及带凭据 URL 永不进入缓存。"""
    values = {key: site.get(key) for key in (
        "id", "is_active", "enabled", "url", "domain", "query_path", "interval",
        "cookie", "apikey", "token", "passkey", "rss", "proxy",
    )}
    return hashlib.sha256(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()[:32]


def failure_entry(plugin, key, site=None):
    """在候选入口校验当前配置指纹，保留过期元数据用于连续同因计数。"""
    ensure_iyuu_indexes(plugin)
    times = getattr(plugin, "_iyuu_failure_cache_times", {})
    times = times if isinstance(times, dict) else {}
    details = times.get("details")
    detail = details.get(key, {}) if isinstance(details, dict) else {}
    detail = detail if isinstance(detail, dict) else {}
    cached_failure = any(key in getattr(plugin, attr) for _, attr, *_ in _KINDS)
    revalidate_site = detail.get("cause_category") in {"configuration", "unknown"} or str(key).startswith("pieces::")
    if site is not None and cached_failure and revalidate_site \
            and detail.get("site_fingerprint") != site_fingerprint(site):
        times = cache_times(plugin)
        details = times.setdefault("details", {})
        for kind, attr, *_ in _KINDS:
            values = getattr(plugin, attr)
            if key in values:
                values.remove(key)
            times[kind].pop(key, None)
        details.pop(key, None)
        plugin._iyuu_failure_cache_times = times
        return None
    for kind, attr, setting, default, unit, maximum in _KINDS:
        if key not in getattr(plugin, attr):
            continue
        ttl = safe_int(getattr(plugin, setting, default), default, 1, maximum) * unit
        stamps = times.get(kind)
        stamp = stamps.get(key) if isinstance(stamps, dict) else None
        retry_at = stamp + ttl if type(stamp) in (int, float) and isfinite(stamp) else None
        if getattr(plugin, "_iyuu_retry_failed", True) and retry_at is not None and retry_at <= time():
            continue
        return {**fields(detail), "retry_at": retry_at}
    return None


def expire_failures(plugin):
    """正式轮开始时迁移旧时间、释放到期项；持久化失败则保留运行缓存。"""
    now = time()
    times = cache_times(plugin)
    original_times = deepcopy(times)
    enabled = getattr(plugin, "_iyuu_retry_failed", True)
    replacements = {}
    removed = 0
    for kind, attr, setting, default, unit, maximum in _KINDS:
        ttl = safe_int(getattr(plugin, setting, default), default, 1, maximum) * unit
        retained = []
        for key in getattr(plugin, attr, []):
            if not isinstance(key, str):
                retained.append(key)
                continue
            stamp = times[kind].get(key)
            if (
                isinstance(stamp, bool)
                or not isinstance(stamp, (int, float))
                or not 0 < stamp <= now
                or not isfinite(stamp)
            ):
                stamp = now
            if enabled and now - stamp >= ttl:
                times[kind].pop(key, None)
                removed += 1
            else:
                retained.append(key)
                times[kind][key] = stamp
        replacements[attr] = retained

    if not removed and times == original_times:
        return 0
    config = plugin.get_config()
    if not isinstance(config, dict):
        raise TypeError("读取插件配置失败，已保留 IYUU 失败缓存")
    config = dict(config)
    config.update(
        {attr.removeprefix("_"): values for attr, values in replacements.items()}
    )
    config[IYUU_FAILURE_CACHE_TIMES_KEY] = times
    if plugin.update_config(config=config) is False:
        raise RuntimeError("保存失败缓存时间失败，已保留原缓存")
    for attr, values in replacements.items():
        getattr(plugin, attr)[:] = values
    plugin._iyuu_failure_cache_times = times
    return removed
