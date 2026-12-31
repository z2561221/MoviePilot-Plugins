"""Muvyo 4.4.24 联动的隔离回归：HTTP、文件、历史和下载器均使用内存替身。"""

import json
import runpy
from copy import deepcopy
from datetime import datetime
from pathlib import Path, PurePosixPath
from threading import Event, Thread
from time import time
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal import DownloadManagerLocal
from app.plugins.downloadmanagerlocal.adapter import muvyo
from app.plugins.downloadmanagerlocal.controller.sync_delete import history
from app.plugins.downloadmanagerlocal.model.sync_delete import (
    DEFAULTS,
    DeleteRejected,
    DeleteRetryable,
    config_for,
    event_snapshot,
    fingerprint,
)
from app.plugins.downloadmanagerlocal.service import muvyo_sync as sync
from app.plugins.downloadmanagerlocal.service import sync_delete as service

_fixtures = runpy.run_path(str(Path(__file__).with_name("test_sync_delete_local_bridge.py")))
bridge_case, queued = (_fixtures[name] for name in ("bridge_case", "queued"))
HOST = "https://mv.invalid"
SECRET = "muvyo-" + "unit-test-only"


class Server:
    """模拟真实的分别分页、路径复用、旧事件残留与写后回读。"""

    def __init__(self):
        self.files = {}
        self.records = {}
        self.strm_exists = {}
        self.status_queries = []
        self.events = {}
        self.receipts = []
        self.writes = []
        self.previews = []
        self.preview_changes = {}
        self.fail_after_write = False
        self.publish("A.mkv", 1)

    def publish(self, name, number):
        cloud = "/media/" + name
        strm = "/strm/" + PurePosixPath(name).stem + ".strm"
        storage = {"storage_type": "115", "storage_slug": "drive"}
        info = dict(storage, path=cloud, file_id=str(1000 + number), pick_code=f"ticket-{number}",
                    size=100, is_dir=False)
        self.files[cloud] = info
        self.records[strm] = dict(storage, id=number, source_path=cloud, strm_path=strm, pick_code=info["pick_code"])
        self.events[number] = dict(storage, id=number, dest_path=cloud, strm_path=strm, status="processed",
                                   is_directory=False, mode="move", file_path="/library/" + name)

    def remove_old(self):
        self.events.pop(1, None)
        self.records.pop("/strm/A.strm", None)
        self.files.pop("/media/A.mkv", None)

    def receipt(self, status="deleted", event_type="media_del", **changes):
        target = {"storage_type": "115", "storage_slug": "drive", "file_id": "1001", "cloud_file": "/media/A.mkv",
                      "strm_path": "/strm/A.strm", "strm_content": SECRET}
        target.update(changes)
        self.receipts.append({"id": len(self.receipts) + 1, "event_type": event_type, "item_path": "/emby/A.strm",
                                  "created_at": datetime.now().astimezone().isoformat(), "delete_status": status,
                                  "delete_target": json.dumps(target)})

    def client(self, *, headers, verify):
        assert verify and headers == {"X-API-Key": SECRET, "Authorization": f"Bearer {SECRET}"}
        return self

    def request(self, method, url, *, timeout, allow_redirects, raise_exception, **kwargs):
        write = method == "DELETE" or url.endswith("/files/115/delete")
        read_timeout = 20 if url.endswith("/files/115/info") else 8
        assert 0 < timeout <= (60 if write else read_timeout) and not allow_redirects and raise_exception
        if url.endswith("/files/115/info"):
            self.info_timeout = timeout
        if write:
            self.write_timeout = timeout
        assert url.startswith(HOST + "/api/v1/")
        data = self.route(method, url.split("/api/v1/")[1], kwargs.get("params", {}), kwargs.get("json", {}))
        return SimpleNamespace(status_code=200, json=lambda: {"success": True, "data": deepcopy(data)})

    def route(self, method, path, params, body):
        if method == "GET":
            if path == "files/115/info":
                if params["path"] == "/media":
                    return {"info": {"path": "/media", "storage_slug": "drive", "storage_type": "115", "is_dir": True}}
                return {"info": self.files.get(params["path"])}
            if path == "files/cloud/browse":
                items = list(self.files.values())
                return {"current_path": "/media", "storage": "drive", "storage_type": "115", "data": items,
                            "total": len(items), "offset": 0, "count": len(items)}
            rows = {"monitor/events": list(self.events.values()), "strm/records": list(self.records.values()),
                    "webhook/events": self.receipts}[path]
            return {"items": rows, "total": len(rows), "page": params["page"]}
        if method == "POST" and path == "strm/records/cloud-status":
            target, = body["paths"]
            self.status_queries.append(target)
            row = self.records.get(target)
            exists = self.strm_exists.get(target, bool(row))
            return {"strm_details": [{"strm_path": target, "matched": bool(row), "strm_exists": exists,
                                          "records": [row] if row else [], "reason": "" if row else "not_found"}]}
        if method == "POST" and path == "files/115/delete/strm-preview":
            self.previews.append(body)
            result = {"strm_count": 1, "unverified_count": 0, "unresolved_count": 0, "affected": [self.records["/strm/A.strm"]]}
            result.update(self.preview_changes)
            return result
        self.writes.append((method, path, params or body))
        if method == "DELETE" and path == "monitor/events/1" and params == {"cascade": "false"}:
            self.events.pop(1)
        else:
            self.remove_old()
        if self.fail_after_write:
            raise TimeoutError(SECRET)
        return {}


