"""C2 P2 删除稳态的回归用例，所有外部服务均为隔离替身。"""

from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.adapter import auto_delete as native_auto
from app.plugins.downloadmanagerlocal.adapter import moviepilot
from app.plugins.downloadmanagerlocal.adapter import sync_delete as native_sync
from app.plugins.downloadmanagerlocal.model.auto_delete import (
    BLOCKS_KEY as AUTO_BLOCKS_KEY,
)
from app.plugins.downloadmanagerlocal.model.auto_delete import (
    INDEX_KEY,
    RETIREMENTS_KEY,
    MatchResult,
)
from app.plugins.downloadmanagerlocal.service import sync_delete_planner
from app.plugins.downloadmanagerlocal.service.auto_delete_executor import create_job
from app.plugins.downloadmanagerlocal.storage import auto_delete_jobs
from app.plugins.downloadmanagerlocal.storage.auto_delete_jobs import StorageError

from tests.v3.downloadmanagerlocal.test_auto_delete import setup_runtime, snapshot


def test_prune_also_removes_retirement_for_pruned_terminal_job(monkeypatch):
    """历史任务裁剪时同步清理退役关系，不能让旧关系残留或复活。"""
    _, runtime, _, _ = setup_runtime(monkeypatch, upload_kib_max=10)
    store = runtime.store
    old = "old-job"
    current = "current-job"
    now = 100_000.0
    store.write(INDEX_KEY, {
        old: {"id": old, "state": "removed", "rule_id": "r", "downloader": "QB",
              "created_at": 1.0, "updated_at": 1.0},
        current: {"id": current, "state": "review", "rule_id": "r", "downloader": "QB",
                  "created_at": now, "updated_at": now},
    })
    store.write(AUTO_BLOCKS_KEY, {})
    store.write(RETIREMENTS_KEY, {
        "old-identity": {"job_id": old, "identity": ["QB", "b", "a" * 40, 1, "/d"], "links": []},
        "current-identity": {"job_id": current, "identity": ["QB", "b", "b" * 40, 2, "/d"], "links": []},
    })

    monkeypatch.setattr(auto_delete_jobs, "time", lambda: now)
    store.prune(1)

    assert old not in store.index()
    assert "old-identity" not in store.retirements()
    assert "current-identity" in store.retirements()


def test_new_auto_delete_job_is_rejected_when_global_history_capacity_is_full(monkeypatch):
    """保护或未决历史占满总容量时拒绝新准入，不能静默覆盖旧任务。"""
    _, runtime, _, rule = setup_runtime(monkeypatch, upload_kib_max=10)
    store = runtime.store
    first = create_job(
        rule,
        snapshot(),
        MatchResult(rule_id=rule.id, rule_name=rule.name, revision=rule.revision,
                    status="match", reasons=[]),
        1_000,
    )
    store.save(first)
    store.protect(first)
    monkeypatch.setattr(auto_delete_jobs, "MAX_JOBS", 1)

    second_snapshot = snapshot(hash="b" * 40, name="Second")
    second = create_job(
        rule,
        second_snapshot,
        MatchResult(rule_id=rule.id, rule_name=rule.name, revision=rule.revision,
                    status="match", reasons=[]),
        1_001,
    )

    with pytest.raises(StorageError, match="容量"):
        store.save(second)
    assert second["id"] not in store.index()


def test_missing_sync_delete_file_is_reported_as_absent(monkeypatch):
    """执行前目标已经消失时返回 absent，不能被结算为本次 deleted。"""
    adapter = object.__new__(native_sync.SyncDeleteAdapter)
    adapter.lookup = lambda *_: None
    adapter.check_write = lambda: pytest.fail("缺失目标不应发删除写入")
    monkeypatch.setattr(native_sync.os, "unlink", lambda *_: pytest.fail("缺失目标不应 unlink"))

    assert adapter.delete_file({"storage": "local", "path": "/d/missing.mkv", "root": "/d"}) == "absent"


