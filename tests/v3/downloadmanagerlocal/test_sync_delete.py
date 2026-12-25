"""同步删除的端到端领域测试；所有下载器、文件和宿主记录均为隔离替身。"""

from copy import deepcopy
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.model.sync_delete import (
    DEFAULTS,
    JOBS_KEY,
    DeleteRejected,
    DeleteRetryable,
    DeleteSkipped,
    event_snapshot,
    mapped_scope,
)
from app.plugins.downloadmanagerlocal.service import cleanup
from app.plugins.downloadmanagerlocal.service import sync_delete as service


class Plugin:
    def __init__(self):
        self._enabled = True
        for key, value in DEFAULTS.items():
            setattr(self, "_" + key, deepcopy(value))
        self._sync_delete_enabled = True
        self._sync_delete_servers = ["Emby"]
        self._sync_delete_cloud_paths = "/emby#/strm#/media"
        self._sync_delete_source_paths = "/downloads"
        self.data = {"QB1-source": {"to_download": "QB2", "to_download_id": "target"},
                     "iyuu_source": [{"downloader": "QB2", "torrents": ["seed"]}]}

    def get_data(self, key=None):
        return deepcopy(self.data if key is None else self.data.get(key))

    def save_data(self, key, value):
        self.data[key] = deepcopy(value)

    def del_data(self, key):
        self.data.pop(key, None)


class Adapter:
    def __init__(self):
        self.calls = []
        self.items = {}
        self.put("local", "/downloads", "dir")
        self.put("local", "/downloads/A.mkv")
        self.put("115网盘Plus", "/media/A.mkv")
        self.records = [{"id": 1, "src": "/downloads/A.mkv", "src_storage": "local",
                         "dest": "/media/A.mkv", "dest_storage": "115网盘Plus",
                         "downloader": "QB1", "download_hash": "source", "mode": "copy"}]
        self.tasks = {}
        for torrent_id in ("target", "seed"):
            self.tasks[("QB2", torrent_id)] = {
                "downloader": "QB2", "id": torrent_id, "hash": torrent_id,
                "save_path": "/downloads", "files": ["/downloads/A.mkv"],
                "identity": [torrent_id, 100, "/downloads"], "state": "uploading"}

    def put(self, storage, path, kind="file"):
        self.items[(storage, path)] = {"storage": storage, "path": path, "type": kind,
                                      "name": path.rsplit("/", 1)[-1], "fileid": path,
                                      "identity": [path, 100], "size": 100}

    def servers(self):
        return ["Emby"]

    def histories(self, search="", source=""):
        return [deepcopy(row) for row in self.records
                if (not source or row["src"] == source) and (not search or search in row["dest"])]

    def lookup(self, storage, path, root):
        return deepcopy(self.items.get((storage, path)))

    def source_root(self, path):
        assert path.startswith("/downloads/")
        return "/downloads"

    def download_files(self, torrent_hash="", path=""):
        return [{"id": 11, "downloader": "QB1", "download_hash": "source", "fullpath": path,
                 "savepath": "/downloads", "state": 1}]

    def children(self, parent):
        return [deepcopy(item) for item in self.items.values() if item["storage"] == parent["storage"]
                and item["path"].rsplit("/", 1)[0] == parent["path"]]

    def torrent(self, downloader, torrent_id):
        return deepcopy(self.tasks.get((downloader, torrent_id)))

    def pause(self, task):
        self.calls.append(("pause", task["id"]))

    def remove(self, task):
        self.calls.append(("remove", task["id"]))
        self.tasks.pop((task["downloader"], task["id"]), None)

    def delete_file(self, target):
        key = (target["storage"], target["path"])
        if key in self.items and self.items[key]["identity"] != target["identity"]:
            raise DeleteRejected("目标身份改变")
        self.calls.append(("file", target["storage"], target["path"]))
        self.items.pop(key, None)

    def mark_source_deleted(self, path):
        self.calls.append(("mark", path))

    def mark_download_record_deleted(self, record):
        self.calls.append(("download_record", record["id"]))

    def delete_record(self, row):
        self.calls.append(("record", row["id"]))
        self.records = [item for item in self.records if item["id"] != row["id"]]


def event(path="/emby/A.strm"):
    return event_snapshot({"event": "deep.delete", "channel": "emby", "server_name": "Emby",
                           "item_path": path, "item_name": "A"})


def queued(plugin):
    runtime = service.DeleteRuntime(plugin)
    job_id = runtime.submit(event())
    return runtime, runtime.jobs()[job_id]


def test_existing_transfer_and_iyuu_records_clean_full_chain():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    runtime.execute(job, adapter)
    assert job["state"] == "completed"
    assert not adapter.tasks and not adapter.records
    assert ("115网盘Plus", "/media/A.mkv") not in adapter.items
    assert ("local", "/downloads/A.mkv") not in adapter.items
    assert adapter.calls[:2] == [("pause", "seed"), ("pause", "target")]
    assert adapter.calls[-1] == ("record", 1)
    assert sum(call[0] == "file" and call[1] == "local" for call in adapter.calls) == 1