@pytest.fixture
def case(monkeypatch):
    plugin, adapter = bridge_case()
    plugin._sync_delete_mv_enabled = True
    plugin._sync_delete_mv_host = HOST
    plugin._sync_delete_mv_api_key = SECRET
    plugin._transfer_active = False
    server = Server()
    monkeypatch.setattr(muvyo, "RequestUtils", server.client)
    monkeypatch.setattr(sync, "SyncDeleteAdapter", lambda *_: adapter)
    return plugin, adapter, server


def reorganize(case, dest="B.mkv", *, publish=True):
    """从宿主拦截和完成入口触发，包括拦截前已清理历史的手动重整。"""
    plugin, adapter, server = case
    runtime = plugin._sync_delete_runtime = service.DeleteRuntime(plugin)
    runtime.mv_transfers = sync.TransferSnapshots(runtime, config_for(plugin))
    source = {"path": "/downloads/A.mkv", "storage": "local", "size": 100}
    target = {"path": "/library/" + dest, "storage": "local"}
    row = adapter.records.pop()
    before = {"fileitem": source, "target_path": target["path"], "target_storage": "local"}
    DownloadManagerLocal.on_transfer_intercept(plugin, SimpleNamespace(event_data=before))
    if publish:
        server.publish(dest, 2)
    adapter.records.append(dict(row, id=2, dest=target["path"]))
    after = {"fileitem": source, "transferinfo": {"success": True, "target_item": target}, "transfer_history_id": 2}
    DownloadManagerLocal.on_transfer_complete(plugin, SimpleNamespace(event_data=after))
    job, = runtime.jobs().values()
    assert SECRET not in str(job) and "ticket-" not in str(job)
    return runtime, job


@pytest.mark.parametrize(("dest", "cascade"), [("A.mkv", "false"), ("A.mp4", "false"), ("B.mkv", "true")])
def test_transfer_only_deletes_the_correct_event(case, dest, cascade):
    plugin, adapter, server = case
    runtime, job = reorganize(case, dest)
    runtime.execute(job, adapter)
    assert server.writes == [("DELETE", "monitor/events/1", {"cascade": cascade})]
    assert len(server.records) == 1 and 2 in server.events and not server.previews
    assert job["state"] == "completed" and not adapter.calls and adapter.tasks
    assert SECRET not in str(plugin.data) and SECRET not in str(service._result_card(job))


