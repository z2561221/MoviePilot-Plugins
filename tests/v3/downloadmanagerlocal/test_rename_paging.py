"""分页副本不替代原历史，并覆盖写入中断和归档过滤。"""

from collections import Counter
from copy import deepcopy
import json

import pytest

from app.plugins.downloadmanagerlocal.storage import rename_history


class Store:
    def __init__(self):
        self.data = {"rename_records": {str(i): {"time": f"{i:05}", "success": True} for i in range(1000)}}
        self.reads = Counter()

    def get_data(self, key):
        self.reads[key] += 1
        return deepcopy(self.data.get(key))

    def save_data(self, key, value):
        self.data[key] = deepcopy(value)


def test_indexed_history_reads_only_selected_details_and_keeps_original():
    store = Store()
    original = deepcopy(store.data["rename_records"])
    rename_history.ensure_index(store)
    assert store.data["rename_records"] == original
    store.reads.clear()
    result = rename_history.page(store, 1, 15)
    assert result["total"] == 1000 and result["items"][0]["hash"] == "999"
    assert store.reads["rename_records"] == 0
    assert sum(n for key, n in store.reads.items() if key.removeprefix(rename_history.PAGE_PREFIX).isdigit()) == 1
    store.data["rename_retry_state"] = {"999": {"archived": True}}
    assert rename_history.page(store, 1, 15)["items"][0]["hash"] == "998"
    records = deepcopy(original)
    records["10"]["time"] = "99999"
    rename_history.save_records(store, records, {"10"})
    assert rename_history.page(store, 1, 15)["items"][0]["hash"] == "10"


def test_interrupted_projection_falls_back_and_missing_ready_page_fails():
    store = Store()
    rename_history.ensure_index(store)
    save = store.save_data

    def fail_page(key, value):
        if key == rename_history.PAGE_PREFIX + "9":
            raise OSError("disk error")
        save(key, value)

    store.save_data = fail_page
    records = deepcopy(store.data["rename_records"])
    records["999"]["time"] = "99999"
    with pytest.raises(OSError):
        rename_history.save_records(store, records, {"999"})
    assert rename_history.page(store, 1, 15)["items"][0]["time"] == "99999"
    store.save_data = save
    rename_history.ensure_index(store)
    del store.data[rename_history.PAGE_PREFIX + "9"]
    with pytest.raises(ValueError, match="缺失"):
        rename_history.page(store, 1, 15)


def test_startup_rebuilds_projection_after_older_code_changes_canonical_records():
    store = Store()
    rename_history.ensure_index(store)
    store.data["rename_records"]["10"]["time"] = "99999"
    rename_history.ensure_index(store)
    assert rename_history.page(store, 1, 15)["items"][0]["hash"] == "10"


def test_deleted_details_are_pruned_only_after_publishing_empty_index():
    store = Store()
    rename_history.ensure_index(store)
    deleted = []

    def remove(key):
        assert store.data[rename_history.INDEX_KEY]["ready"]
        assert store.data[rename_history.INDEX_KEY]["items"] == {}
        deleted.append(key)
        store.data.pop(key)

    store.del_data = remove
    rename_history.save_records(store, {}, set(store.data["rename_records"]))
    assert len(deleted) == 10 and store.data["rename_records"] == {}
    assert rename_history.page(store, 1, 15)["items"] == []


def test_concurrent_canonical_update_never_publishes_a_stale_projection():
    store = Store()
    rename_history.ensure_index(store)
    save = store.save_data

    def concurrent_write(key, value):
        save(key, value)
        if key == rename_history.INDEX_KEY and value["ready"]:
            store.data["rename_records"] = {"foreign": {"time": "99999", "success": True}}

    store.save_data = concurrent_write
    with pytest.raises(RuntimeError, match="其他"):
        rename_history.save_records(store, store.data["rename_records"], {"999"})
    assert not store.data[rename_history.REVISION_KEY]["ready"]
    assert rename_history.page(store, 1, 15)["items"][0]["hash"] == "foreign"


def test_sorted_json_codec_preserves_projection_publication():
    store = Store()
    store.save_data = lambda key, value: store.data.__setitem__(
        key, json.loads(json.dumps(value, sort_keys=True)))
    rename_history.ensure_index(store)
    records = deepcopy(store.data["rename_records"])
    records["0"] = {"time": "99999", "success": True, "hash": "0"}
    rename_history.save_records(store, records, {"0"})
    assert store.data[rename_history.REVISION_KEY]["ready"]
    assert rename_history.page(store, 1, 15)["items"][0]["hash"] == "0"
