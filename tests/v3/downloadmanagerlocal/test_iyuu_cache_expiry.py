"""失败缓存到期、迁移与停止保护的行为回归。"""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.service import config as config_service
from app.plugins.downloadmanagerlocal.service import iyuu, iyuu_cache

NOW = 2_000_000_000
TIMES = "iyuu_failure_cache_times"


def owner(config):
    """配置写入使用深拷贝，模拟实例存储与重载隔离。"""
    stored = deepcopy(config)
    plugin = SimpleNamespace(
        _iyuu_error_caches=list(config.get("iyuu_error_caches", [])),
        _iyuu_permanent_error_caches=list(
            config.get("iyuu_permanent_error_caches", [])
        ),
        _iyuu_success_caches=list(config.get("iyuu_success_caches", [])),
        _iyuu_failure_cache_times=deepcopy(config.get(TIMES, {})),
        _transfer_stop_generation=0,
        _iyuu_retry_failed=True,
    )
    plugin.get_config = lambda: deepcopy(stored)

    def save(*, config):
        stored.clear()
        stored.update(deepcopy(config))
        return True

    plugin.update_config = Mock(side_effect=save)
    return plugin, stored


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    """使用固定时钟，不等待真实到期或连接站点。"""
    monkeypatch.setattr(iyuu_cache, "time", lambda: NOW)


def test_exact_expiry_preserves_success_and_business_settings():
    """临时与永久分别遵守边界，其他设置和成功缓存不被清除。"""
    config = {
        "iyuu_error_caches": ["expired", "recent"],
        "iyuu_permanent_error_caches": ["permanent", "not_yet"],
        "iyuu_success_caches": ["seeded"],
        "unknown": {"keep": True},
        TIMES: {
            "transient": {"expired": NOW - 86400, "recent": NOW - 86399},
            "permanent": {"permanent": NOW - 7 * 86400, "not_yet": NOW - 86400},
        },
    }
    plugin, stored = owner(config)
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert plugin._iyuu_error_caches == ["recent"]
    assert plugin._iyuu_permanent_error_caches == ["not_yet"]
    assert plugin._iyuu_success_caches == stored["iyuu_success_caches"] == ["seeded"]
    assert stored["unknown"] == config["unknown"]
    assert stored[TIMES]["transient"] == {"recent": NOW - 86399}


def test_legacy_migration_survives_reload_without_reset(monkeypatch):
    """旧缓存首次正式轮起算，后续重载不会把期限无限推后。"""
    plugin, stored = owner({"iyuu_error_caches": ["old"]})
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert stored[TIMES]["transient"]["old"] == NOW
    monkeypatch.setattr(iyuu_cache, "time", lambda: NOW + 86399)
    reloaded, saved = owner(stored)
    iyuu._prepare_iyuu_caches(reloaded, 0)
    reloaded.update_config.assert_not_called()
    assert saved[TIMES]["transient"]["old"] == NOW
    monkeypatch.setattr(iyuu_cache, "time", lambda: NOW + 86400)
    iyuu._prepare_iyuu_caches(reloaded, 0)
    assert saved["iyuu_error_caches"] == []


def test_disabled_expiry_and_changed_retention_use_original_time():
    """禁用不清，调整保留期按原失败时间算而非保存时间。"""
    plugin, _ = owner(
        {"iyuu_error_caches": ["x"], TIMES: {"transient": {"x": NOW - 86400}}}
    )
    plugin._iyuu_retry_failed = False
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert plugin._iyuu_error_caches == ["x"]
    plugin._iyuu_retry_failed = True
    plugin._iyuu_retry_hours = 48
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert plugin._iyuu_error_caches == ["x"]
    plugin._iyuu_retry_hours = 24
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert plugin._iyuu_error_caches == []


def test_new_failure_and_retried_failure_reset_time(monkeypatch):
    """再次尝试才重新记时，且相邻实例不会共享失败时间。"""
    plugin, stored = owner({})
    other, _ = owner({})
    iyuu._remember_iyuu_failure(plugin, "x", 0)
    iyuu._save_batch_caches(plugin, 0)
    assert stored[TIMES]["transient"]["x"] == NOW
    monkeypatch.setattr(iyuu_cache, "time", lambda: NOW + 86400)
    iyuu._prepare_iyuu_caches(plugin, 0)
    iyuu._remember_iyuu_failure(plugin, "x", 0, permanent=True)
    iyuu._save_batch_caches(plugin, 0)
    assert stored[TIMES] == {"transient": {}, "permanent": {"x": NOW + 86400}}
    assert other._iyuu_failure_cache_times == {}


@pytest.mark.parametrize(
    "bad_time", [None, "bad", True, float("inf"), float("nan"), -1, NOW + 100, 10**400]
)
def test_corrupt_or_future_time_restarts_safe_retention(bad_time):
    """损坏、未来或回退时钟不触发错误全清，也不永久锁住失败项。"""
    plugin, stored = owner(
        {"iyuu_error_caches": ["x"], TIMES: {"transient": {"x": bad_time}}}
    )
    iyuu._prepare_iyuu_caches(plugin, 0)
    assert plugin._iyuu_error_caches == ["x"]
    assert stored[TIMES]["transient"]["x"] == NOW