def test_directory_episode_event_matches_series_season_and_episode_exactly():
    plugin, adapter = Plugin(), Adapter()
    adapter.records = [
        {"id": 1, "src": "", "dest": "/media/Series/Season 01/E02.mkv",
         "dest_storage": "115网盘Plus", "media_source": "themoviedb",
         "media_id": "123", "seasons": "S01", "episodes": "E02"},
        {"id": 2, "src": "", "dest": "/media/Series/Season 01/E03.mkv",
         "dest_storage": "115网盘Plus", "media_source": "themoviedb",
         "media_id": "123", "seasons": "S01", "episodes": "E03"},
        {"id": 3, "src": "", "dest": "/media/Series/Season 01/E02-alt.mkv",
         "dest_storage": "115网盘Plus", "media_source": "themoviedb",
         "media_id": "123", "seasons": "S02", "episodes": "E02"},
        {"id": 4, "src": "", "dest": "/media/Series/Season 01/E02-other.mkv",
         "dest_storage": "115网盘Plus", "media_source": "themoviedb",
         "media_id": "999", "seasons": "S01", "episodes": "E02"},
    ]
    plugin._sync_delete_cloud = False
    plugin._sync_delete_source = False
    plugin._sync_delete_torrents = False
    snapshot = event_snapshot({
        "event": "deep.delete", "channel": "emby", "server_name": "Emby",
        "item_path": "/emby/Series/Season 01", "media_type": "episode",
        "media_source": "themoviedb", "media_id": "123",
        "season_id": 1, "episode_id": 2,
    })

    plan = service.build_plan(plugin, snapshot, service.config_for(plugin), adapter)

    assert [row["id"] for row in plan["records"]] == [1]


def test_same_hash_download_root_inference_requires_downloader_identity():
    plugin, adapter = Plugin(), Adapter()
    plugin.data = {"TR-shared": {"to_download": "TR2", "to_download_id": "independent"}}
    adapter.records[0].update(downloader="QB1", download_hash="shared")
    adapter.download_files = lambda **_: [{
        "id": 12, "downloader": "QB1", "download_hash": "shared",
        "fullpath": "/downloads/A.mkv", "savepath": "/downloads", "state": 1,
    }]

    plan = service.build_plan(plugin, event(), service.config_for(plugin), adapter)

    assert {tuple(node) for node in plan["related_nodes"]} == {("QB1", "shared")}
    assert not any(task["downloader"] in {"TR", "TR2"} for task in plan["tasks"])


def test_episode_in_pack_preserves_other_files_and_pauses_all_relatives():
    plugin, adapter = Plugin(), Adapter()
    adapter.put("local", "/downloads/B.mkv")
    for task in adapter.tasks.values():
        task["files"].append("/downloads/B.mkv")
    runtime, job = queued(plugin)
    runtime.execute(job, adapter)
    assert job["state"] == "completed"
    assert len(adapter.tasks) == 2
    assert ("local", "/downloads/B.mkv") in adapter.items
    assert all(task["status"] == "paused" for task in job["plan"]["tasks"])
    assert not any(call[0] == "remove" for call in adapter.calls)


def test_cloud_failure_keeps_source_tasks_and_history_then_retries_only_pending():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    original = adapter.delete_file
    def fail(target):
        raise DeleteRejected("云端核验失败")
    adapter.delete_file = fail
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert adapter.records and adapter.tasks
    assert ("local", "/downloads/A.mkv") in adapter.items
    adapter.delete_file = original
    runtime.execute(job, adapter)
    assert job["state"] == "completed"


def test_retry_does_not_delete_replaced_file():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    job["plan"] = service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    adapter.items[("115网盘Plus", "/media/A.mkv")]["identity"] = ["replacement", 200]
    with pytest.raises(DeleteRejected, match="身份"):
        runtime.execute(job, adapter)
    assert adapter.records


def test_shared_source_with_retained_library_record_rejects_before_actions():
    plugin, adapter = Plugin(), Adapter()
    adapter.records.append(dict(adapter.records[0], id=2, dest="/another/A.mkv"))
    with pytest.raises(DeleteRejected, match="引用"):
        service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    assert not adapter.calls


def test_missing_file_list_or_offline_downloader_rejects_before_deletion():
    plugin, adapter = Plugin(), Adapter()
    adapter.torrent = lambda *_: (_ for _ in ()).throw(DeleteRejected("下载器不可用"))
    runtime, job = queued(plugin)
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert not adapter.calls


def test_exact_directory_boundaries_and_root_protection():
    plugin = Plugin()
    config = service.config_for(plugin)
    config["sync_delete_cloud_paths"] = "/emby/strm#/strm#/media\n/emby/strm-9kg#/strm9#/media9"
    assert mapped_scope("/emby/strm-9kg/A.strm", config)["target_path"] == "/media9/A.strm"
    for path in ("/emby/strm", "/emby/strm/../A.strm", "/unconfigured/A.strm"):
        with pytest.raises(DeleteRejected):
            mapped_scope(path, config)


