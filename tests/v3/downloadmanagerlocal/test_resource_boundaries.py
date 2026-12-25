"""大扫描不占写入锁，采样保留完成回执，旧文件关系不反复扫描。"""

import json
import threading
from pathlib import Path
from types import SimpleNamespace

from app.plugins.downloadmanagerlocal.adapter.speed_poll import poll_speed_tasks
from app.plugins.downloadmanagerlocal.service import transfer
from app.plugins.downloadmanagerlocal.service.coordination import operation_lock
from app.plugins.downloadmanagerlocal.storage.iyuu_legacy_relations import (
    legacy_scope,
    legacy_source_hash,
)


def test_bulk_source_read_does_not_hold_operation_lock(monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def read():
        entered.set()
        assert release.wait(2)
        return []

    source = SimpleNamespace(name="source", instance=SimpleNamespace(get_completed_torrents=read))
    target = SimpleNamespace(name="target", instance=SimpleNamespace())
    plugin = SimpleNamespace(_fromdownloader="source", _todownloader="target", _transfer_stop_generation=0,
                             _event=threading.Event(), service_info=lambda name: source if name == "source" else target)
    monkeypatch.setattr(transfer, "validate_config", lambda _: True)
    thread = threading.Thread(target=transfer.transfer, args=(plugin,))
    thread.start()
    try:
        assert entered.wait(2)
        lock = operation_lock(plugin)
        assert lock.acquire(blocking=False)
        lock.release()
    finally:
        release.set()
        thread.join(2)
    assert not thread.is_alive()


def test_fallback_poll_does_not_normalize_untracked_completed_tasks():
    rows = [{"hash": str(i), "progress": 1, "state": "uploading"} for i in range(10000)]
    rows += [{"hash": "active", "progress": 0.5, "state": "downloading"}]
    result = poll_speed_tasks(SimpleNamespace(get_torrents=lambda: (rows, None)), "QB", "qbittorrent", {"0"})
    assert result.success
    assert {row.torrent_hash for row in result.items} == {"0", "active"}


def test_native_poll_reads_completed_tracked_task_without_full_query():
    calls = []
    client = SimpleNamespace(torrents_info=lambda **options: calls.append(options) or [
        {"hash": "new", "progress": 0.5, "state": "downloading"}])

    def known(ids=None):
        assert ids == ["old"]
        return [{"hash": "old", "progress": 1, "state": "uploading"}], None

    result = poll_speed_tasks(SimpleNamespace(qbc=client, get_torrents=known), "QB", "qbittorrent", {"old"})
    assert result.success and calls == [{"status_filter": "incomplete"}]
    assert {row.torrent_hash for row in result.items} == {"new", "old"}


def test_legacy_files_are_read_once_per_batch_and_reloaded_next_batch(tmp_path, monkeypatch):
    (tmp_path / "iyuu_source.json").write_text(json.dumps([{"torrents": ["one", "two"]}]), encoding="utf-8")
    plugin = SimpleNamespace(get_data_path=lambda: tmp_path)
    reads = []
    read_text = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda path, **kwargs: reads.append(path.name) or read_text(path, **kwargs))

    @legacy_scope
    def run(owner):
        return [legacy_source_hash(owner, "one"), legacy_source_hash(owner, "two")]

    assert run(plugin) == ["source", "source"]
    assert reads == ["iyuu_source.json"]
    run(plugin)
    assert len(reads) == 2


def test_legacy_relation_with_malformed_torrents_does_not_hide_valid_rows(tmp_path):
    (tmp_path / "iyuu_source.json").write_text(json.dumps([
        {"torrents": 42},
        {"torrents": ["valid-one", 99, "valid-two"]},
        {"torrents": "valid-three"},
    ]), encoding="utf-8")
    plugin = SimpleNamespace(get_data_path=lambda: tmp_path)

    @legacy_scope
    def run(owner):
        return [legacy_source_hash(owner, identity) for identity in (
            "valid-one", "valid-two", "valid-three", "broken",
        )]

    assert run(plugin) == ["source", "source", "source", ""]


def test_speed_session_model_keeps_legacy_import_identity_and_json_roundtrip():
    from app.plugins.downloadmanagerlocal.model import speed_monitor as model
    from app.plugins.downloadmanagerlocal.service import speed_monitor as service

    assert service.SpeedMonitorSession is model.SpeedMonitorSession
    session = model.SpeedMonitorSession.from_dict({
        "downloader_id": "QB", "downloader_type": "qbittorrent", "torrent_hash": "hash",
        "status": "active", "total_bytes": 100, "last_downloaded_bytes": 50,
    })
    assert model.SpeedMonitorSession.from_dict(session.to_dict()).to_dict() == session.to_dict()