def test_shared_cloud_alone_also_forbids_cascade(case):
    plugin, _, server = case
    client = muvyo.Muvyo(plugin, config_for(plugin), time() + 5)
    old = {"cloud": "/media/A.mkv", "strm": "/strm/A.strm", "event_id": 1, "file_id": "1001"}
    client.delete(old, dict(old, strm="/elsewhere/A.strm", event_id=2, file_id="1002"))
    assert server.writes == [("DELETE", "monitor/events/1", {"cascade": "false"})]


def test_historical_preview_binds_exact_path_and_id(case):
    _, adapter, server = case
    server.events.clear()
    runtime, job = reorganize(case)
    runtime.execute(job, adapter)
    expected = {"storage": "drive", "items": [{"id": "1001", "path": "/media/A.mkv"}]}
    assert server.previews == [expected]
    assert server.writes == [("POST", "files/115/delete", dict(expected, file_ids=["1001"], delete_strm=True))]
    assert not adapter.calls and job["state"] == "completed"


def test_deep_delete_confirms_historical_library_record(case):
    """神医回执按旧 LK 记录映射的云端路径和本地 STRM 核对。"""
    plugin, adapter, server = case
    plugin._sync_delete_source_paths = "/downloads"
    plugin._sync_delete_source_aliases = "/vol2/1000/downloads#/downloads"
    adapter.records[0].update(dest="/vol2/1000/library/A.mkv", dest_storage="local",
                              dest_fileitem={"size": 100})
    runtime, job = queued(plugin)

    with pytest.raises(DeleteRetryable, match="media_del"):
        runtime.execute(job, adapter)
    server.receipt()
    server.remove_old()
    runtime.execute(job, adapter)

    assert job["state"] == "completed"
    assert not adapter.records and not adapter.tasks


def test_transfer_snapshots_capture_historical_library_record(case):
    """初始化时预读旧 LK 目标，重整成功后仍提交唯一旧快照。"""
    plugin, adapter, server = case
    plugin._sync_delete_source_paths = "/downloads"
    plugin._sync_delete_source_aliases = "/vol2/1000/downloads#/downloads"
    adapter.records[0].update(dest="/vol2/1000/library/A.mkv", dest_storage="local",
                              dest_fileitem={"size": 100})

    runtime, job = reorganize(case, "B.mkv")

    assert job["event"]["old"]["library"] == "/library/A.mkv"
    assert job["event"]["paths"] == ["/library/B.mkv"]
    runtime.execute(job, adapter)
    assert job["state"] == "completed"
    assert server.writes == [("DELETE", "monitor/events/1", {"cascade": "true"})]


@pytest.mark.parametrize("changes", [{"unverified_count": 1}, {"unresolved_count": 1}, {"strm_count": 2},
                                     {"affected": [{"id": 999}]}, {"affected": []}])
def test_historical_preview_rejects_uncertainty(case, changes):
    _, adapter, server = case
    server.events.clear()
    server.preview_changes = changes
    runtime, job = reorganize(case)
    with pytest.raises(DeleteRejected, match="预览"):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes


def add_other_record(server, path, exists, *, stem="/A", record_id=8231):
    """模拟数据库仍匹配，但磁盘状态独立于该记录的旧挂载。"""
    server.records[path] = {"id": record_id, "source_path": "/media" + stem + ".mkv", "strm_path": path,
                            "storage_type": "115", "storage_slug": "drive", "pick_code": "ticket-1"}
    server.strm_exists[path] = exists


@pytest.mark.parametrize("washed", [False, True])
def test_reorganized_ignores_missing_retired_strm_only(case, washed):
    """旧快照、写前复核与洗版完成回读均允许已退役的空路径。"""
    _, adapter, server = case
    other = "/med.115/strm/A.strm"
    add_other_record(server, other, False)
    runtime, job = reorganize(case)
    assert job["event"]["old"]["record_id"] == 1
    if washed:
        server.remove_old()
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.calls
    assert server.writes == ([] if washed else [("DELETE", "monitor/events/1", {"cascade": "true"})])
    assert set(server.records) == {other, "/strm/B.strm"}