@pytest.mark.parametrize("failure", [False, RuntimeError("write failed")])
def test_failed_persistence_keeps_cache_in_memory_and_storage(failure):
    """保存被拒或异常时原缓存仍阻挡重试，避免无记录放行。"""
    original = {"iyuu_error_caches": ["x"], TIMES: {"transient": {"x": NOW - 86400}}}
    plugin, stored = owner(original)
    plugin.update_config = (
        Mock(side_effect=failure)
        if isinstance(failure, Exception)
        else Mock(return_value=False)
    )
    with pytest.raises(RuntimeError):
        iyuu._prepare_iyuu_caches(plugin, 0)
    assert stored == original
    assert plugin._iyuu_error_caches == ["x"]
    assert plugin._iyuu_failure_cache_times == original[TIMES]


def test_cancelled_generation_cannot_expire_or_record_failure():
    """停止后返回的旧回包不能写入新生命周期的状态。"""
    plugin, stored = owner({"iyuu_error_caches": ["x"]})
    plugin._transfer_stop_generation = 1
    iyuu._prepare_iyuu_caches(plugin, 0)
    iyuu._remember_iyuu_failure(plugin, "late", 0)
    assert plugin._iyuu_error_caches == ["x"]
    assert stored == {"iyuu_error_caches": ["x"]}
    plugin.update_config.assert_not_called()


@pytest.mark.parametrize("key", ["candidate", "pieces::1::source::candidate"])
def test_retry_tiers_survive_reload_and_only_stop_for_missing_resources(monkeypatch, key):
    plugin, _ = owner({})
    site = {"id": 1}
    now = NOW
    monkeypatch.setattr(iyuu_cache, "time", lambda: now)
    for code, intervals in [("site_unavailable", [1, 3, 7, 30, 30, 30]),
                            ("torrent_unavailable", [1, 3, 7, 30, None])]:
        for count, days in enumerate(intervals, 1):
            result = iyuu_cache.remember_failure(plugin, key, site=site, diagnostics={
                "reason_code": code, "http_status": 404 if code == "torrent_unavailable" else 503,
            })
            assert result["failure_count"] == count
            plugin, _ = owner({"iyuu_error_caches": list(plugin._iyuu_error_caches),
                               "iyuu_permanent_error_caches": list(plugin._iyuu_permanent_error_caches),
                               TIMES: iyuu_cache.cache_times(plugin)})
            if days is None:
                assert result["retry_state"] == "stopped" and result["retry_at"] is None
                now += 365 * 86400
                assert iyuu_cache.expire_failures(plugin) == 0
                assert iyuu_cache.failure_entry(plugin, key, site)["retry_state"] == "stopped"
                continue
            assert result["retry_state"] == "scheduled" and result["retry_at"] == now + days * 86400
            now = result["retry_at"] - 1
            assert iyuu_cache.failure_entry(plugin, key, site)["failure_count"] == count
            now += 1
            assert iyuu_cache.expire_failures(plugin) == 1
            assert iyuu_cache.failure_entry(plugin, key, site) is None
            now += 180


def test_authentication_waits_for_changed_site_and_manual_reset_keeps_success(monkeypatch):
    plugin, stored = owner({"iyuu_success_caches": ["seeded"]})
    site = {"id": 1, "interval": 5}
    entry = iyuu_cache.remember_failure(plugin, "auth", site=site, diagnostics={"reason_code": "site_credentials"})
    assert entry["retry_state"] == "configuration" and entry["retry_at"] is None
    monkeypatch.setattr(iyuu_cache, "time", lambda: NOW + 400 * 86400)
    assert iyuu_cache.expire_failures(plugin) == 0
    assert iyuu_cache.failure_entry(plugin, "auth", site)["retry_state"] == "configuration"
    assert iyuu_cache.failure_entry(plugin, "auth", {**site, "interval": 6}) is None
    plugin._trim_seed_cache = iyuu.trim_seed_cache
    monkeypatch.setattr(config_service, "create_downloader_helper", lambda: None)
    config_service.initialize_runtime_config(plugin, {
        "iyuu_clear_failures": True, "iyuu_success_caches": ["seeded"], "iyuu_error_caches": ["a"],
        "iyuu_permanent_error_caches": ["b"], TIMES: {"details": {"b": {"streak": 5}}},
    })
    assert stored["iyuu_clear_failures"] is False and stored[TIMES] == {}
    assert stored["iyuu_success_caches"] == ["seeded"]
    assert not plugin._iyuu_error_caches and not plugin._iyuu_permanent_error_caches