def test_skip_plan_finishes_before_any_entity_operation_and_persists_reason():
    plugin = Plugin()
    runtime, job = queued(plugin)
    job["plan"] = {"version": service.PLAN_VERSION, "config_fingerprint": service.fingerprint(service.config_for(plugin)),
                   "skip_reason": "确认关系已不存在", "cloud_files": [], "source_files": [],
                   "tasks": [], "records": [], "sources": []}
    runtime.execute(job, Adapter())
    assert job["state"] == "skipped"
    assert job["skip_reason"] == "确认关系已不存在"
    assert not job.get("side_effects_started")


@pytest.mark.parametrize("job", [
    {"side_effects_started": True}, {"records_done": [1]}, {"sources_marked": ["/d/a"]},
    {"download_records_done": [1]}, {"entities_complete": True},
    {"plan": {"cloud_files": [{"status": "deleted"}]}},
    {"plan": {"source_files": [{"status": "deleted"}]}},
    {"plan": {"tasks": [{"status": "paused"}]}},
    {"plan": {"tasks": [{"status": "removed"}]}},
])
def test_side_effected_job_cannot_be_ignored_as_skipped(job):
    from app.plugins.downloadmanagerlocal.model.sync_delete_review import (
        side_effect_rejection,
    )

    candidate = {"id": "job", "records_done": [], "sources_marked": [], **job}
    assert side_effect_rejection(candidate, {})


def test_task_protection_prevents_skipped_and_malformed_protection_fails_closed():
    from app.plugins.downloadmanagerlocal.model.sync_delete_review import (
        side_effect_rejection,
    )

    candidate = {"id": "job", "plan": None}
    assert side_effect_rejection(candidate, {"task": {"job_id": "job"}})
    assert side_effect_rejection(candidate, ["unreadable"])


def test_pause_side_effect_stays_tracked_after_protection_owner_changes():
    """暂停后即使避让标记改了归属，失败任务仍须保留人工核验门禁。"""
    from app.plugins.downloadmanagerlocal.model.sync_delete import BLOCKS_KEY
    from app.plugins.downloadmanagerlocal.model.sync_delete_review import (
        side_effect_rejection,
    )

    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    original_pause = adapter.pause

    def pause_then_transfer_ownership(task):
        """模拟外部自动删除接管保护后，本次执行器立即中断。"""
        original_pause(task)
        blocks = plugin.get_data(BLOCKS_KEY) or {}
        key = task["downloader"] + "::" + task["id"]
        blocks[key]["job_id"] = "new-owner"
        plugin.save_data(BLOCKS_KEY, blocks)
        raise DeleteSkipped("暂停后需中断复核")

    adapter.pause = pause_then_transfer_ownership
    with pytest.raises(DeleteSkipped):
        runtime.execute(job, adapter)

    blocks = plugin.get_data(BLOCKS_KEY) or {}
    assert blocks[next(iter(blocks))]["job_id"] == "new-owner"
    assert job["side_effects_started"] is True
    assert side_effect_rejection(job, blocks)


def test_retryable_and_rejected_remain_distinct_for_legacy_catchers():
    assert issubclass(DeleteRetryable, DeleteRejected)
    assert issubclass(DeleteSkipped, DeleteRejected)
    assert service.AUTO_RETRY_DELAYS == (15, 45, 120)


def test_runtime_retries_three_times_without_notifying_until_exhausted(monkeypatch):
    plugin = Plugin()
    plugin._sync_delete_notify = True
    runtime = service.DeleteRuntime(plugin, retry_delays=(0, 0, 0), settle_delay=0)
    plugin._sync_delete_runtime = runtime
    job_id = runtime.submit(event())
    attempts, cards, finished, notified = [], [], Event(), Event()
    original_save = runtime.save

    def save(job, *, new_task=False):
        original_save(job, new_task=new_task)
        if job.get("state") == "failed" and job.get("auto_retry_count") == 3:
            finished.set()

    def execute(job, adapter=None):
        attempts.append(job["id"])
        raise DeleteRetryable("下载器查询失败：QB1")

    def notify(_plugin, card, **_kwargs):
        cards.append(card)
        notified.set()

    runtime.save = save
    runtime.execute = execute
    monkeypatch.setattr(service, "send_card", notify)
    worker = Thread(target=runtime.run)
    worker.start()
    try:
        assert finished.wait(5)
        assert notified.wait(2)
        job = runtime.store.get(job_id)
        assert job["state"] == "failed" and job["needs_review"] is True
        assert job["auto_retry_count"] == 3 and job["auto_retry_limit"] == 3
        assert "已自动重试 3 次" in job["error"]
        assert len(attempts) == 4
        assert len(cards) == 1
    finally:
        service.stop_runtime(plugin, join_timeout=2)
        worker.join(2)
    assert not worker.is_alive()
    assert runtime.retry_thread is None or not runtime.retry_thread.is_alive()