def test_wash_already_complete(case):
    _, adapter, server = case
    runtime, job = reorganize(case)
    server.remove_old()
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and "洗版" in job["mv_result"]
    assert not adapter.calls and not server.writes


@pytest.mark.parametrize("conflict", ["event", "record", "file", "history", "stop", "same_entity"])
def test_uncertain_ownership_keeps_both_versions(case, conflict):
    _, adapter, server = case
    runtime, job = reorganize(case)
    if conflict == "event":
        server.events[3] = dict(server.events[1], id=3)
    if conflict == "record":
        server.records["/strm/A.strm"]["id"] = 3
    if conflict == "file":
        server.files["/media/A.mkv"]["file_id"] = "9999"
    if conflict == "history":
        adapter.records[0]["id"] = 3
    if conflict == "stop":
        runtime.stop.set()
    if conflict == "same_entity":
        server.files["/media/B.mkv"]["file_id"] = "1001"
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes


def test_wait_for_upload_and_read_back_after_ambiguous_write(case, monkeypatch):
    plugin, adapter, server = case
    runtime, job = reorganize(case, publish=False)
    with pytest.raises(DeleteRetryable):
        runtime.execute(job, adapter)
    assert not server.writes
    server.publish("B.mkv", 2)
    server.fail_after_write = True
    waits = []
    monkeypatch.setattr(runtime.stop, "wait", waits.append)
    runtime.execute(job, adapter)
    job = runtime.jobs()[job["id"]]
    assert waits == [2] and server.write_timeout == 60
    assert SECRET not in str(plugin.data) and "side_effect_operation" not in job
    assert job["side_effects_started"] and not runtime._schedule_retry(job, "timeout")
    assert job["state"] == "completed" and len(server.writes) == 1 and not adapter.calls


@pytest.mark.parametrize("fault", ["event", "replaced", "missing_new"])
def test_timeout_never_replays_an_unconfirmed_write(case, monkeypatch, fault):
    plugin, adapter, server = case
    runtime, job = reorganize(case)
    server.fail_after_write = True
    old_event = server.events[1]

    def during_wait(delay):
        assert delay == 2 and len(server.writes) == 1
        if fault == "event":
            server.events[1] = old_event
        elif fault == "replaced":
            server.publish("A.mkv", 3)
        else:
            server.files.clear()

    monkeypatch.setattr(runtime.stop, "wait", during_wait)
    for _ in range(2):
        with pytest.raises(DeleteRejected):
            runtime.execute(job, adapter)
        job = runtime.jobs()[job["id"]]
        assert job["side_effect_operation"] == "mv_delete_pending" and not runtime._schedule_retry(job, "timeout")
    assert len(server.writes) == 1 and not adapter.calls and SECRET not in str(plugin.data)


@pytest.mark.parametrize("redundant", ["failed", "skipped", "not_found"])
def test_deep_receipt_recognizes_mp_series_id_and_mv_episode_id(case, redundant):
    plugin, adapter, server = case
    runtime, job = queued(plugin)
    job["event"].update(kind="episode", item_id="84988", media_source="themoviedb", media_id="286171",
                        season=1, episode=39)
    adapter.records[0].update(media_source="themoviedb", media_id="286171", seasons="S01", episodes="E39")
    server.receipt(redundant, storage_type=None)
    server.remove_old()
    with pytest.raises(DeleteRetryable):
        runtime.execute(job, adapter)
    assert not adapter.calls
    server.receipt(event_type="deep.delete")
    item = {"Id": "86134", "SeriesId": "84988", "Type": "Episode"}
    server.receipts[-1].update(item_id="86134", raw_data=json.dumps({"Item": item, "extra": SECRET}))
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.tasks and not adapter.records
    assert not server.writes and SECRET not in str(plugin.data)