def test_initialization_defaults_and_manual_clear(monkeypatch):
    """初始化不清到期项；手动全清同时清理时间，避免影响后续失败。"""
    monkeypatch.setattr(config_service, "create_downloader_helper", lambda: None)
    original = {"iyuu_error_caches": ["x"], TIMES: {"transient": {"x": NOW - 86400}}}
    plugin, _ = owner(original)
    plugin._trim_seed_cache = iyuu.trim_seed_cache
    config_service.initialize_runtime_config(plugin, original)
    assert plugin._iyuu_retry_failed is True
    assert plugin._iyuu_retry_hours == 24
    assert plugin._iyuu_permanent_retry_days == 7
    assert plugin._iyuu_error_caches == ["x"]
    normalized = config_service.initialize_runtime_config(
        plugin, {**original, "iyuu_clearcache": True}
    )
    assert plugin._iyuu_failure_cache_times == normalized[TIMES] == {}
    assert plugin._iyuu_error_caches == []
    iyuu._remember_iyuu_failure(plugin, "x", 0)
    assert plugin._iyuu_failure_cache_times["transient"]["x"] == NOW


def test_ordinary_cache_churn_cannot_restart_stopped_or_configuration_items():
    plugin, _ = owner({})
    site = {"id": 1}
    for _ in range(5):
        iyuu_cache.remember_failure(plugin, "gone", site=site, diagnostics={
            "reason_code": "torrent_unavailable", "http_status": 410,
        })
    iyuu_cache.remember_failure(plugin, "login", site=site, diagnostics={"reason_code": "site_credentials"})
    for index in range(10001):
        iyuu_cache.remember_failure(plugin, str(index), diagnostics={"reason_code": "site_unavailable"})
    restored, _ = owner({"iyuu_error_caches": list(plugin._iyuu_error_caches),
                         "iyuu_permanent_error_caches": list(plugin._iyuu_permanent_error_caches),
                         TIMES: iyuu_cache.cache_times(plugin)})
    assert iyuu_cache.failure_entry(restored, "gone", site)["retry_state"] == "stopped"
    assert iyuu_cache.failure_entry(restored, "login", site)["retry_state"] == "configuration"
    assert iyuu_cache.failure_entry(restored, "login", {"id": 2}) is None
    iyuu_cache.forget_failure(restored, "gone")
    assert iyuu_cache.failure_entry(restored, "gone", site) is None


def test_cache_trim_also_bounds_timestamps():
    """数量裁剪不留下无限增长的孤立时间索引。"""
    plugin, _ = owner({"iyuu_error_caches": [str(i) for i in range(10000)]})
    plugin._iyuu_failure_cache_times = {
        "transient": {str(i): NOW for i in range(10000)}
    }
    iyuu._remember_iyuu_failure(plugin, "new", 0)
    assert (
        len(plugin._iyuu_error_caches)
        == len(plugin._iyuu_failure_cache_times["transient"])
        == 10000
    )
    assert "0" not in plugin._iyuu_failure_cache_times["transient"]


def test_new_failure_updates_large_cache_without_deepcopy(monkeypatch):
    """新增失败只改有界索引，不深拷贝一万条既有详情。"""
    keys = [f"cached-{index}" for index in range(10000)]
    plugin, _ = owner({
        "iyuu_error_caches": keys,
        TIMES: {
            "transient": {key: NOW for key in keys},
            "permanent": {},
            "details": {key: {"reason_code": "torrent_fetch_failed"} for key in keys},
        },
    })
    original_times = plugin._iyuu_failure_cache_times

    def reject_copy(_value, _memo=None):
        raise AssertionError("remember_failure must not deep-copy the full cache")

    monkeypatch.setattr(iyuu_cache, "deepcopy", reject_copy)
    iyuu_cache.remember_failure(plugin, "new-failure")

    assert plugin._iyuu_failure_cache_times is original_times
    assert len(plugin._iyuu_error_caches) == 10000
    assert len(plugin._iyuu_failure_cache_times["transient"]) == 10000
    assert "cached-0" not in plugin._iyuu_failure_cache_times["transient"]
    assert plugin._iyuu_failure_cache_times["transient"]["new-failure"] == NOW


@pytest.mark.parametrize(("field", "value"), [
    ("query_path", "/api/v2/pieces"),
    ("interval", 5),
    ("passkey", "synthetic-passkey-two"),
])
def test_pieces_failure_cache_invalidates_when_query_contract_changes(field, value):
    """查询路径、间隔或凭据变更后，旧 Pieces 失败冷却不再生效。"""
    site = {"id": 7, "url": "https://tracker.invalid/", "query_path": "/api/v1/pieces",
            "passkey": "fixture-passkey-one", "interval": 3, "is_active": True}
    plugin, _ = owner({})
    key = "pieces::7::source::candidate"
    failure = iyuu_cache.remember_failure(
        plugin,
        key,
        site=site,
        diagnostics={"cause_category": "transient", "reason_code": "site_rate_limited", "http_status": 429},
    )
    assert failure and failure["retry_at"]

    changed_site = {**site, field: value}
    assert iyuu_cache.failure_entry(plugin, key, changed_site) is None
    assert key not in plugin._iyuu_error_caches
    assert key not in plugin._iyuu_failure_cache_times["transient"]