@pytest.mark.parametrize("persistent", [False, True])
def test_store_get_read_failure_retries_once_then_settles_or_surfaces(monkeypatch, persistent):
    """详情单次读错会短暂重读；持续读错会停止并显示未决错误。"""
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin, retry_delays=(), settle_delay=0)
    plugin._sync_delete_runtime = runtime
    job_id = runtime.submit(event())
    original_get = runtime.store.get
    attempts = []
    processed = Event()

    def flaky_get(target):
        if target == job_id:
            attempts.append(target)
            if persistent or len(attempts) == 1:
                raise RuntimeError("temporary store read failure")
        return original_get(target)

    runtime.store.get = flaky_get

    def execute(job, adapter=None):
        job.update(state="completed", completed_at=1)
        runtime.save(job)
        processed.set()

    runtime.execute = execute
    worker = Thread(target=runtime.run)
    worker.start()
    try:
        if persistent:
            deadline = __import__("time").time() + 2
            while __import__("time").time() < deadline:
                job = original_get(job_id)
                if job["state"] == "failed":
                    break
                Event().wait(0.01)
            assert job["state"] == "failed" and job["needs_review"] is True
            assert attempts == [job_id, job_id]
            total, rows = runtime.store.page(1, 10, pending_only=True)
            assert total == 1 and [row["id"] for row in rows] == [job_id]
        else:
            assert processed.wait(2)
            assert attempts == [job_id, job_id]
            assert runtime.store.get(job_id)["state"] == "completed"
    finally:
        service.stop_runtime(plugin, join_timeout=2)
        worker.join(2)


def test_exhausted_retry_is_in_pending_review_view(monkeypatch):
    """自动重试耗尽后任务进入人工待处理视图。"""
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin, retry_delays=(0,), settle_delay=0)
    plugin._sync_delete_runtime = runtime
    job_id = runtime.submit(event())
    runtime.execute = lambda job, adapter=None: (_ for _ in ()).throw(DeleteRetryable("offline"))
    worker = Thread(target=runtime.run)
    worker.start()
    try:
        deadline = __import__("time").time() + 2
        while __import__("time").time() < deadline:
            job = runtime.store.get(job_id)
            if job["state"] == "failed":
                break
            Event().wait(0.01)
        assert job["state"] == "failed"
        assert job["needs_review"] is True
        total, rows = runtime.store.page(1, 10, pending_only=True)
        assert total == 1 and [row["id"] for row in rows] == [job_id]
    finally:
        service.stop_runtime(plugin, join_timeout=2)
        worker.join(2)


def test_runtime_stops_long_retry_wait_without_orphan_scheduler():
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin, retry_delays=(60,), settle_delay=0)
    plugin._sync_delete_runtime = runtime
    job_id = runtime.submit(event())
    runtime.queue.get_nowait()
    runtime.queue.task_done()
    job = runtime.store.get(job_id)
    assert runtime._schedule_retry(job, "暂时不可用")
    scheduler = runtime.retry_thread
    assert scheduler and scheduler.is_alive()
    service.stop_runtime(plugin, join_timeout=2)
    assert not scheduler.is_alive()
    assert runtime.store.get(job_id)["state"] == "retry_wait"


@pytest.mark.parametrize("with_side_effect", [False, True])
def test_runtime_skips_silently_only_before_any_side_effect(monkeypatch, with_side_effect):
    plugin = Plugin()
    plugin._sync_delete_notify = True
    runtime = service.DeleteRuntime(plugin, retry_delays=(), settle_delay=0)
    plugin._sync_delete_runtime = runtime
    job_id = runtime.submit(event())
    cards, settled, notified = [], Event(), Event()
    original_save = runtime.save

    def save(job, *, new_task=False):
        original_save(job, new_task=new_task)
        if job.get("state") in {"failed", "skipped"}:
            settled.set()

    def execute(job, adapter=None):
        if with_side_effect:
            job["side_effects_started"] = True
        raise DeleteSkipped("关系已不存在，无需处理")

    runtime.save = save
    runtime.execute = execute
    def send_card(*args, **kwargs):
        cards.append(args[1])
        notified.set()

    monkeypatch.setattr(service, "send_card", send_card)
    worker = Thread(target=runtime.run)
    worker.start()
    try:
        assert settled.wait(3)
        if with_side_effect:
            assert notified.wait(3)
    finally:
        service.stop_runtime(plugin, join_timeout=2)
        worker.join(2)
    job = runtime.store.get(job_id)
    if with_side_effect:
        assert job["state"] == "failed" and job["needs_review"] is True
        assert len(cards) == 1
    else:
        assert job["state"] == "skipped" and job["skip_reason"] == "关系已不存在，无需处理"
        assert cards == []


def test_hash_only_old_entry_no_longer_deletes_whole_pack():
    plugin = Plugin()
    assert cleanup.cleanup_by_hash(plugin, "source")["skipped"] is True
    assert cleanup.handle_sync_delete_by_hash_event(plugin, SimpleNamespace(event_data={"hash": "source"}))["skipped"] is True


def test_graph_transferred_seed_and_cycle_are_visited_once():
    records = {"QB1-a": {"to_download": "QB2", "to_download_id": "b"},
               "iyuu_b": [{"downloader": "QB2", "torrents": ["c"]}],
               "iyuu_c": [{"downloader": "QB1", "torrents": ["a"]}]}
    assert service.related_nodes(records, {("QB1", "a")}) == {("QB1", "a"), ("QB2", "b"), ("QB2", "c")}


