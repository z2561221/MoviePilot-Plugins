"""candidate_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

from typing import Any, Dict, List, Mapping, Optional
from ..model.candidate import Candidate
from ..model.candidate_snapshot import CandidateSnapshot


def _load_candidate_index(
    self, profile_id: str, *, strict: bool = False
) -> Dict[str, Any]:
    """读取候选快照索引；损坏索引不会被静默重建。"""
    key = self._candidate_index_key(profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return {"profile_id": str(profile_id), "snapshots": [], "schema_version": 1}
    try:
        if not isinstance(value, Mapping):
            raise ValueError("candidate snapshot index must be a mapping")
        if str(value.get("profile_id") or "") != str(profile_id):
            raise ValueError("candidate snapshot index profile_id mismatch")
        snapshots = value.get("snapshots") or []
        if not isinstance(snapshots, list):
            raise ValueError("candidate snapshot index snapshots must be a list")
        normalized = []
        seen = set()
        for item in snapshots:
            if not isinstance(item, Mapping):
                raise ValueError("candidate snapshot index entry is invalid")
            run_id = str(item.get("run_id") or "").strip()
            if not run_id or run_id in seen:
                raise ValueError("candidate snapshot index run_id is invalid")
            seen.add(run_id)
            normalized.append(
                {
                    "run_id": run_id,
                    "generated_at": str(item.get("generated_at") or ""),
                }
            )
        return {
            "profile_id": str(profile_id),
            "snapshots": normalized,
            "schema_version": int(value.get("schema_version") or 1),
        }
    except (TypeError, ValueError, KeyError) as error:
        self._record_recovery(key, "ignored_corrupt_data", str(error))
        if strict:
            raise ValueError("candidate snapshot index is corrupt") from error
        return {"profile_id": str(profile_id), "snapshots": [], "schema_version": 1}

def _candidate_index_entries(
    self, profile_id: str, *, reconcile: bool = False
) -> List[Dict[str, str]]:
    """返回索引条目，并可用仍在运行历史中的 run_id 补齐旧快照。"""
    with self._feedback_lock(profile_id):
        index = self._load_candidate_index(profile_id, strict=True)
        entries = list(index["snapshots"])
        known = {item["run_id"] for item in entries}
        history = self.load_run_history(profile_id)
        board = self.load_board(profile_id)
        run_ids = [run.run_id for run in reversed(history)]
        if board is not None:
            run_ids.extend(
                item
                for item in (board.previous_run_id, board.run_id)
                if item
            )
        changed = False
        for run_id in run_ids:
            run_id = str(run_id or "").strip()
            if not run_id or run_id in known:
                continue
            snapshot = self.load_candidate_snapshot_record(run_id, profile_id)
            if snapshot is None:
                continue
            entries.append(
                {"run_id": run_id, "generated_at": snapshot.generated_at}
            )
            known.add(run_id)
            changed = True
        if changed and reconcile:
            updated = {
                "profile_id": str(profile_id),
                "snapshots": entries,
                "schema_version": 1,
            }
            self._atomic_raw_update(
                updates={self._candidate_index_key(profile_id): updated},
                recovery_key=self._candidate_index_key(profile_id),
                action="candidate_snapshot_index_reconcile_failed",
            )
        return entries

def candidate_snapshot_references(
    self, profile_id: str, *, reconcile: bool = False
) -> List[Dict[str, str]]:
    """返回候选快照引用；仅生命周期裁剪会显式补写旧索引。"""
    return self._candidate_index_entries(profile_id, reconcile=reconcile)

def save_candidate_snapshot(self, snapshot: CandidateSnapshot) -> None:
    """首次保存候选快照并原子登记 profile 级索引。"""
    if not isinstance(snapshot, CandidateSnapshot):
        raise TypeError("snapshot must be CandidateSnapshot")
    profile_id = snapshot.profile_id
    key = self._candidate_key(snapshot.run_id, profile_id)
    index_key = self._candidate_index_key(profile_id)
    with self._feedback_lock(profile_id):
        if self._plugin.get_data(key=key) is not None:
            raise ValueError("candidate snapshot already exists")
        payload = snapshot.to_dict()
        CandidateSnapshot.from_dict(payload)
        indexed_entries = self._candidate_index_entries(profile_id, reconcile=False)
        if any(item["run_id"] == snapshot.run_id for item in indexed_entries):
            raise ValueError("candidate snapshot index already contains run_id")
        all_entries = [
            *indexed_entries,
            {"run_id": snapshot.run_id, "generated_at": snapshot.generated_at},
        ]
        retained_entries = all_entries[-self._candidate_snapshot_limit :]
        retained_ids = {item["run_id"] for item in retained_entries}
        delete_keys = [
            self._candidate_key(item["run_id"], profile_id)
            for item in all_entries[: -self._candidate_snapshot_limit]
            if item["run_id"] not in retained_ids
        ]
        updated_index = {
            "profile_id": profile_id,
            "snapshots": retained_entries,
            "schema_version": 1,
        }
        self._atomic_raw_update(
            updates={key: payload, index_key: updated_index},
            delete_keys=delete_keys,
            recovery_key=key,
            action="candidate_snapshot_write_failed",
        )
        verified = self.load_candidate_snapshot_record(snapshot.run_id, profile_id)
        if verified is None or verified.content_hash != snapshot.content_hash:
            raise ValueError("candidate snapshot readback mismatch")

def load_candidate_snapshot_record(
    self, run_id: str, profile_id: str
) -> Optional[CandidateSnapshot]:
    """读取并校验完整候选快照记录；损坏时返回空。"""
    key = self._candidate_key(run_id, profile_id)
    value = self._plugin.get_data(key=key)
    if value is None:
        return None
    try:
        snapshot = CandidateSnapshot.from_dict(value)
        if snapshot.run_id != str(run_id):
            raise ValueError("candidate snapshot run_id mismatch")
        if snapshot.profile_id != str(profile_id):
            raise ValueError("candidate snapshot profile_id mismatch")
        return snapshot
    except (TypeError, ValueError, KeyError) as error:
        self._record_recovery(key, "ignored_corrupt_data", str(error))
        return None

def load_candidate_snapshot(self, run_id: str, profile_id: str) -> List[Candidate]:
    """读取本轮候选快照；损坏时返回空列表并记录证据。"""
    snapshot = self.load_candidate_snapshot_record(run_id, profile_id)
    return list(snapshot.candidates) if snapshot is not None else []

def prune_candidate_snapshots(self, profile_id: str, limit: int) -> int:
    """保留最新的有限候选快照，并原子删除过期快照。"""
    keep_limit = max(1, min(int(limit), 500))
    with self._feedback_lock(profile_id):
        entries = self._candidate_index_entries(profile_id, reconcile=True)
        if len(entries) <= keep_limit:
            return 0
        retained = entries[-keep_limit:]
        removed = entries[:-keep_limit]
        retained_ids = {item["run_id"] for item in retained}
        delete_keys = [
            self._candidate_key(item["run_id"], profile_id)
            for item in removed
            if item["run_id"] not in retained_ids
        ]
        updated_index = {
            "profile_id": str(profile_id),
            "snapshots": retained,
            "schema_version": 1,
        }
        self._atomic_raw_update(
            updates={self._candidate_index_key(profile_id): updated_index},
            delete_keys=delete_keys,
            recovery_key=self._candidate_index_key(profile_id),
            action="candidate_snapshot_prune_failed",
        )
        return len(delete_keys)
