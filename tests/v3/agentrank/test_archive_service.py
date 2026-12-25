"""AgentRank archive feedback, restore, and atomic cleanup tests."""

import importlib
import queue
import sys
import threading
from pathlib import Path
from types import ModuleType

import pytest


PLUGIN_DIR = Path(__file__).resolve().parents[3] / "plugins.v3" / "agentrank"
PACKAGE_NAME = "agentrank_archive_test"

package = sys.modules.setdefault(PACKAGE_NAME, ModuleType(PACKAGE_NAME))
package.__path__ = [str(PLUGIN_DIR)]

board_module = importlib.import_module(f"{PACKAGE_NAME}.model.board")
profile_module = importlib.import_module(f"{PACKAGE_NAME}.model.profile")
run_module = importlib.import_module(f"{PACKAGE_NAME}.model.run")
repository_module = importlib.import_module(f"{PACKAGE_NAME}.storage.repository")
service_module = importlib.import_module(f"{PACKAGE_NAME}.service.archive")

RecommendationBoard = board_module.RecommendationBoard
RecommendationItem = board_module.RecommendationItem
UserProfile = profile_module.UserProfile
RecommendationRun = run_module.RecommendationRun
AgentRankRepository = repository_module.AgentRankRepository
ArchiveService = service_module.ArchiveService


class FakePlugin:
    """In-memory plugindata store with one-shot deletion failure injection."""

    def __init__(self):
        self.data = {}
        self.fail_delete_key = None

    def get_data(self, key=None):
        return self.data.get(key)

    def save_data(self, key=None, value=None):
        self.data[key] = value

    def del_data(self, key=None):
        if self.fail_delete_key == key:
            self.fail_delete_key = None
            raise RuntimeError("injected delete failure")
        self.data.pop(key, None)


def _track_lock_attempt(monkeypatch, repository, thread_name, lock_kind, outcomes):
    """Record whether one worker acquires or blocks on a shared repository lock."""
    locks = repository._locks
    original_lock = locks.lock
    reported = False

    def tracked_lock(kind, profile_scope=""):
        lock = original_lock(kind, profile_scope)
        if threading.current_thread().name != thread_name or kind != lock_kind:
            return lock

        class LockProbe:
            def __enter__(self):
                nonlocal reported
                acquired = lock.acquire(blocking=False)
                if not reported:
                    outcomes.put(("lock", acquired))
                    reported = True
                if not acquired:
                    lock.acquire()
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                lock.release()
                return False

        return LockProbe()

    monkeypatch.setattr(locks, "lock", tracked_lock)


def _board(profile_id="alice", username="alice"):
    return RecommendationBoard(
        profile_id=profile_id,
        username=username,
        run_id="run-1",
        status="success",
        recommendations=[
            RecommendationItem(candidate_id="c1", rank=1, title="One"),
            RecommendationItem(candidate_id="c2", rank=2, title="Two"),
            RecommendationItem(candidate_id="c3", rank=3, title="Three"),
        ],
    )


def test_ignore_removes_board_item_and_archives_original_rank():
    """Ignoring a recommendation preserves its original rank and payload."""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)

    result = service.ignore("alice", "c2")

    assert result.changed is True
    assert [item.candidate_id for item in repository.load_board("alice").recommendations] == [
        "c1",
        "c3",
    ]
    entry = repository.load_archive("alice").entries[0]
    assert entry.candidate_id == "c2"
    assert entry.original_rank == 2
    assert entry.recommendation["title"] == "Two"


def test_restore_uses_open_original_rank_and_removes_negative_feedback():
    """An unoccupied original rank is restored exactly and archive feedback is removed."""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)
    service.ignore("alice", "c2")

    result = service.restore("alice", "c2")

    assert result.changed is True
    board = repository.load_board("alice")
    assert [(item.candidate_id, item.rank) for item in board.recommendations] == [
        ("c1", 1),
        ("c2", 2),
        ("c3", 3),
    ]
    assert repository.load_archive("alice").entries == []


def test_restore_reclaims_original_rank_and_shifts_newer_items():
    """恢复项回到原排名，已占位条目顺延且榜单不超过五条。"""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)
    service.ignore("alice", "c2")
    board = repository.load_board("alice")
    board.recommendations.append(RecommendationItem(candidate_id="c4", rank=2, title="Four"))
    repository.save_board(board)

    service.restore("alice", "c2")

    restored = next(
        item for item in repository.load_board("alice").recommendations if item.candidate_id == "c2"
    )
    current = repository.load_board("alice").recommendations
    assert restored.rank == 2
    assert [item.candidate_id for item in current] == ["c1", "c2", "c4", "c3"]
    assert [item.rank for item in current] == [1, 2, 3, 4]


