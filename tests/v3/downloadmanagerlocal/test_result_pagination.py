"""分页优化必须减少详情读取，并保留回执变化和数据损坏边界。"""

from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.plugins.downloadmanagerlocal.service import reseed


def fixture_store():
    task_id = "a" * 32
    task = {"task_id": task_id, "created_at": 1, "updated_at": 2, "result_count": 10000}
    stored = {"reseed_task": task}
    for page in range(100):
        stored[f"reseed_result_{page}"] = {"task_id": task_id, "items": [
            {"state": "added", "target_hash": str(page * 100 + number), "downloader": "QB"}
            for number in range(100)]}
    reads = Counter()

    def load(key):
        reads[key] += 1
        return deepcopy(stored.get(key))

    return SimpleNamespace(get_data=load), stored, reads, task_id


def test_warm_page_reads_one_detail_page_and_receipt_changes_rebuild_counts():
    plugin, stored, reads, task_id = fixture_store()
    first = reseed.results(plugin, task_id, 0, 15)
    assert first["counts"]["added"] == 10000
    reads.clear()
    second = reseed.results(plugin, task_id, 100, 15)
    assert second["items"][0]["target_hash"] == "100"
    assert sum(count for key, count in reads.items() if key.startswith("reseed_result_")) == 1
    stored[f"reseed_history_{task_id}_0_receipts"] = {
        "QB::100": {"state": "verification_failed", "stage": "verification", "message": "校验失败"}}
    changed = reseed.results(plugin, task_id, 0, 15, "failed")
    assert changed["total"] == 1 and changed["counts"]["added"] == 9999
    assert changed["items"][0]["target_hash"] == "100"


def test_missing_selected_page_is_not_hidden_by_cached_index():
    plugin, stored, _, task_id = fixture_store()
    reseed.results(plugin, task_id, 0, 15)
    del stored["reseed_result_5"]
    with pytest.raises(ValueError, match="缺失"):
        reseed.results(plugin, task_id, 500, 15)
