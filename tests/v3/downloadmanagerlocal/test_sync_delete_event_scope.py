"""其它服务管理的未配置媒体范围不创建下载中心删除任务。"""

import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.service import sync_delete as service

_fixtures = runpy.run_path(str(Path(__file__).with_name("test_sync_delete.py")))
Plugin = _fixtures["Plugin"]
Adapter = _fixtures["Adapter"]


def webhook(path, **extra):
    """构造规范化的神医通知，不连接真实媒体服务。"""
    return SimpleNamespace(event_data={"event": "deep.delete", "channel": "emby",
                                      "server_name": "Emby", "item_path": path, **extra})


@pytest.mark.parametrize("path", ["/media115/strm-9kg/A.strm", "/media115/strm/01.med-other/A.strm", "/elsewhere/A.mkv"])
def test_unmapped_paths_do_not_create_jobs_or_failure_logs(path, monkeypatch):
    """目录边界不同即跳过；无需启动执行器，也不写失败历史或警告。"""
    plugin = Plugin()
    plugin._sync_delete_cloud_paths = "/media115/strm/01.med#/strm#/media#/library"
    before = plugin.get_data()
    warnings = []
    monkeypatch.setattr(service.logger, "warning", warnings.append)
    result = service.receive_webhook(plugin, webhook(path))
    assert result == {"accepted": False, "reason": "path_not_mapped"}
    assert plugin.get_data() == before and not warnings


@pytest.mark.parametrize("kind", ["local", "cloud", "root", "mixed"])
def test_selected_mapping_keeps_original_event_for_normal_safety_checks(kind):
    """已配置路径照常受理；映射根和混合版本仍由完整规划拒绝不安全目标。"""
    plugin = Plugin()
    plugin._sync_delete_local_paths = "/local-emby#/library"
    plugin._sync_delete_cloud_paths = "/media115/strm/01.med#/strm#/media#/library-cloud"
    events = []

    def submit(event):
        events.append(event)
        return "accepted-job"

    plugin._sync_delete_runtime = SimpleNamespace(stop=SimpleNamespace(is_set=lambda: False), submit=submit)
    path = "/local-emby/A.mkv" if kind == "local" else "/media115/strm/01.med/A.strm"
    if kind == "root":
        path = "/media115/strm/01.med"
    extra = {}
    if kind == "mixed":
        extra["json_object"] = {"Description": "Item Path:\n" + path + "\n/media115/strm-9kg/A.strm"}
    result = service.receive_webhook(plugin, webhook(path, **extra))
    assert result == {"accepted": True, "job_id": "accepted-job"}
    assert len(events) == 1
    expected = sorted([path, "/media115/strm-9kg/A.strm"]) if kind == "mixed" else [path]
    assert events[0]["paths"] == expected


def test_removing_a_mapping_stops_future_job_admission():
    """清除纯网盘映射后同一路径不再进入本插件队列。"""
    plugin = Plugin()
    runtime = service.DeleteRuntime(plugin)
    plugin._sync_delete_runtime = runtime
    plugin._sync_delete_cloud_paths = "/media115/strm-9kg#/strm-9kg#/media-9kg/已整理"
    first = service.receive_webhook(plugin, webhook("/media115/strm-9kg/A.strm"))
    assert first["accepted"] is True
    before, pending = runtime.jobs(), runtime.queue.qsize()
    plugin._sync_delete_cloud_paths = ""
    second = service.receive_webhook(plugin, webhook("/media115/strm-9kg/B.strm"))
    assert second == {"accepted": False, "reason": "path_not_mapped"}
    assert runtime.jobs() == before and runtime.queue.qsize() == pending


@pytest.fixture
def local():
    """同一实例同时管理本地硬链接库、嵌套网盘库与独立 STRM 库。"""
    plugin = Plugin()
    plugin._sync_delete_notify = False
    plugin._sync_delete_local_paths = "/films#/library"
    plugin._sync_delete_cloud_paths += "\n/films/cloud#/strm#/media#/bridge"
    plugin._sync_delete_runtime = service.DeleteRuntime(plugin)
    return plugin


def send(plugin, source="library.deleted", path="/films/A.mkv", date="first", **fields):
    data = {"event": source, "media_type": "Movie", "media_source": "themoviedb", "media_id": "7",
            "json_object": {"Date": date}, **fields}
    return service.receive_webhook(plugin, webhook(path, **data))


@pytest.mark.parametrize("path", ["/emby/A.strm", "/films/cloud/A.mkv", "/films/A.STRM", "/films",
                                  "/films-other/A.mkv", "/films/A.nfo"])
@pytest.mark.parametrize("legacy", [False, True])
def test_native_delete_never_admits_strm_cloud_root_or_unmapped_paths(local, path, legacy):
    local._sync_delete_library_deleted = legacy
    assert not send(local, path=path)["accepted"]
    assert not local._sync_delete_runtime.jobs()