@pytest.mark.parametrize("episode", range(1, 11))
def test_same_hash_transfer_and_iyuu_reverse_relations_plan_deleted_episodes(episode):
    plugin, adapter = Plugin(), Adapter()
    parent_hash = "613355db8fc837a949cd11427616cb444d9d5482"
    seed_hashes = ["f1a8e5409cb6d47be2a70c4034122921876f1d3b",
                   "ab5c6e0e4f80f385f9522c8ee5272e5844b09422",
                   "6e4a3cc82adeb90ee5bfb330797063ba3540fc5b"]
    plugin.data = {
        "QB1-" + parent_hash: {"to_download": "QB2", "to_download_id": parent_hash,
                               "delete_source": True, "transfer_state": "completed"},
        "iyuu_" + parent_hash: [{"downloader": "QB2", "torrents": seed_hashes}],
        **{"iyuu_source_" + seed_hash: parent_hash for seed_hash in seed_hashes},
    }
    files = [f"/downloads/Fool.in.Love.S01E{number:02d}.mkv" for number in range(1, 11)]
    source = files[episode - 1]
    adapter.records = []
    adapter.items.pop(("local", "/downloads/A.mkv"))
    adapter.tasks = {
        ("QB2", torrent_hash): {"downloader": "QB2", "id": torrent_hash, "hash": torrent_hash,
                                "save_path": "/downloads", "files": files,
                                "identity": [torrent_hash, 100, "/downloads"], "state": "uploading"}
        for torrent_hash in [parent_hash, *seed_hashes]
    }
    source_record = {"id": 18007 + episode, "downloader": "QB1", "download_hash": parent_hash,
                     "fullpath": source, "savepath": "/downloads", "state": 1}
    adapter.download_files = lambda **filters: [deepcopy(source_record)]
    snapshot = {"channel": "download", "event": "downloadfile.deleted", "paths": [source],
                "source_hash": parent_hash, "source_downloader": "", "observed_at": 1000,
                "timestamp": "", "source_records": [source_record]}
    expected = {("QB1", parent_hash)} | {("QB2", torrent_hash) for torrent_hash in [parent_hash, *seed_hashes]}
    assert service.related_nodes(plugin.data, {("QB1", parent_hash)}) == expected
    plan = service.build_plan(plugin, snapshot, service.config_for(plugin), adapter)
    assert {tuple(node) for node in plan["related_nodes"]} == expected
    assert {(task["downloader"], task["id"]) for task in plan["tasks"]} == expected - {("QB1", parent_hash)}
    assert all(task["action"] == "remove" and task["remaining"] == 0 for task in plan["tasks"])
    assert plan["download_records"] == [source_record]
    assert not adapter.calls
    runtime = service.DeleteRuntime(plugin)
    job_id = runtime.submit(snapshot, plan=plan)
    job = runtime.jobs()[job_id]
    runtime.execute(job, adapter)
    assert job["state"] == "completed" and not adapter.tasks
    assert job["download_records_done"] == [source_record["id"]]


def test_same_hash_multihop_transfer_component_allows_iyuu_reverse_lookup():
    records = {"QB1-parent": {"to_download": "QB2", "to_download_id": "parent"},
               "QB2-parent": {"to_download": "QB3", "to_download_id": "parent"},
               "iyuu_parent": [{"downloader": "QB3", "torrents": ["seed"]}],
               "iyuu_source_seed": "parent"}
    assert service.related_nodes(records, {("QB1", "parent")}) == {
        ("QB1", "parent"), ("QB2", "parent"), ("QB3", "parent"), ("QB3", "seed")}


@pytest.mark.parametrize("separate_transfer", [False, True])
def test_unconnected_parent_owners_still_reject_iyuu_reverse_lookup(separate_transfer):
    records = {"QB1-parent": {"to_download": "QB2", "to_download_id": "parent"},
               "iyuu_parent": [{"downloader": "QB2", "torrents": ["seed"]}],
               "iyuu_source_seed": "parent"}
    if separate_transfer:
        records["TR-parent"] = {"to_download": "TR2", "to_download_id": "parent"}
    with pytest.raises(DeleteRejected, match="^辅种母种存在多个下载器归属，不能猜测"):
        service.related_nodes(records, {("QB1", "parent"), ("TR", "parent")})


def test_dedup_is_path_scoped_and_instance_isolated():
    first, second = Plugin(), Plugin()
    left, right = service.DeleteRuntime(first), service.DeleteRuntime(second)
    a = left.submit(event())
    assert left.submit(event()) == a
    assert left.submit(event("/emby/B.strm")) != a
    assert right.submit(event()) != a
    assert len(left.jobs()) == 2
    assert len(right.jobs()) == 1


