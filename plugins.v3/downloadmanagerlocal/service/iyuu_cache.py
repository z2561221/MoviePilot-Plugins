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
    ("transient", "_iyuu_error_caches"),
    ("permanent", "_iyuu_permanent_error_caches"),
)

_TIERS = (
    ("_iyuu_retry_hours", 24, 3600, 8760),
    ("_iyuu_second_retry_days", 3, 86400, 365),
    ("_iyuu_permanent_retry_days", 7, 86400, 365),
    ("_iyuu_fourth_retry_days", 30, 86400, 365),
)


def _policy(detail, reason):
    """只把资源失效计入停试次数；限流、登录页和接口故障不作删种证据。"""
    if detail["cause_category"] == "configuration" or detail["response_kind"] == "html_login":
        return "configuration"
    if detail["cause_category"] == "transient" or detail["response_kind"] == "html_waf":
        return "temporary"
    if reason in {"torrent_unavailable", "torrent_deleted"} and (
        detail["cause_category"] == "not_applicable" or detail["http_status"] in (404, 410)
    ):
        return "missing"
    return "temporary"


def _retry_delay(plugin, kind, detail):
    """旧缓存继续使用原档位，只有新失败适用阶梯。None 表示等待人工恢复。"""
    if detail.get("policy"):
        count = safe_int(detail.get("streak"), 1, 1, 10000)
        if detail["policy"] == "configuration" or (detail["policy"] == "missing" and count >= 5):
            return None
        setting, default, unit, maximum = _TIERS[min(count, len(_TIERS)) - 1]
    else:
        setting, default, unit, maximum = _TIERS[2 if kind == "permanent" else 0]
    return safe_int(getattr(plugin, setting, default), default, 1, maximum) * unit


def forget_failure(plugin, key):
    """目标已恢复或站点配置已变化，下一次失败从首档开始。"""
    times = getattr(plugin, "_iyuu_failure_cache_times", None)
    if not isinstance(times, dict):
        return
    for kind, attr in _KINDS:
        values = getattr(plugin, attr, [])
        if key in values:
            values.remove(key)
        if isinstance(times.get(kind), dict):
            times[kind].pop(key, None)
    for bucket in ("details", "holds"):
        if isinstance(times.get(bucket), dict):
            times[bucket].pop(key, None)


def _held(times, key):
    holds = times.get("holds")
    detail = holds.get(key) if isinstance(holds, dict) else None
    return detail if isinstance(detail, dict) and detail.get("policy") in {"missing", "configuration"} else {}


def cache_times(plugin):
    """仅保留当前失败列表的时间索引，不在初始化或普通保存时重计时。"""
    raw = getattr(plugin, "_iyuu_failure_cache_times", {})
    raw = raw if isinstance(raw, dict) else {}
    result = {}
    for kind, attr in _KINDS:
        times = raw.get(kind)
        times = times if isinstance(times, dict) else {}
        result[kind] = {
            key: deepcopy(times[key])
            for key in getattr(plugin, attr, [])
            if isinstance(key, str) and key in times
        }
    for bucket in ("details", "holds"):
        if isinstance(raw.get(bucket), dict):
            result[bucket] = deepcopy(dict(list(raw[bucket].items())[-10000:]))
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
        details = times.get("details")
        if not isinstance(details, dict):
            details = times["details"] = {}
        previous = details.pop(info_hash, {}) or _held(times, info_hash)
        if not isinstance(previous, dict):
            previous = {}
        fingerprint = site_fingerprint(site) if site else ""
        policy = _policy(detail, reason)
        same = previous.get("site_fingerprint", "") == fingerprint and (
            previous.get("policy") == policy if previous.get("policy") else
            previous.get("reason_code") == reason and previous.get("http_status") == detail["http_status"]
        )
        streak = min(10000, safe_int(previous.get("streak", 0), 0, 0, 10000) + 1) if same else 1
        permanent = permanent or policy == "missing" and streak >= 2
        detail.update(reason_code=reason, streak=streak, policy=policy, site_fingerprint=fingerprint)
        # 普通冷却项轮转时，等待配置和停止重试的记录独立保留。
        holds = times.get("holds")
        if isinstance(holds, dict):
            holds.pop(info_hash, None)
        if _retry_delay(plugin, "", detail) is None:
            if not isinstance(holds, dict):
                holds = times["holds"] = {}
            holds[info_hash] = detail
            while len(holds) > 10000:
                del holds[next(iter(holds))]
        details[info_hash] = detail
        while len(details) > 10000:
            del details[next(iter(details))]
    kind, attr = _KINDS[int(permanent)]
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
    other_kind, other_attr = _KINDS[int(not permanent)]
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
    held = _held(times, key)
    detail = held or (detail if isinstance(detail, dict) else {})
    cached_failure = held or any(key in getattr(plugin, attr) for _, attr in _KINDS)
    revalidate_site = (detail.get("cause_category") in {"configuration", "unknown"}
                       or detail.get("policy") == "configuration" or str(key).startswith("pieces::"))
    if site is not None and cached_failure and revalidate_site \
            and detail.get("site_fingerprint") != site_fingerprint(site):
        forget_failure(plugin, key)
        return None
    for kind, attr in _KINDS:
        if not held and key not in getattr(plugin, attr):
            continue
        ttl = _retry_delay(plugin, kind, detail)
        stamps = times.get(kind)
        stamp = stamps.get(key) if isinstance(stamps, dict) else None
        retry_at = None
        if ttl is None:
            state = "configuration" if detail["policy"] == "configuration" else "stopped"
        elif not getattr(plugin, "_iyuu_retry_failed", True):
            state = "disabled"
        else:
            state = "scheduled"
            if type(stamp) in (int, float) and 0 < stamp < 1e12 and isfinite(stamp):
                retry_at = stamp + ttl
                if retry_at <= time():
                    continue
        return {**fields(detail), "retry_at": retry_at, "retry_state": state,
                "failure_count": safe_int(detail.get("streak"), 0, 0, 10000)}
    return None


def expire_failures(plugin):
    """正式轮开始时迁移旧时间、释放到期项；持久化失败则保留运行缓存。"""
    now = time()
    times = cache_times(plugin)
    original_times = deepcopy(times)
    enabled = getattr(plugin, "_iyuu_retry_failed", True)
    replacements = {}
    removed = 0
    for kind, attr in _KINDS:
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
            detail = _held(times, key) or times.get("details", {}).get(key)
            ttl = _retry_delay(plugin, kind, detail if isinstance(detail, dict) else {})
            if enabled and ttl is not None and now - stamp >= ttl:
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