def test_native_cannot_expand_to_a_different_path_in_description(local):
    result = send(local, path="/emby/A.strm", json_object={"Description": "Item Path: /films/A.mkv"})
    assert not result["accepted"]
    assert not local._sync_delete_runtime.jobs()


@pytest.mark.parametrize("first,second", [("deep.delete", "library.deleted"), ("library.deleted", "deep.delete")])
@pytest.mark.parametrize("date", ["first", "different"])
def test_deep_wins_in_either_order_in_one_queue_slot(local, first, second, date):
    runtime = local._sync_delete_runtime
    one = send(local, first, item_name=first)
    two = send(local, second, date=date, item_name=second)
    assert one["accepted"] and one == two
    assert runtime.queue.qsize() == 1
    job = runtime.jobs()[one["job_id"]]
    assert job["event"]["event"] == job["event"]["name"] == "deep.delete"
    assert job["event_key"] == service.event_key(job["event"])


def test_deep_versions_replace_parent_without_promoting_unrelated_files(local):
    runtime = local._sync_delete_runtime
    first = send(local, path="/films/A")
    other = send(local, path="/films/A2.mkv")
    deep = send(local, "deep.delete", path="/films/A", json_object={
        "Description": "Item Path: /films/A/HD.mkv\n/films/A/UHD.mkv", "Date": "later"})
    assert first == deep and deep != other and runtime.queue.qsize() == 2
    assert runtime.jobs()[deep["job_id"]]["event"]["paths"] == ["/films/A/HD.mkv", "/films/A/UHD.mkv"]
    assert send(local, path="/films/A/HD.mkv", date="last") == deep


@pytest.mark.parametrize("change", [{"server_name": "Other"}, {"media_id": "8"}, {"season_id": "2"},
                                     {"episode_id": "3"}, {"path": "/films/B.mkv"}, {"item_id": "73"}])
def test_distinct_deletions_are_not_merged_even_with_equal_timestamps(local, change):
    fields = {"media_type": "Episode", "season_id": "1", "episode_id": "2", "item_id": "72"}
    one = send(local, **fields)
    two = send(local, "deep.delete", **{**fields, **change})
    assert one["accepted"] and two["accepted"] and one != two


def test_season_and_episode_at_same_directory_remain_distinct(local):
    path = "/films/Series/Season 01"
    season = send(local, path=path, media_type="Season", season_id="1")
    episode = send(local, "deep.delete", path=path, media_type="Episode", season_id=1, episode_id=2)
    assert season["accepted"] and episode["accepted"] and season != episode
    assert send(local, path=path, media_type="Episode", season_id="01", episode_id="02") == episode
    assert local._sync_delete_runtime.queue.qsize() == 2


@pytest.mark.parametrize("state", ["failed", "retry_wait", "running", "completed", "skipped"])
def test_late_native_does_not_repeat_or_bypass_deep_delete(local, state):
    runtime = local._sync_delete_runtime
    first = send(local, "deep.delete")
    job = runtime.jobs()[first["job_id"]]
    job.update(state=state, error="retain", auto_retry_count=1)
    runtime.save(job)
    assert send(local, date="later") == first
    assert job["event"]["event"] == "deep.delete"
    assert runtime.jobs() == {job["id"]: job}


@pytest.mark.parametrize("deep_at", ["absent", "settling", "executing"])
def test_worker_fallback_and_atomic_handoff(local, monkeypatch, deep_at):
    runtime = local._sync_delete_runtime
    adapter = Adapter()
    adapter.records[0].update(dest_storage="local", dest="/library/A.mkv", mode="link",
                              media_source="themoviedb", media_id="7")
    first = send(local)
    assert first["accepted"] and not adapter.calls
    waits, received, executed = [], [], []
    execute = runtime.execute

    def wait(delay):
        waits.append(delay)
        if deep_at == "settling":
            received.append(send(local, "deep.delete", date="later"))
        return False

    def run_once(job):
        executed.append(job["event"]["event"])
        if deep_at == "executing":
            received.append(send(local, "deep.delete", date="later"))
        try:
            execute(job, adapter)
        finally:
            runtime.stop.set()

    monkeypatch.setattr(runtime.stop, "wait", wait)
    monkeypatch.setattr(runtime, "execute", run_once)
    runtime.run()
    assert waits == [2] and runtime.queue.empty()
    assert received == ([] if deep_at == "absent" else [first])
    assert executed == ["deep.delete" if deep_at == "settling" else "library.deleted"]
    job = runtime.jobs()[first["job_id"]]
    assert job["state"] == "completed" and job["event"]["event"] == executed[0]
    assert adapter.calls.count(("file", "local", "/downloads/A.mkv")) == 1
    assert not adapter.tasks and not adapter.records
    assert ("115网盘Plus", "/media/A.mkv") in adapter.items