def test_different_season_events_at_same_directory_are_not_deduplicated():
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin)
    base = {
        "event": "deep.delete", "channel": "emby", "server_name": "Emby",
        "item_path": "/emby/Series/Season", "item_name": "Season",
        "media_type": "season",
    }
    season_one = event_snapshot({**base, "season_id": 1})
    season_two = event_snapshot({**base, "season_id": 2})

    first = runtime.submit(season_one)
    second = runtime.submit(season_two)

    assert second != first
    assert runtime.submit(season_one) == first


def test_downloader_no_response_is_not_treated_as_missing_torrent():
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter

    responses = iter([(None, None), ([], None)])
    instance = SimpleNamespace(get_torrents=lambda **_: next(responses))
    plugin = SimpleNamespace(service_info=lambda _: SimpleNamespace(type="qbittorrent", instance=instance))
    adapter = object.__new__(SyncDeleteAdapter)
    adapter.plugin = plugin

    with pytest.raises(DeleteRetryable, match="查询失败"):
        adapter.torrent("QB1", "missing-hash")
    assert adapter.torrent("QB1", "missing-hash") is None


def test_disabled_or_stopped_runtime_cannot_submit_or_continue():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    runtime.stop.set()
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    assert not adapter.calls
    plugin._sync_delete_enabled = False
    assert service.receive_webhook(plugin, SimpleNamespace(event_data={"event": "deep.delete"}))["accepted"] is False


def test_preview_is_readonly_and_can_inspect_existing_media():
    plugin, adapter = Plugin(), Adapter()
    adapter.put("local", "/strm/A.strm")
    before = deepcopy(plugin.data)
    with pytest.raises(DeleteRejected, match="尚未删除"):
        service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    plan = service.build_plan(plugin, event(), service.config_for(plugin), adapter, preview=True)
    assert len(plan["tasks"]) == 2 and not adapter.calls and plugin.data == before


def test_config_change_invalidates_persisted_plan():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    job["plan"] = service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    plugin._sync_delete_source = False
    with pytest.raises(DeleteRejected, match="配置"):
        runtime.execute(job, adapter)
    assert not adapter.calls


def test_lost_persistence_prevents_queue_admission():
    plugin = Plugin()
    plugin.save_data = lambda *_: None
    runtime = service.DeleteRuntime(plugin)
    with pytest.raises(DeleteRejected, match="保存"):
        runtime.submit(event())
    assert runtime.queue.empty()


def test_description_multiline_paths_replace_parent_scope():
    payload = {"event": "deep.delete", "channel": "emby", "item_path": "/emby/Series",
               "json_object": {"Description": "Item Path: /emby/Series/A.strm\n/emby/Series/B.strm\nMount Paths:\n/unsafe"}}
    assert event_snapshot(payload)["paths"] == ["/emby/Series/A.strm", "/emby/Series/B.strm"]


def test_missing_original_download_identity_blocks_automatic_cleanup():
    plugin, adapter = Plugin(), Adapter()
    adapter.records[0]["downloader"] = None
    adapter.download_files = lambda **_: []
    with pytest.raises(DeleteRejected, match="身份"):
        service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    assert not adapter.calls


@pytest.mark.parametrize("missing", ["downloader", "download_hash"])
def test_history_without_original_download_identity_blocks_automatic_cleanup(missing):
    plugin, adapter = Plugin(), Adapter()
    adapter.records[0][missing] = None
    adapter.download_files = lambda **_: []

    with pytest.raises(DeleteRejected, match="身份"):
        service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    assert not adapter.calls


@pytest.mark.parametrize("change", ["record_identity", "new_target_reference"])
def test_emby_retry_revalidates_history_identity_and_new_target_references(change):
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    job["plan"] = service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    if change == "record_identity":
        adapter.records[0]["src"] = "/downloads/replaced.mkv"
    else:
        adapter.records.append({
            **adapter.records[0], "id": 2, "src": "/downloads/new.mkv",
        })

    with pytest.raises(DeleteRejected, match="整理记录"):
        runtime.execute(job, adapter)
    assert not adapter.calls


@pytest.mark.parametrize("when", ["planning", "execution"])
@pytest.mark.parametrize("state", ["downloading", "checking", "missingFiles"])
def test_incomplete_related_download_is_protected_before_mutation(when, state):
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    if when == "execution":
        job["plan"] = service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    adapter.tasks[("QB2", "target")]["state"] = state

    with pytest.raises(DeleteRejected, match="未完成"):
        if when == "planning":
            service.build_plan(plugin, event(), service.config_for(plugin), adapter)
        else:
            runtime.execute(job, adapter)
    assert not adapter.calls


@pytest.mark.parametrize("state", ["downloading", "checking", "missingFiles", "error"])
def test_incomplete_state_overrides_complete_progress_snapshot(state):
    plugin, adapter = Plugin(), Adapter()
    adapter.tasks[("QB2", "target")].update(
        state=state, state_category="completed", complete=True,
        total_bytes=100, downloaded_bytes=100,
    )

    with pytest.raises(DeleteRejected, match="未完成"):
        service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    assert not adapter.calls


