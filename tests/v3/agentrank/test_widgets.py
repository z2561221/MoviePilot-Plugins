"""桌面卡实际入口的有界、只读及实例隔离回归。"""

import copy
import json

import pytest
from app.plugins.agentrank import AgentRank


def instance(data=None, config=None):
    plugin = object.__new__(AgentRank)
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
    assert result["title"] == plugin.plugin_name
    assert result["metrics"] == []
    assert result["items"] == []


def test_read_failure_is_not_a_zero_success_snapshot():
    plugin, _ = instance(config=CONFIG)
    def fail(*args, **kwargs):
        raise OSError("private /path token=secret")
    plugin.get_data = fail
    with pytest.raises(OSError):
        plugin.get_widget_data("main")

CONFIG = {"default_profile_id": "A/B", "emby_identities": [
    {"profile_id": "A/B", "username": "Alice"}, {"profile_id": "Bob", "username": "Bob"}]}


def test_default_profile_only_no_recovery_or_model_work():
    board = {"profile_id": "A/B", "generated_at": "2026-11-28T10:30:00+08:00",
             "recommendations": [{"title": "电影" * 500, "media_type": "movie",
                                  "poster_path": "https://private", "reason": "private-reason"}
                                 for _ in range(12)]}
    plugin, reads = instance({"recommendation_board:profile:A%2FB": board}, CONFIG)
    result = plugin.get_widget_data()
    assert reads == ["recommendation_board:profile:A%2FB"]
    assert result["subtitle"].startswith("Alice · 生成于 2026-11-28 10:30")
    assert len(result["items"]) == 5
    body = json.dumps(result, ensure_ascii=False)
    assert "private" not in body and len(body.encode()) < 32768
    assert result["items"][0]["subtitle"] == "电影"


@pytest.mark.parametrize("board", [{"profile_id": "Bob", "recommendations": []},
                                  {"profile_id": "A/B", "recommendations": [None]}, "bad"])
def test_bad_or_cross_profile_payload_is_unavailable_without_recovery_write(board):
    plugin, _ = instance({"recommendation_board:profile:A%2FB": board}, CONFIG)
    with pytest.raises(ValueError):
        plugin.get_widget_data()


def test_unconfigured_default_never_reads_other_profiles():
    plugin, reads = instance(config={"default_profile_id": "missing", "emby_identities": CONFIG["emby_identities"]})
    assert plugin.get_widget_data()["items"] == []
    assert reads == []