@pytest.mark.parametrize("conflict", ["storage", "file_id", "item", "pending", "local", "cloud", "record"])
def test_conflicting_receipt_or_replacement_preserves_local_files(case, conflict):
    plugin, adapter, server = case
    runtime, job = queued(plugin)
    server.receipt("pending" if conflict == "pending" else "failed",
                   file_id="2222" if conflict == "file_id" else "1001",
                   storage_slug="other" if conflict == "storage" else "drive")
    server.receipt(event_type="deep.delete")
    if conflict == "item":
        job["event"]["item_id"] = "expected"
        server.receipts[-1]["item_id"] = "other"
    if conflict != "cloud":
        server.remove_old()
    if conflict == "local":
        adapter.put("local", "/strm/A.strm")
    if conflict == "record":
        server.publish("A.mp4", 2)
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes


def directory_case(case, kind, *, individual=False):
    """通过正常删除队列、映射和 HTTP 适配器处理一剧两集。"""
    plugin, adapter, server = case
    server.remove_old()
    folder = "/Series/Season 01" if kind == "season" else "/Series"
    event = event_snapshot({"event": "deep.delete", "channel": "emby", "server_name": "Emby",
                            "item_path": "/emby" + folder, "media_type": kind, "season_id": 1,
                            "media_id": "286171", "media_source": "themoviedb"})
    row = adapter.records.pop()
    for number in (1, 2):
        stem = f"/Series/Season 01/E{number:02d}"
        src = f"/downloads/E{number:02d}.mkv"
        adapter.put("local", src)
        adapter.records.append(dict(row, id=number, src=src, src_fileitem={"size": 100},
                                    dest="/library" + stem + ".mkv",
                                    media_id="286171", media_source="themoviedb", seasons="S01", episodes=f"E{number:02d}"))
        if individual:
            server.receipt(event_type="deep.delete", cloud_file="/media" + stem + ".mkv",
                           strm_path="/strm" + stem + ".strm", file_id=str(1000 + number))
            server.receipts[-1]["item_path"] = "/emby" + stem + ".strm"
    for task in adapter.tasks.values():
        task["files"] = [r["src"] for r in adapter.records]
    if not individual:
        target = {"type": "folder", "cloud_file": "/media" + folder, "storage_slug": "drive"}
        for action, status in [("media_del", "skipped"), ("deep.delete", "deleted")]:
            if status == "deleted":
                target.update(cloud_file_id="3547685256960148521", storage_type="115",
                              item_path="/strm" + folder, matched_records=2, db_records=3)
            server.receipts.append({"id": len(server.receipts) + 1, "event_type": action,
                                    "item_path": "/emby" + folder, "delete_status": status,
                                    "created_at": datetime.now().astimezone().isoformat(), "delete_target": json.dumps(target)})
    runtime = service.DeleteRuntime(plugin)
    job_id = runtime.submit(event)
    return runtime, runtime.jobs()[job_id]


def test_deep_delete_ignores_missing_retired_strm(case):
    """单集只剩旧挂载记录时仍须核验目标 STRM 消失。"""
    plugin, adapter, server = case
    runtime, job = queued(plugin)
    server.receipt()
    server.remove_old()
    other = "/med.115/strm/A.strm"
    add_other_record(server, other, False)
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.records and not server.writes
    assert set(server.status_queries) == {other, "/strm/A.strm"}


def test_directory_reuses_missing_status_only_within_one_round(case):
    """目录终检复用逐集证据，下一轮重新识别恢复的外库文件。"""
    _, adapter, server = case
    runtime, job = directory_case(case, "series")
    paths = []
    for number in (1, 2, 30):
        stem = f"/Series/Season 01/E{number:02d}"
        paths.append("/med.115/strm" + stem + ".strm")
        add_other_record(server, paths[-1], False, stem=stem, record_id=8200 + number)
    server.strm_exists[paths[-1]] = True
    with pytest.raises(DeleteRejected, match="目录内仍有 STRM|路径冲突"):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes
    assert all(server.status_queries.count(path) == 1 for path in paths)
    server.strm_exists[paths[-1]] = False
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.records and not server.writes
    assert all(server.status_queries.count(path) == 2 for path in paths)