def test_emby_retry_recalculates_newly_added_retained_collection_files():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    job["plan"] = service.build_plan(plugin, event(), service.config_for(plugin), adapter)
    adapter.put("local", "/downloads/B.mkv")
    for task in adapter.tasks.values():
        task["files"].append("/downloads/B.mkv")

    runtime.execute(job, adapter)

    assert adapter.items[("local", "/downloads/B.mkv")]
    assert not any(call[0] == "remove" for call in adapter.calls)
    assert all(task["action"] == "pause" and task["status"] == "paused"
               for task in job["plan"]["tasks"])


def test_auto_delete_retired_transfer_is_excluded_from_sync_delete_graph():
    plugin = Plugin()
    plugin.data = {"QB1-source": {
        "to_download": "QB2", "to_download_id": "target",
        "auto_delete_retired": {"job_id": "retired-job", "target_identity": ["QB2", "target"]},
    }}

    records = service.relation_records(plugin)

    assert records == {}
    assert service.related_nodes(records, {("QB1", "source")}) == {("QB1", "source")}


def test_sidecars_shared_by_a_retained_media_version_are_preserved():
    plugin, adapter = Plugin(), Adapter()
    adapter.put("local", "/downloads/A.srt")
    adapter.put("local", "/downloads/A.nfo")
    adapter.put("local", "/downloads/A.1080p.mkv")

    plan = service.build_plan(plugin, event(), service.config_for(plugin), adapter)

    paths = {target["path"] for target in plan["source_files"]}
    assert "/downloads/A.srt" not in paths
    assert "/downloads/A.nfo" not in paths


def test_completed_relations_retire_but_partial_pack_relations_remain():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    runtime.execute(job, adapter)
    assert "QB1-source" not in plugin.data and "iyuu_source" not in plugin.data
    plugin, adapter = Plugin(), Adapter()
    adapter.put("local", "/downloads/B.mkv")
    for task in adapter.tasks.values():
        task["files"].append("/downloads/B.mkv")
    runtime, job = queued(plugin)
    runtime.execute(job, adapter)
    assert plugin.get_data("QB1-source") and plugin.get_data("iyuu_source")


def test_finished_file_reappearing_blocks_old_retry():
    plugin, adapter = Plugin(), Adapter()
    runtime, job = queued(plugin)
    original = adapter.delete_record
    adapter.delete_record = lambda *_: (_ for _ in ()).throw(DeleteRejected("记录更新失败"))
    with pytest.raises(DeleteRejected):
        runtime.execute(job, adapter)
    adapter.put("local", "/downloads/A.mkv")
    adapter.delete_record = original
    with pytest.raises(DeleteRejected, match="新文件"):
        runtime.execute(job, adapter)
    assert adapter.records


def test_shutdown_and_reinitialize_preserve_pending_without_replay():
    plugin = Plugin()
    service.start_runtime(plugin)
    first = plugin._sync_delete_runtime
    service.stop_runtime(plugin)
    assert first.stop.is_set() and not first.thread.is_alive()
    plugin.data[JOBS_KEY] = {"old": {"id": "old", "state": "running", "updated_at": 1}}
    plugin._sync_delete_enabled = False
    service.start_runtime(plugin)
    second = plugin._sync_delete_runtime
    assert second is not first and second.thread is None
    assert second.jobs()["old"]["state"] == "failed"
    service.stop_runtime(plugin)


def test_api_preview_and_retry_require_admin_and_reject_unknown_job():
    from app.plugins.downloadmanagerlocal.controller import sync_delete as controller
    from fastapi import HTTPException
    plugin = Plugin()
    with pytest.raises(HTTPException) as denied:
        controller.preview(plugin, controller.PreviewRequest(path="/emby/A.strm"), SimpleNamespace(super_user=False))
    assert denied.value.status_code == 403
    plugin._sync_delete_runtime = service.DeleteRuntime(plugin)
    response = controller.retry(plugin, controller.RetryRequest(job_id="unknown"), SimpleNamespace(super_user=True))
    assert response.success is False and plugin._sync_delete_runtime.queue.empty()


@pytest.mark.parametrize("kind", ["qbittorrent", "transmission"])
def test_adapter_deletes_task_without_data_and_verifies_removal(kind):
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter
    calls = []
    source = {"hash": "abc", "name": "A", "added_on": 100, "save_path": "/downloads", "state": "stoppedUP"}
    if kind == "transmission":
        source = SimpleNamespace(hash_string="abc", name="A", added_date=100, download_dir="/downloads", status="stopped")
    tasks = [source]
    def delete(**kwargs):
        calls.append(kwargs)
        tasks.clear()
        return True
    instance = SimpleNamespace(get_torrents=lambda **_: (list(tasks), False),
                               get_files=lambda _: [{"name": "A.mkv"}], delete_torrents=delete)
    plugin = SimpleNamespace(service_info=lambda _: SimpleNamespace(type=kind, instance=instance))
    adapter = object.__new__(SyncDeleteAdapter)
    adapter.plugin = plugin
    task = adapter.torrent("DL", "abc")
    adapter.remove(task)
    assert calls == [{"ids": ["abc"], "delete_file": False}]


