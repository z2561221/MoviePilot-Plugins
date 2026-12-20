"""运行时缓存索引保留持久化格式及新增、淘汰、过期行为。"""

import json
from copy import deepcopy
from types import SimpleNamespace

from app.plugins.downloadmanagerlocal.service.iyuu import (
    append_iyuu_cache,
    update_iyuu_config,
)
from app.plugins.downloadmanagerlocal.service.iyuu_cache import remember_failure
from app.plugins.downloadmanagerlocal.utils.indexed_cache import (
    IndexedCache,
    ensure_iyuu_indexes,
)


def test_index_preserves_duplicate_order_json_and_mutation():
    values = IndexedCache(["a", "a", "b", None])
    del values[0]
    assert "a" in values
    values[0:2] = ["c", "d"]
    assert "a" not in values and "b" not in values
    values += ["e", "e"]
    values.remove("e")
    assert "e" in values
    values.pop()
    assert "e" not in values
    values.insert(0, "x")
    copied = deepcopy(values)
    assert copied == values and "x" in copied
    assert json.loads(json.dumps(values)) == list(values)
    values.clear()
    assert not values and "x" not in values and copied


def test_replaced_config_builds_fresh_index_and_failure_eviction_keeps_times():
    plugin = SimpleNamespace(_iyuu_error_caches=[str(i) for i in range(10000)],
                             _iyuu_permanent_error_caches=[], _iyuu_success_caches=[],
                             _iyuu_failure_cache_times={"transient": {"0": 1}, "permanent": {}})
    ensure_iyuu_indexes(plugin)
    remember_failure(plugin, "new")
    assert len(plugin._iyuu_error_caches) == 10000
    assert "new" in plugin._iyuu_error_caches and "0" not in plugin._iyuu_error_caches
    assert "0" not in plugin._iyuu_failure_cache_times["transient"]
    plugin._iyuu_error_caches = ["replacement"]
    ensure_iyuu_indexes(plugin)
    assert "replacement" in plugin._iyuu_error_caches and "new" not in plugin._iyuu_error_caches


def test_saved_configuration_contains_plain_independent_lists():
    saved = []
    plugin = SimpleNamespace(_iyuu_error_caches=IndexedCache(["old"]),
                             _iyuu_permanent_error_caches=IndexedCache(),
                             _iyuu_success_caches=IndexedCache(),
                             update_config=lambda config: saved.append(config))
    update_iyuu_config(plugin, {"other": "kept"})
    plugin._iyuu_error_caches.append("new")
    assert type(saved[0]["iyuu_error_caches"]) is list
    assert saved[0]["iyuu_error_caches"] == ["old"] and saved[0]["other"] == "kept"


def test_success_cache_evicts_oldest_entry_when_appended():
    cache = IndexedCache(f"TR::{index:040x}" for index in range(10000))

    append_iyuu_cache(cache, "a" * 40, "QB")

    assert len(cache) == 10000
    assert "TR::0000000000000000000000000000000000000000" not in cache
    assert "QB::" + "a" * 40 in cache
