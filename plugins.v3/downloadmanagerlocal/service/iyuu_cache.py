"""IYUU 失败缓存的时间索引；与原列表一起保存，兼容旧版缓存格式。"""

from copy import deepcopy
from math import isfinite
from time import time

from ..model.state import IYUU_FAILURE_CACHE_TIMES_KEY
from ..utils.config import safe_int
from ..utils.indexed_cache import ensure_iyuu_indexes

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
    return result


def remember_failure(plugin, info_hash, *, permanent=False):
    """由调用方持实例锁并检查停止代次；实际重试再次失败才刷新时间。"""
    ensure_iyuu_indexes(plugin)
    kind, attr, *_ = _KINDS[int(permanent)]
    values = getattr(plugin, attr)
    if info_hash not in values:
        values.append(info_hash)
    evicted = values[:-10000]
    if evicted:
        del values[:-10000]
    times = getattr(plugin, "_iyuu_failure_cache_times", {})
    if not isinstance(times, dict):
        times = {}
    for cache_kind, *_ in _KINDS:
        if not isinstance(times.get(cache_kind), dict):
            times[cache_kind] = {}
    for key in evicted:
        if isinstance(key, str) and key not in values:
            times[kind].pop(key, None)
    times[kind][info_hash] = time()
    plugin._iyuu_failure_cache_times = times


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