def test_cloud_listing_failure_is_not_absence_and_foreign_child_is_rejected():
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter
    adapter = object.__new__(SyncDeleteAdapter)
    parent = {"storage": "115网盘Plus", "path": "/media", "type": "dir", "fileid": "1"}
    adapter.chain = SimpleNamespace(list_files=lambda *a, **k: None)
    with pytest.raises(DeleteRejected, match="查询失败"):
        adapter.children(parent)
    adapter.chain.list_files = lambda *a, **k: [{"storage": "115网盘Plus", "path": "/outside/A.mkv", "name": "A.mkv", "type": "file"}]
    with pytest.raises(DeleteRejected, match="越界"):
        adapter.children(parent)


def test_relation_snapshot_does_not_store_unrelated_iyuu_caches():
    plugin = Plugin()
    plugin.data["iyuu_success_caches"] = ["secret-looking-unrelated-value"]
    snapshot = service.relation_records(plugin)
    assert "iyuu_success_caches" not in snapshot


def test_fastapi_registers_sync_routes_and_validates_retry_body():
    from app import schemas
    from app.plugins.downloadmanagerlocal.controller.sync_delete import routes
    from app.sdk.security import verify_token
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    plugin = Plugin()
    plugin._sync_delete_runtime = service.DeleteRuntime(plugin)
    app = FastAPI()
    for route in routes(plugin):
        app.add_api_route(route["path"], route["endpoint"], methods=route["methods"], response_model=route["response_model"])
    app.dependency_overrides[verify_token] = lambda: schemas.TokenPayload(super_user=False)
    with TestClient(app) as client:
        assert client.post('/sync_delete/retry', json={'job_id': 'missing'}).status_code == 403
        app.dependency_overrides[verify_token] = lambda: schemas.TokenPayload(super_user=True)
        assert client.post('/sync_delete/retry', json={'job_id': 'missing', 'files': ['/unsafe']}).status_code == 422
        assert client.post('/sync_delete/retry', json={'job_id': 'missing'}).json()['success'] is False
        result = client.get('/sync_delete/history').json()
        assert result['total'] == 0 and result['worker_running'] is False


def test_series_scope_requires_matching_media_identity():
    plugin, adapter = Plugin(), Adapter()
    adapter.records[0].update(dest='/media/Series/A.mkv', media_source='themoviedb', media_id='1')
    adapter.put('115网盘Plus', '/media/Series/A.mkv')
    snapshot = event_snapshot({'event': 'deep.delete', 'channel': 'emby', 'server_name': 'Emby',
                               'item_path': '/emby/Series', 'media_type': 'Series',
                               'media_source': 'themoviedb', 'media_id': '2'})
    with pytest.raises(DeleteRejected, match='没有整理记录'):
        service.build_plan(plugin, snapshot, service.config_for(plugin), adapter)


def test_multiple_cloud_versions_are_not_guessed():
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter
    adapter = object.__new__(SyncDeleteAdapter)
    adapter.lookup = lambda *a: {'storage': '115网盘Plus', 'path': '/media', 'type': 'dir'}
    adapter.children = lambda *_: [
        {'storage': '115网盘Plus', 'path': '/media/A.mkv', 'name': 'A.mkv', 'type': 'file'},
        {'storage': '115网盘Plus', 'path': '/media/A.mp4', 'name': 'A.mp4', 'type': 'file'},
    ]
    with pytest.raises(DeleteRejected, match='多个网盘版本'):
        adapter.media_targets('115网盘Plus', '/media/A.strm', '/media', strm=True)


def test_cloud_absence_requires_mapping_root_and_uses_uncached_root_walk():
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter
    adapter = object.__new__(SyncDeleteAdapter)
    adapter.config = deepcopy(DEFAULTS)
    calls = []
    def children(parent):
        calls.append(parent['path'])
        if parent['path'] == '/':
            return [{'storage': '115网盘Plus', 'path': '/media', 'type': 'dir', 'name': 'media', 'fileid': '123'}]
        return []
    adapter.children = children
    assert adapter.lookup('115网盘Plus', '/media/missing.mkv', '/media') is None
    assert calls == ['/', '/media']
    adapter.children = lambda *_: []
    with pytest.raises(DeleteRejected, match='根目录'):
        adapter.lookup('115网盘Plus', '/media/missing.mkv', '/media')


def test_stop_during_file_lookup_prevents_following_delete():
    from app.plugins.downloadmanagerlocal.adapter.sync_delete import SyncDeleteAdapter
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin)
    plugin._sync_delete_runtime = runtime
    adapter = object.__new__(SyncDeleteAdapter)
    adapter.plugin, adapter.config = plugin, service.config_for(plugin)
    target = {'storage': '115网盘Plus', 'path': '/media/A.mkv', 'root': '/media', 'type': 'file', 'identity': ['a', 1]}
    def lookup(*_):
        runtime.stop.set()
        return dict(target)
    adapter.lookup = lookup
    calls = []
    adapter.chain = SimpleNamespace(delete_file=lambda *_: calls.append('delete'))
    with pytest.raises(DeleteRejected, match='停止'):
        adapter.delete_file(target)
    assert calls == []