@pytest.mark.parametrize("transfer", [False, True])
@pytest.mark.parametrize(("path", "exists"), [
    ("/external/A.strm", True), ("/external/A.strm", None), ("/external/A.strm", 0),
    ("/strm/other.strm", False), ("/second-local/A.strm", False), ("/second-emby/A.strm", False),
])
def test_conflicting_strm_protects_both_libraries(case, transfer, path, exists):
    """现用映射内或未明确消失的其他路径，必须阻断深删和重整。"""
    plugin, adapter, server = case
    plugin._sync_delete_cloud_paths += "\n/second-emby#/second-local#/other-cloud"
    add_other_record(server, path, exists)
    if transfer:
        runtime, job = reorganize(case)
    else:
        runtime, job = queued(plugin)
        server.receipt()
        server.remove_old()
    with pytest.raises(DeleteRejected, match="路径冲突"):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes and adapter.records and adapter.tasks
    assert (path in server.status_queries) == path.startswith("/external/")


@pytest.mark.parametrize("kind", ["season", "series"])
@pytest.mark.parametrize("individual", [False, True])
def test_directory_confirms_every_file_before_local_cleanup(case, kind, individual):
    _, adapter, server = case
    runtime, job = directory_case(case, kind, individual=individual)
    runtime.execute(job, adapter)
    assert server.info_timeout == 20
    assert job["state"] == "completed" and not adapter.records and not adapter.tasks and not server.writes
    for number in (1, 2):
        assert ("file", "local", f"/downloads/E{number:02d}.mkv") in adapter.calls


@pytest.mark.parametrize("fault", [None, "only_media_del", "duplicate", "kind", "item", "storage_slug",
                                   "cloud_file_id", "cloud_file", "item_path", "type"])
def test_directory_double_success_requires_identical_deep_delete(case, fault):
    """同目录可收到两种成功回执，必须有唯一深删回执且全部身份一致。"""
    _, adapter, server = case
    runtime, job = directory_case(case, "series")
    media, deep = server.receipts
    deep.update(item_type="Series", item_id="84408")
    media.update(item_type="Series", item_id="", delete_status="deleted", delete_target=deep["delete_target"])
    if fault == "only_media_del":
        server.receipts.remove(deep)
    elif fault == "duplicate":
        server.receipts.append(dict(media, id=3))
    elif fault == "kind":
        media["item_type"] = "Season"
    elif fault == "item":
        media["item_id"] = "84409"
    elif fault:
        target = json.loads(media["delete_target"])
        target[fault] = "9999"
        media["delete_target"] = json.dumps(target)
    if fault:
        with pytest.raises(DeleteRejected):
            runtime.execute(job, adapter)
        assert not adapter.calls and not server.writes and len(adapter.records) == 2
    else:
        runtime.execute(job, adapter)
        assert job["state"] == "completed" and not adapter.records and not adapter.tasks and not server.writes


@pytest.mark.parametrize("fault", ["directory", "cloud", "local", "strm", "orphan", "alias", "missing", "extra", "id"])
def test_directory_partial_deletion_keeps_the_entire_plan(case, fault):
    _, adapter, server = case
    runtime, job = directory_case(case, "series", individual=fault == "missing")
    if fault == "directory":
        server.files["/media/Series"] = {"storage_slug": "drive", "storage_type": "115",
                                         "is_dir": True, "path": "/media/Series"}
    if fault == "cloud":
        server.publish("Series/Season 01/E02.mkv", 2)
    if fault == "local":
        adapter.put("local", "/strm/Series", "dir")
    if fault == "strm":
        adapter.put("local", "/strm/Series/Season 01/E02.strm")
    if fault == "orphan":
        server.records["orphan"] = {"id": 4, "strm_path": "/strm/Series/unrelated.strm"}
    if fault == "alias":
        adapter.records[1]["dest"] = "/library/Series/Season 01/E01.mp4"
    if fault == "missing":
        server.receipts.pop()
    if fault == "extra":
        server.receipt()
        server.receipts[-1]["item_path"] = "/emby/Series/other.strm"
    if fault == "id":
        server.receipts[-1]["item_id"] = "wrong"
        job["event"]["item_id"] = "expected"
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert job["plan"] and not adapter.calls and not server.writes and len(adapter.records) == 2


