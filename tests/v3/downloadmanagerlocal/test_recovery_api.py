"""恢复原名接口使用宿主运行服务并保留失败历史。"""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.controller import handlers
from app.schemas import ServiceInfo


@pytest.mark.parametrize("available", [True, False])
def test_recovery_uses_service_instance(monkeypatch, available):
    """配置对象不提供实例；接口必须走运行服务，失败不改写历史。"""
    calls = []
    torrent_hash = "a" * 40
    records = {torrent_hash: {"original_name": "Original", "after_name": "Renamed", "success": True}}
    stored = {handlers.RENAME_RECORDS_KEY: records}
    plugin = SimpleNamespace(_todownloader="QB", get_data=lambda key: deepcopy(stored.get(key)),
        save_data=lambda key, value: stored.__setitem__(key, deepcopy(value)))
    service = ServiceInfo(name="QB", type="qbittorrent", instance=SimpleNamespace(
        qbc=SimpleNamespace(torrents_rename=lambda **kw: calls.append(kw))))
    monkeypatch.setattr(handlers, "get_downloader_service", lambda name: service if available else None)
    result = handlers.api_recovery_torrent(plugin, torrent_hash)
    assert result.success is available
    assert stored[handlers.RENAME_RECORDS_KEY][torrent_hash]["after_name"] == ("Original" if available else "Renamed")
    assert calls == ([{"torrent_hash": torrent_hash, "new_torrent_name": "Original"}] if available else [])
