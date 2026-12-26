"""订阅历史的删除与归档恢复需和订阅写入共用读改写锁。"""

from copy import deepcopy
from threading import Event, RLock
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from app.plugins.doubancenter.service import dashboard_subscribe_history, subscription
from app.plugins.doubancenter.service.archive import restore_archive_record
from app.schemas.types import MediaSource, MediaType


class MemoryPlugin:
    """提供隔离的插件存储和榜单锁。"""

    def __init__(self, data):
        self.data = deepcopy(data)
        self._rank_lock = RLock()

    def get_data(self, key, **_kwargs):
        return deepcopy(self.data.get(key))

    def save_data(self, key, value):
        self.data[key] = deepcopy(value)


def _new_media():
    return SimpleNamespace(
        title="并发新增", year="2026", type=MediaType.MOVIE,
        media_source=MediaSource.TMDB, media_id="123", tmdb_id=123,
    )


class _SubscribeChain:
    def add(self, **_kwargs):
        return 1, "ok"


def _start_add(plugin, monkeypatch, lookup_entered):
    monkeypatch.setattr(subscription, "is_existing_media", lambda *_args, **_kwargs: (lookup_entered.set() or False))
    attempted = Event()

    def add():
        attempted.set()
        return subscription.add_subscription(plugin, _new_media(), subscribe_chain_cls=_SubscribeChain)

    return add, attempted


def test_delete_history_serializes_with_subscription_append(monkeypatch):
    """删除读取后并发订阅必须等待，避免旧删后快照覆盖新增记录。"""
    plugin = MemoryPlugin({
        "subscribe_records": [{
            "title": "待删", "time": "old-time", "status": "success",
            "media_source": "themoviedb", "media_id": "1",
        }],
        "archive_records": [],
    })
    deleting = Event()
    release_delete = Event()
    lookup_entered = Event()

    def archive_record(_plugin, _source, _item, _name):
        deleting.set()
        assert release_delete.wait(3)
        return {"id": "archived-old"}

    add, attempted = _start_add(plugin, monkeypatch, lookup_entered)
    with ThreadPoolExecutor(max_workers=2) as executor:
        delete_future = executor.submit(
            dashboard_subscribe_history.delete_subscribe_history,
            plugin, time="old-time", title="待删", archive_record_callback=archive_record,
        )
        assert deleting.wait(1)
        add_future = executor.submit(add)
        try:
            assert attempted.wait(1)
            assert not lookup_entered.wait(0.1)
        finally:
            release_delete.set()
        assert delete_future.result(timeout=2)["success"] is True
        assert add_future.result(timeout=2) is True

    assert [item["title"] for item in plugin.data["subscribe_records"]] == ["并发新增"]


def test_restore_history_serializes_with_subscription_append(monkeypatch):
    """归档恢复到订阅历史期间并发新增不能被恢复的旧快照覆盖。"""
    restored = {
        "title": "已归档", "time": "archive-time", "unique": "archived",
        "status": "success", "media_source": "themoviedb", "media_id": "2",
    }
    plugin = MemoryPlugin({
        "subscribe_records": [{
            "title": "既有", "time": "existing-time", "status": "success",
            "media_source": "themoviedb", "media_id": "3",
        }],
        "archive_records": [{"id": "archive-1", "source": "subscribe_history", "record": restored}],
    })
    checking = Event()
    release_restore = Event()
    lookup_entered = Event()

    def same_record(_item, _unique, _time, _title, _tmdbid):
        checking.set()
        assert release_restore.wait(3)
        return False

    add, attempted = _start_add(plugin, monkeypatch, lookup_entered)
    with ThreadPoolExecutor(max_workers=2) as executor:
        restore_future = executor.submit(restore_archive_record, plugin, "archive-1", same_record)
        assert checking.wait(1)
        add_future = executor.submit(add)
        try:
            assert attempted.wait(1)
            assert not lookup_entered.wait(0.1)
        finally:
            release_restore.set()
        assert restore_future.result(timeout=2)["success"] is True
        assert add_future.result(timeout=2) is True

    assert {item["title"] for item in plugin.data["subscribe_records"]} == {"既有", "已归档", "并发新增"}
