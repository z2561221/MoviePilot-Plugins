"""桌面卡实际入口的有界、只读及实例隔离回归。"""

import copy
import json

import pytest
from app.plugins.downloadmanagerlocal import DownloadManagerLocal


def instance(data=None, config=None):
    plugin = object.__new__(DownloadManagerLocal)
    original = copy.deepcopy(data or {})
    reads = []
    def get_data(key=None, **kwargs):
        reads.append(key)
        return copy.deepcopy(original.get(key))
    def deny(*args, **kwargs):
        raise AssertionError("widget must not write or execute business")
    plugin.get_data = get_data
    plugin.save_data = deny
    plugin.del_data = deny
    plugin._diagnostics = deny
    plugin._config = config or {}
    return plugin, reads


def test_empty_and_unknown_key_are_read_only():
    plugin, reads = instance()
    assert plugin.get_widgets()[0]["key"] == "main"
    assert plugin.get_widget_data("unknown") is None
    assert reads == []
    result = plugin.get_widget_data()
    assert result["metrics"] == []
    assert result["items"] == []


def test_read_failure_is_not_a_zero_success_snapshot():
    plugin, _ = instance()
    def fail(*args, **kwargs):
        raise OSError("private /path token=secret")
    plugin.get_data = fail
    with pytest.raises(OSError):
        plugin.get_widget_data("main")

def test_daily_counters_and_instance_isolation():
    from datetime import datetime
    today = datetime.now().astimezone().date().isoformat()
    plugin, reads = instance({
        "transfer_stats": {"success_total": 10, "today_success": 2, "today_date": today},
        "iyuu_stats": {"success_total": 7, "today_success": 4, "today_date": "2000-01-01",
                       "token": "private-secret"},
    })
    result = plugin.get_widget_data("main")
    assert [(m["value"], m["subValue"]) for m in result["metrics"]] == [("10", "今日 2"), ("7", "今日 0")]
    assert set(reads) == {"transfer_stats", "iyuu_stats", "pieces_stats"}
    assert "private-secret" not in json.dumps(result)
    other, _ = instance({"pieces_stats": {"success_total": 3}})
    assert other.get_widget_data()["metrics"][0]["value"] == "3"


@pytest.mark.parametrize("bad", [[], "bad", {"success_total": "oops"}, {"today_success": -1}])
def test_corrupt_stats_remain_unavailable(bad):
    plugin, _ = instance({"transfer_stats": bad})
    with pytest.raises(ValueError):
        plugin.get_widget_data()

