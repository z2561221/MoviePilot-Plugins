"""桌面卡实际入口的有界、只读及实例隔离回归。"""

import copy
import json

import pytest
from app.plugins.doubancenter import DoubanCenter


def instance(data=None, config=None):
    plugin = object.__new__(DoubanCenter)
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

def test_recent_saved_records_are_bounded_and_not_live_subscriptions():
    records = [{"title": "新片" * 500, "time": f"2026-11-{day:02d} 10:00:00",
                "link": "https://private/?token=secret", "hash": "sensitive"}
               for day in range(1, 20)]
    plugin, reads = instance({"subscribe_records": records, "anti_cheat_logs": [{"reason": "观察开始"}]})
    result = plugin.get_widget_data()
    assert result["metrics"][0]["value"] == "19"
    assert result["metrics"][1]["value"] == "1"
    assert len(result["items"]) == 5
    assert result["items"][0]["subtitle"] == "2026-11-19 10:00"
    assert len(result["items"][0]["title"]) <= 80
    assert set(reads) == {"subscribe_records", "anti_cheat_logs"}
    body = json.dumps(result, ensure_ascii=False)
    assert len(body.encode()) < 32768
    assert "secret" not in body and "sensitive" not in body


@pytest.mark.parametrize("bad", [{}, "bad", [None]])
def test_invalid_records_remain_unavailable(bad):
    plugin, _ = instance({"subscribe_records": bad})
    with pytest.raises(ValueError):
        plugin.get_widget_data()