def test_source_reference_index_is_reused_across_file_checks():
    """同一执行批次复用源文件引用索引，避免每个阶段重复查询整批文件。"""
    calls = []
    plan = {
        "related_nodes": [["QB", "a" * 40]],
        "source_files": [
            {"path": "/d/one.mkv", "root": "/d", "status": "pending"},
            {"path": "/d/two.mkv", "root": "/d", "status": "pending"},
        ],
    }

    class Adapter:
        def lookup(self, storage, path, root):
            return {"type": "file"}

        def download_files(self, *, path="", torrent_hash=""):
            calls.append(path)
            return [{"state": 1, "downloader": "QB", "download_hash": "a" * 40}]

    adapter = Adapter()
    index = sync_delete_planner.build_source_reference_index(plan, adapter)
    sync_delete_planner.check_source_download_references(plan, adapter, index)
    sync_delete_planner.check_source_download_references(plan, adapter, index)

    assert calls == ["/d/one.mkv", "/d/two.mkv"]


def test_auto_delete_shared_reference_index_is_built_once_for_each_file_check(monkeypatch):
    """逐文件仍执行保护判断，但使用同一批次索引，不重复扫描所有下载器任务。"""
    calls = []
    other = {"hash": "b" * 40, "name": "Other", "added_on": 2, "save_path": "/downloads/Movie",
             "progress": 1, "amount_left": 0, "state": "uploading", "total_size": 1}
    service = SimpleNamespace(
        name="QB", type="qbittorrent", config={"host": "fake", "port": 1},
        instance=SimpleNamespace(
            get_torrents=lambda **_: (calls.append("poll") or [other]),
            get_files=lambda *_: [{"name": "other.mkv"}],
        ),
    )
    monkeypatch.setattr(moviepilot, "create_downloader_helper", lambda: SimpleNamespace(
        get_configs=lambda **_: {"QB": object()},
    ))
    monkeypatch.setattr(moviepilot, "get_downloader_services", lambda: {"QB": service})
    adapter = native_auto.AutoDeleteAdapter(SimpleNamespace(service_info=lambda _: service))
    current = snapshot()
    index = adapter.build_shared_reference_index(current, ["/downloads/Movie/one.mkv", "/downloads/Movie/two.mkv"])
    adapter.check_shared_references(current, ["/downloads/Movie/one.mkv"], index)
    adapter.check_shared_references(current, ["/downloads/Movie/two.mkv"], index)

    assert calls == ["poll"]


def test_new_download_between_file_deletes_stops_second_write():
    from app.plugins.downloadmanagerlocal.model.sync_delete import DeleteSkipped
    from app.plugins.downloadmanagerlocal.service.sync_delete_executor import (
        DeleteExecutor,
    )

    writes = []
    paths = ["/d/first.mkv", "/d/second.mkv"]
    runtime = SimpleNamespace(plugin=None, check=lambda *_: None, save=lambda *_: None)
    adapter = SimpleNamespace(
        histories=lambda **_: [], lookup=lambda *_: {"type": "file"},
        download_files=lambda **kw: ([{"state": 1, "downloader": "other", "download_hash": "new"}]
                                    if writes and kw["path"] == paths[1] else []),
        delete_file=lambda item: writes.append(item["path"]) or "deleted",
    )
    executor = DeleteExecutor(runtime, {}, {}, adapter, None, None)
    executor.plan = {"tasks": [], "cloud_files": [], "source_files": [
        {"path": path, "root": "/d", "storage": "local", "status": "pending"} for path in paths]}
    with pytest.raises(DeleteSkipped, match="引用"):
        executor._delete_files()
    assert writes == paths[:1]


def test_auto_delete_absent_file_is_not_counted_as_deleted(monkeypatch):
    from .test_auto_delete_files import data_runtime

    plugin, adapter, job = data_runtime(monkeypatch)
    adapter.delete_file = lambda *_args, **_kwargs: "absent"
    runtime = plugin._auto_delete_runtime
    runtime.run(now=1300)
    stored = runtime.store.get(job.id)
    assert stored["files"][0]["absent"]
    assert not stored["files"][0]["deleted"] and not stored["data_deleted"]
    assert stored["state"] == "removed" and stored["task_removed"]


def test_release_rereads_terminal_job_inside_guard(monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    from app.plugins.downloadmanagerlocal.service import (
        auto_delete_executor as executor,
    )

    store = Mock()
    store.get.side_effect = [{"state": "paused", "id": "job"}, {"state": "removed", "id": "job"}]
    monkeypatch.setattr(executor, "operation_guard", lambda *args, **kwargs: nullcontext())
    result = executor.release_jobs(SimpleNamespace(store=store), ["job"])
    assert result[0]["state"] == "removed"
    store.save.assert_not_called()