def test_ignore_and_restore_are_idempotent():
    """Repeated archive actions return unchanged without duplicating records."""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)

    assert service.ignore("alice", "c2").changed is True
    assert service.ignore("alice", "c2").changed is False
    assert len(repository.load_archive("alice").entries) == 1
    assert service.restore("alice", "c2").changed is True
    assert service.restore("alice", "c2").changed is False


def test_ignore_repairs_board_when_archived_item_reappears():
    """归档项因旧任务回写榜单后，再次忽略会移除残留且不重复归档。"""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)
    assert service.ignore("alice", "c2").changed is True

    board = repository.load_board("alice")
    board.recommendations.append(
        RecommendationItem(candidate_id="c2", rank=2, title="Two")
    )
    repository.save_board(board)

    result = service.ignore("alice", "c2")

    assert result.changed is True
    board_ids = [
        item.candidate_id
        for item in repository.load_board("alice").recommendations
    ]
    assert board_ids == [
        "c1",
        "c3",
    ]
    assert [entry.candidate_id for entry in repository.load_archive("alice").entries] == [
        "c2"
    ]


def test_cross_profile_board_payload_is_rejected():
    """A mismatched stored owner cannot be mutated through another profile key."""
    plugin = FakePlugin()
    key = "recommendation_board:profile:alice"
    plugin.data[key] = _board(profile_id="bob", username="Alice").to_dict()
    repository = AgentRankRepository(plugin)
    service = ArchiveService(repository)

    result = service.ignore("alice", "c1")

    assert result.changed is False
    assert plugin.data[key]["profile_id"] == "bob"
    assert plugin.data["agentrank_recovery_log"][-1][
        "action"
    ] == "ignored_cross_profile_data"


def test_profile_cleanup_rolls_back_both_objects_when_second_delete_fails():
    """A partial deletion restores both profile and board exactly."""
    plugin = FakePlugin()
    repository = AgentRankRepository(plugin)
    repository.save_profile(
        UserProfile(profile_id="alice", username="alice", summary="keep")
    )
    repository.save_board(_board())
    plugin.fail_delete_key = "recommendation_board:profile:alice"
    service = ArchiveService(repository)

    with pytest.raises(RuntimeError, match="injected delete failure"):
        service.clear_profile("alice")

    assert repository.load_profile("alice").summary == "keep"
    assert repository.load_board("alice").run_id == "run-1"


def test_profile_cleanup_leaves_archive_history_and_global_config_untouched():
    """Successful cleanup deletes only the current profile and board keys."""
    plugin = FakePlugin()
    repository = AgentRankRepository(plugin)
    repository.save_profile(
        UserProfile(profile_id="alice", username="alice", summary="remove")
    )
    repository.save_board(_board())
    repository.append_run(
        RecommendationRun(profile_id="alice", username="alice", run_id="run-1")
    )
    archive = repository.load_archive("alice")
    repository.save_archive(archive)
    plugin.data["plugin_global_config"] = {"enabled": True}
    service = ArchiveService(repository)

    result = service.clear_profile("alice")

    assert result.changed is True
    assert repository.load_profile("alice") is None
    assert repository.load_board("alice") is None
    assert "archive:profile:alice" in plugin.data
    assert "run_history:profile:alice" in plugin.data
    assert plugin.data["plugin_global_config"] == {"enabled": True}


def test_restore_and_concurrent_ignore_are_serialized(monkeypatch):
    """恢复期间并发忽略必须在最新榜单上执行并保留两边的结果。"""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)
    assert service.ignore("alice", "c2").changed is True
    board_loaded = threading.Event()
    release_restore = threading.Event()
    outcomes = queue.Queue()
    _track_lock_attempt(
        monkeypatch, repository, "ignorer", "board_archive", outcomes
    )
    original_load = repository.load_board

    def pause_restore_read(profile_id):
        board = original_load(profile_id)
        if threading.current_thread().name == "restorer":
            board_loaded.set()
            if not release_restore.wait(timeout=5):
                raise TimeoutError("restore read was not released")
        return board

    monkeypatch.setattr(repository, "load_board", pause_restore_read)
    results = {}
    errors = []

    def restore():
        try:
            results["restore"] = service.restore("alice", "c2")
        except BaseException as error:
            errors.append(error)

    def ignore():
        try:
            results["ignore"] = service.ignore("alice", "c1")
        except BaseException as error:
            errors.append(error)

    restorer = threading.Thread(target=restore, name="restorer")
    ignorer = threading.Thread(target=ignore, name="ignorer")
    restorer.start()
    assert board_loaded.wait(timeout=5)
    ignorer.start()
    lock_outcome = outcomes.get(timeout=5)
    release_restore.set()
    restorer.join(timeout=5)
    ignorer.join(timeout=5)

    assert not restorer.is_alive()
    assert not ignorer.is_alive()
    assert errors == []
    assert lock_outcome == ("lock", False)
    assert results["restore"].changed is True
    assert results["ignore"].changed is True
    assert [item.candidate_id for item in repository.load_board("alice").recommendations] == [
        "c2",
        "c3",
    ]
    assert [entry.candidate_id for entry in repository.load_archive("alice").entries] == [
        "c1"
    ]