def test_one_deep_list_consumes_both_native_queue_slots_once(local, monkeypatch):
    from queue import Empty

    runtime = local._sync_delete_runtime
    first = send(local, path="/films/A/HD.mkv")
    second = send(local, path="/films/A/UHD.mkv")
    deep = send(local, "deep.delete", path="/films/A", json_object={
        "Description": "Item Path: /films/A/HD.mkv\n/films/A/UHD.mkv", "Date": "later"})
    assert deep == first and second != first
    calls, waits = [], []
    take = runtime.queue.get

    def take_next(timeout):
        try:
            return take(block=False)
        except Empty:
            runtime.stop.set()
            raise

    def execute(job):
        calls.append(job["event"]["paths"])
        job.update(state="completed")
        runtime.save(job)

    monkeypatch.setattr(runtime.queue, "get", take_next)
    monkeypatch.setattr(runtime.stop, "wait", lambda delay: waits.append(delay))
    monkeypatch.setattr(runtime, "execute", execute)
    runtime.run()
    assert calls == [["/films/A/HD.mkv", "/films/A/UHD.mkv"]]
    assert waits == [2]
    assert runtime.jobs()[second["job_id"]]["state"] == "skipped"
    assert runtime.queue.unfinished_tasks == 0


def test_restart_retains_recent_deep_and_never_replays_pending_native(local):
    deep = send(local, "deep.delete")
    native = send(local, path="/films/B.mkv")
    runtime = local._sync_delete_runtime
    job = runtime.jobs()[deep["job_id"]]
    job.update(state="completed")
    runtime.save(job)
    service.stop_runtime(local)
    service.start_runtime(local)
    try:
        recovered = local._sync_delete_runtime
        assert send(local, date="later") == deep
        assert send(local, "deep.delete", path="/films/B.mkv", date="late") == native
        assert recovered.jobs()[native["job_id"]]["state"] == "failed"
        assert not recovered.waiting_native and recovered.queue.empty()
    finally:
        service.stop_runtime(local)


def test_completed_deletion_does_not_swallow_a_later_real_delete(local, monkeypatch):
    runtime = local._sync_delete_runtime
    first = send(local, "deep.delete")
    job = runtime.jobs()[first["job_id"]]
    job.update(state="completed")
    runtime.save(job)
    monkeypatch.setattr(service, "time", lambda: job["updated_at"] + 121)
    assert send(local, date="new")["job_id"] != first["job_id"]


def test_manual_retry_keeps_original_scope_and_reappearing_file_is_protected(local):
    runtime = local._sync_delete_runtime
    adapter = Adapter()
    first = send(local)
    job = runtime.jobs()[first["job_id"]]
    assert runtime.queue.get_nowait() == job["id"]
    runtime.queue.task_done()
    adapter.put("local", "/library/A.mkv")
    with pytest.raises(service.DeleteSkipped, match="媒体库文件尚未删除"):
        runtime.execute(job, adapter)
    assert not adapter.calls
    job.update(state="failed")
    runtime.save(job)
    runtime.submit(None, job_id=job["id"])
    assert send(local, "deep.delete", date="later") == first
    assert runtime.jobs()[job["id"]]["event"]["event"] == "library.deleted"


def test_native_cannot_clear_a_directory_of_local_strm_records(local):
    runtime = local._sync_delete_runtime
    adapter = Adapter()
    adapter.records[0].update(dest_storage="local", dest="/library/A/A.strm",
                              media_source="themoviedb", media_id="7")
    first = send(local, path="/films/A")
    job = runtime.jobs()[first["job_id"]]
    with pytest.raises(service.DeleteRejected, match="STRM"):
        runtime.execute(job, adapter)
    assert not adapter.calls


def test_native_only_rejected_when_directory_contains_a_nested_cloud_mapping(local):
    local._sync_delete_cloud_paths = "/films/A/strm#/strm#/media"
    assert not send(local, path="/films/A")["accepted"]
    assert send(local, "deep.delete", path="/films/A/strm/film.strm")["accepted"]


def test_old_native_cloud_task_cannot_bypass_scope_at_execution(local):
    runtime = local._sync_delete_runtime
    adapter = Adapter()
    legacy = service.event_snapshot(webhook("/emby/A.strm", event="library.deleted").event_data)
    job_id = runtime.submit(legacy)
    with pytest.raises(service.DeleteRejected, match="仅适用于本地媒体库"):
        runtime.execute(runtime.jobs()[job_id], adapter)
    assert not adapter.calls


def test_native_without_transfer_history_cannot_delete_downloads(local):
    runtime = local._sync_delete_runtime
    adapter = Adapter()
    adapter.records.clear()
    job_id = send(local)["job_id"]
    with pytest.raises(service.DeleteSkipped, match="没有对应的整理记录"):
        runtime.execute(runtime.jobs()[job_id], adapter)
    assert not adapter.calls and adapter.tasks
