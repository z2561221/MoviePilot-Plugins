"""C4 重命名历史容量、归档容量和 hash API 输入回归。"""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.controller import handlers
from app.plugins.downloadmanagerlocal.service import archive, rename
from app.plugins.downloadmanagerlocal.storage import rename_history
from fastapi import HTTPException


class Store:
    """保持宿主 JSON 快照语义，便于核对分页和原始记录的一致性。"""

    def __init__(self, values=None):
        self.values = deepcopy(values or {})

    def get_data(self, key=None):
        return deepcopy(self.values if key is None else self.values.get(key))

    def save_data(self, key, value):
        self.values[key] = deepcopy(value)

    def del_data(self, key):
        self.values.pop(key, None)


def _record(number, *, success=True):
    return {"hash": f"{number:040x}", "time": f"2026-01-{number // 86400 + 1:02} "
            f"{number // 3600 % 24:02}:{number // 60 % 60:02}:{number % 60:02}",
            "success": success, "original_name": "Example", "after_name": "Renamed"}


def test_saving_rename_history_retains_only_the_latest_thousand_records():
    """容量裁剪必须同时更新真源和分页，按时间保留最新记录。"""
    records = {f"{n:040x}": _record(n) for n in reversed(range(1002))}
    store = Store()
    rename_history.save_records(store, records, set(records))
    kept = store.values[rename.RENAME_RECORDS_KEY]
    assert len(kept) == 1000
    assert f"{0:040x}" not in kept and f"{1:040x}" not in kept
    assert kept[f"{1001:040x}"] == records[f"{1001:040x}"]
    page = rename_history.page(store, 1, 15)
    assert page["total"] == 1000
    assert page["items"][0]["hash"] == f"{1001:040x}"
    assert set(store.values[rename_history.INDEX_KEY]["items"]) == set(kept)


def test_updating_an_old_rename_record_keeps_it_inside_retention(monkeypatch):
    """再次重命名的旧任务按新时间保留，不能被旧插入顺序裁掉。"""
    records = {f"{n:040x}": _record(n) for n in range(1001)}
    store = Store({rename.RENAME_RECORDS_KEY: records})
    rename.save_rename_record(store, f"{0:040x}", "Original", "New name", True)
    kept = store.values[rename.RENAME_RECORDS_KEY]
    assert len(kept) == 1000
    assert kept[f"{0:040x}"]["after_name"] == "New name"
    assert f"{1:040x}" not in kept


def test_archive_retention_keeps_latest_archives_and_active_retry_state():
    """归档达到上限时只淘汰最旧归档，未归档失败仍可继续补刀。"""
    active = "f" * 40
    state = {f"{n:040x}": {"hash": f"{n:040x}", "archived": True, "fail_count": 3,
                          "archived_at": _record(n)["time"]} for n in reversed(range(1002))}
    state[active] = {"hash": active, "archived": False, "fail_count": 1}
    store = Store()
    archive.save_rename_retry_state(store, state)
    kept = store.values[archive.RETRY_STATE_KEY]
    assert sum(bool(item.get("archived")) for item in kept.values()) == 1000
    assert kept[active] == state[active]
    assert f"{0:040x}" not in kept and f"{1:040x}" not in kept
    assert f"{1001:040x}" in kept


HASH_ENDPOINTS = [
    "api_retry_rename", "api_delete_rename_history", "api_restore_rename_archive",
    "api_delete_rename_archive", "api_recovery_torrent",
]


@pytest.mark.parametrize("endpoint", HASH_ENDPOINTS)
@pytest.mark.parametrize("invalid", ["", "a" * 39, "a" * 41, "a" * 63, "a" * 65,
                                     "g" * 40, "a" * 40 + "|all", "../" + "a" * 40, "ａ" * 40])
def test_hash_endpoints_reject_malformed_hash_before_any_side_effect(endpoint, invalid):
    """无效输入在读取历史、写归档和调用下载器之前返回 422。"""
    plugin = SimpleNamespace(
        _retry_rename=Mock(return_value={"code": 0}),
        restore_rename_archive=Mock(return_value={"code": 0}),
        delete_rename_archive=Mock(return_value={"code": 0}),
        get_data=Mock(return_value={}), save_data=Mock(),
    )
    with pytest.raises(HTTPException) as error:
        getattr(handlers, endpoint)(plugin, invalid)
    assert error.value.status_code == 422
    plugin.get_data.assert_not_called()
    plugin.save_data.assert_not_called()
    plugin._retry_rename.assert_not_called()
    plugin.restore_rename_archive.assert_not_called()
    plugin.delete_rename_archive.assert_not_called()


@pytest.mark.parametrize("endpoint", HASH_ENDPOINTS)
@pytest.mark.parametrize("size", [40, 64])
def test_hash_endpoints_normalize_valid_uppercase_hashes(monkeypatch, endpoint, size):
    """v1 与 v2 都接受合法十六进制值，统一小写且去除两端空格。"""
    identity = "ab" * (size // 2)
    record = {"hash": identity, "original_name": "Original", "after_name": "Renamed", "success": True}
    store = Store({handlers.RENAME_RECORDS_KEY: {identity: record}})
    store._todownloader = "target"
    store._retry_rename = Mock(return_value={"code": 0, "hash": identity})
    store.restore_rename_archive = Mock(return_value={"code": 0, "hash": identity})
    store.delete_rename_archive = Mock(return_value={"code": 0, "hash": identity})
    rename_torrent = Mock()
    service = SimpleNamespace(type="qbittorrent", instance=SimpleNamespace(
        qbc=SimpleNamespace(torrents_rename=rename_torrent)))
    monkeypatch.setattr(handlers, "get_downloader_service", lambda _name: service)
    response = getattr(handlers, endpoint)(store, "  " + identity.upper() + "  ")
    assert response.success is True
    assert response.data.hash == identity
    if endpoint == "api_retry_rename":
        store._retry_rename.assert_called_once_with(identity)
    elif endpoint == "api_restore_rename_archive":
        store.restore_rename_archive.assert_called_once_with(identity)
    elif endpoint == "api_delete_rename_archive":
        store.delete_rename_archive.assert_called_once_with(identity)
    elif endpoint == "api_recovery_torrent":
        rename_torrent.assert_called_once_with(torrent_hash=identity, new_torrent_name="Original")
    else:
        assert identity not in store.values[handlers.RENAME_RECORDS_KEY]