def test_delete_archive_and_restore_are_serialized(monkeypatch):
    """归档删除与恢复重叠时只允许先获得锁的一项成功。"""
    repository = AgentRankRepository(FakePlugin())
    repository.save_board(_board())
    service = ArchiveService(repository)
    assert service.ignore("alice", "c2").changed is True
    archive_loaded = threading.Event()
    release_delete = threading.Event()
    outcomes = queue.Queue()
    _track_lock_attempt(
        monkeypatch, repository, "restorer", "board_archive", outcomes
    )
    original_load = repository.load_archive

    def pause_delete_read(profile_id):
        archive = original_load(profile_id)
        thread_name = threading.current_thread().name
        if thread_name == "deleter":
            archive_loaded.set()
            if not release_delete.wait(timeout=5):
                raise TimeoutError("archive delete read was not released")
        elif thread_name == "restorer":
            outcomes.put(("load", None))
        return archive

    monkeypatch.setattr(repository, "load_archive", pause_delete_read)
    results = {}
    errors = []

    def delete():
        try:
            results["delete"] = service.delete_archive("alice", "c2")
        except BaseException as error:
            errors.append(error)

    def restore():
        try:
            results["restore"] = service.restore("alice", "c2")
        except BaseException as error:
            errors.append(error)

    deleter = threading.Thread(target=delete, name="deleter")
    restorer = threading.Thread(target=restore, name="restorer")
    deleter.start()
    assert archive_loaded.wait(timeout=5)
    restorer.start()
    first_outcome = outcomes.get(timeout=5)
    release_delete.set()
    deleter.join(timeout=5)
    restorer.join(timeout=5)

    assert not deleter.is_alive()
    assert not restorer.is_alive()
    assert errors == []
    assert first_outcome == ("lock", False)
    assert results["delete"].changed is True
    assert results["restore"].changed is False
    assert [item.candidate_id for item in repository.load_board("alice").recommendations] == [
        "c1",
        "c3",
    ]
    assert repository.load_archive("alice").entries == []


def test_clear_profile_serializes_with_concurrent_profile_and_board_save(monkeypatch):
    """清理完成后等待中的推荐提交可写入新画像及榜单。"""
    repository = AgentRankRepository(FakePlugin())
    repository.save_profile(
        UserProfile(profile_id="alice", username="alice", summary="old")
    )
    repository.save_board(_board())
    service = ArchiveService(repository)
    profile_loaded = threading.Event()
    release_clear = threading.Event()
    outcomes = queue.Queue()
    _track_lock_attempt(
        monkeypatch, repository, "writer", "board_archive", outcomes
    )
    original_load = repository.load_profile

    def pause_clear_read(profile_id):
        profile = original_load(profile_id)
        if threading.current_thread().name == "clearer":
            profile_loaded.set()
            if not release_clear.wait(timeout=5):
                raise TimeoutError("profile clear read was not released")
        return profile

    monkeypatch.setattr(repository, "load_profile", pause_clear_read)
    results = {}
    errors = []

    def clear():
        try:
            results["clear"] = service.clear_profile("alice")
        except BaseException as error:
            errors.append(error)

    def save_new_state():
        try:
            results["save"] = repository.save_profile_and_board(
                UserProfile(
                    profile_id="alice", username="alice", summary="new"
                ),
                RecommendationBoard(
                    profile_id="alice",
                    username="alice",
                    run_id="run-new",
                    status="success",
                ),
            )
        except BaseException as error:
            errors.append(error)

    clearer = threading.Thread(target=clear, name="clearer")
    writer = threading.Thread(target=save_new_state, name="writer")
    clearer.start()
    assert profile_loaded.wait(timeout=5)
    writer.start()
    lock_outcome = outcomes.get(timeout=5)
    release_clear.set()
    clearer.join(timeout=5)
    writer.join(timeout=5)

    assert not clearer.is_alive()
    assert not writer.is_alive()
    assert errors == []
    assert lock_outcome == ("lock", False)
    assert results["clear"].changed is True
    assert repository.load_profile("alice").summary == "new"
    assert repository.load_board("alice").run_id == "run-new"
