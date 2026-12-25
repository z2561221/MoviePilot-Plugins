"""验证 IYUU 预检提前返回时不会重复结算上一轮计数。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.service import iyuu, notification_format
from app.schemas.types import MessageType
from app.sdk.services import ServiceConfigHelper


def test_skipped_iyuu_runs_do_not_flush_previous_round_counts(monkeypatch):
    """没有可用 IYUU 服务时，连续调度不应重复写入旧的成功失败数。"""
    plugin = SimpleNamespace(
        iyuu_helper=None,
        _iyuu_success=3,
        _iyuu_fail=2,
    )
    recorded = []
    monkeypatch.setattr(iyuu, "iyuu_service_infos", lambda _plugin: None)
    monkeypatch.setattr(
        iyuu,
        "record_iyuu_results",
        lambda _plugin, **counts: recorded.append(counts),
    )

    iyuu.iyuu_auto_seed(plugin)
    iyuu.iyuu_auto_seed(plugin)

    assert recorded == []


@pytest.mark.parametrize(("setting", "enabled"), [({}, True), ({"_iyuu_notify": False}, False)])
def test_legacy_result_does_not_use_transfer_switch(monkeypatch, setting, enabled):
    monkeypatch.setattr(notification_format, "supports_rich_plugin_notice", lambda: False)
    messages = []
    plugin = SimpleNamespace(_notify=not enabled, post_message=lambda **msg: messages.append(msg), **setting)
    monkeypatch.setattr(ServiceConfigHelper, "get_notification_configs", list)
    monkeypatch.setattr(iyuu, "_prepare_iyuu_caches", lambda *_: None)
    monkeypatch.setattr(iyuu, "_resume_iyuu_postprocess", lambda *_: None)
    monkeypatch.setattr(iyuu, "_flush_iyuu_stats", lambda *_: None)

    def batch(owner, generation):
        owner._iyuu_success, owner._iyuu_fail, owner._iyuu_exist = 2, 1, 4

    monkeypatch.setattr(iyuu, "_iyuu_auto_seed", batch)
    iyuu._run_iyuu_batch(plugin)
    assert len(messages) == int(enabled)
    if enabled:
        assert messages[0]["mtype"] == MessageType.Plugin and messages[0]["title"].startswith("⚠️")
        assert "新增 2 · 失败 1 · 跳过 4" in messages[0]["text"]


@pytest.mark.parametrize("stored,expected", [({"notify": False}, True), ({"notify": True, "iyuu_notify": False}, False)])
def test_iyuu_switch_loads_independently(monkeypatch, stored, expected):
    """读取配置时默认启用；转移开关不能覆盖明确的辅种开关。"""
    from app.plugins.downloadmanagerlocal.service import config

    monkeypatch.setattr(config, "create_downloader_helper", object)
    plugin = SimpleNamespace(_trim_seed_cache=lambda _: None)
    config.initialize_runtime_config(plugin, stored)
    assert plugin._iyuu_notify is expected and plugin._notify is stored["notify"]