@pytest.mark.parametrize("cloud_enabled", [True, False])
def test_deep_delete_polls_then_releases_only_local_tasks(case, cloud_enabled):
    plugin, adapter, server = case
    plugin._sync_delete_cloud = cloud_enabled
    runtime, job = queued(plugin)
    assert 119 <= job["mv_deadline"] - job["created_at"] <= 121
    with pytest.raises(DeleteRetryable, match="media_del"):
        runtime.execute(job, adapter)
    server.receipt()
    with pytest.raises(DeleteRetryable, match="仍在"):
        runtime.execute(job, adapter)
    assert not adapter.calls
    server.remove_old()
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.tasks and not adapter.records
    assert SECRET not in history(plugin).model_dump_json()
    assert ("file", "local", "/downloads/A.mkv") in adapter.calls
    assert ("115网盘Plus", "/media/A.mkv") in adapter.items and not server.writes
    assert SECRET not in str(plugin.data) and SECRET not in str(service._result_card(job))


@pytest.mark.parametrize("reason", ["failed", "skipped", "not_found", "timeout", "new_file", "new_strm",
                                    "old_record", "local", "wrong_path", "duplicate", "stale", "renamed", "io"])
def test_deep_delete_never_acts_before_positive_confirmation(case, reason):
    plugin, adapter, server = case
    runtime, job = queued(plugin)
    server.receipt(reason if reason in {"failed", "skipped", "not_found"} else "deleted")
    if reason not in {"not_found", "old_record"}:
        server.remove_old()
    if reason == "old_record":
        server.files.clear()
    if reason == "timeout":
        job["mv_deadline"] = time() - 1
    if reason == "new_file":
        server.publish("A.mkv", 2)
    if reason == "new_strm":
        server.publish("A.mp4", 2)
    if reason == "local":
        adapter.put("local", "/strm/A.strm")
    if reason == "wrong_path":
        server.receipts.clear()
        server.receipt(cloud_file="/media/B.mkv")
    if reason == "duplicate":
        server.receipt()
    if reason == "stale":
        server.receipts[0]["created_at"] = "2020-01-01T11:22:33"
    if reason == "renamed":
        server.publish("renamed.mkv", 1)
    if reason == "io":
        def fail(*args, **kwargs):
            raise TimeoutError(SECRET)
        server.request = fail
    with pytest.raises(DeleteRejected) as exc:
        runtime.execute(job, adapter)
    assert not adapter.calls and adapter.tasks and adapter.records and not server.writes
    assert SECRET not in str(exc.value) and SECRET not in str(plugin.data)


def test_config_defaults_and_independent_host_key_fallback():
    assert {k: v for k, v in DEFAULTS.items() if k.startswith("sync_delete_mv_")} == {
        "sync_delete_mv_enabled": False, "sync_delete_mv_host": "", "sync_delete_mv_api_key": ""}
    servers = [{"type": "emby"}, {"type": "mediavault", "config": {"host": HOST + "/", "apikey": SECRET}}]
    plugin = SimpleNamespace(systemconfig=SimpleNamespace(get=lambda _: servers))
    assert muvyo.connection(plugin, {}) == (HOST, SECRET)
    assert muvyo.connection(plugin, {"sync_delete_mv_host": HOST + "/mv"}) == (HOST + "/mv", SECRET)
    assert muvyo.connection(plugin, {"sync_delete_mv_api_key": "explicit"}) == (HOST, "explicit")
    servers.append({"type": "mediavault", "config": {"host": "http://other.invalid", "apikey": "other"}})
    with pytest.raises(DeleteRejected):
        muvyo.connection(plugin, {})
    before = {k: v for k, v in DEFAULTS.items() if not k.startswith("sync_delete_mv_")}
    assert fingerprint(before) == fingerprint(dict(DEFAULTS, sync_delete_mv_api_key=SECRET))
    assert fingerprint(dict(DEFAULTS, sync_delete_mv_enabled=True, sync_delete_mv_api_key=SECRET)) != fingerprint(before)


@pytest.mark.parametrize("name", ["library.deleted", "media_del"])
def test_only_emby_deep_delete_can_queue_local_cleanup(case, name):
    plugin, adapter, server = case
    plugin._sync_delete_runtime = service.DeleteRuntime(plugin)
    event = SimpleNamespace(event_data={"event": name, "channel": "emby", "item_path": "/emby/A.strm"})
    assert not service.receive_webhook(plugin, event)["accepted"]
    assert not plugin._sync_delete_runtime.jobs() and not server.writes and not adapter.calls


@pytest.mark.parametrize("fault", ["missing_directory", "duplicate_page", "missing_page", "wrong_drive"])
def test_directory_verification_is_complete_even_if_mv_pruned_empty_folders(case, fault):
    plugin, adapter, server = case
    server.receipt()
    server.remove_old()
    route = server.route

    def respond(method, path, params, body):
        if path == "files/115/info" and fault == "missing_directory":
            return {"info": None}
        data = route(method, path, params, body)
        if path == "files/cloud/browse":
            if fault == "missing_directory":
                assert params["path"] == "/"
                data["current_path"] = "/"
            if fault == "duplicate_page":
                item = {"path": "/media/other.mkv", "file_id": "222", "storage_slug": "drive", "storage_type": "115"}
                data.update(total=2, data=[item, item])
            if fault == "missing_page":
                data["total"] = 1
            if fault == "wrong_drive":
                data["storage"] = "different"
        return data

    server.route = respond
    runtime, job = queued(plugin)
    if fault == "missing_directory":
        runtime.execute(job, adapter)
        assert job["state"] == "completed"
    else:
        with pytest.raises(DeleteRejected):
            runtime.execute(job, adapter)
        assert not adapter.calls


def test_worker_releases_operation_lock_and_expires_without_writes(case, monkeypatch):
    """真实队列等待时其它下载器可以取得操作锁，到时只转人工。"""
    plugin, adapter, server = case
    plugin._sync_delete_notify = False
    runtime, job = queued(plugin)
    monkeypatch.setattr(service, "SyncDeleteAdapter", lambda *_: adapter)
    entered, release = Event(), Event()
    route = server.route

    def block(method, path, params, body):
        if path == "webhook/events":
            entered.set()
            assert release.wait(5)
        return route(method, path, params, body)

    server.route = block
    worker = Thread(target=runtime.run, daemon=True)
    worker.start()
    guard = service.operation_lock(plugin)
    try:
        assert entered.wait(5)
        assert guard.acquire(timeout=1)
        guard.release()
        assert runtime.jobs()[job["id"]]["state"] == "running"
        release.set()
        runtime.queue.join()
        pending = runtime.jobs()[job["id"]]
        assert pending["state"] == "retry_wait" and pending["auto_retry_count"] == 1
        assert pending["auto_retry_at"] <= pending["mv_deadline"]
        monkeypatch.setattr(service, "time", lambda: job["mv_deadline"] + 1)
        with pytest.raises(DeleteRejected, match="120 秒"):
            runtime.execute(pending, adapter)
        assert not runtime._schedule_retry(pending, "timeout")
        assert not adapter.calls and not server.writes
    finally:
        release.set()
        runtime.stop.set()
        worker.join(3)
        if runtime.retry_thread:
            runtime.retry_thread.join(3)


def test_changed_identity_during_preview_blocks_write(case):
    _, adapter, server = case
    server.events.clear()
    runtime, job = reorganize(case)
    route = server.route

    def respond(method, path, params, body):
        data = route(method, path, params, body)
        if path.endswith("strm-preview"):
            server.files["/media/A.mkv"]["file_id"] = "7777"
        return data

    server.route = respond
    with pytest.raises(DeleteRejected, match="预览后"):
        runtime.execute(job, adapter)
    assert not adapter.calls and not server.writes
