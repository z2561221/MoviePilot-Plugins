"""画像数据迁移、保留裁剪与重置。"""

import copy
from typing import Any, Dict, Iterable, List, Mapping, Tuple

from ..model.candidate import backfill_media_identity_payload
from ..model.candidate_snapshot import CandidateSnapshot
from ..model.feedback import FeedbackLedgerIndex
from ..model.memory import PreferenceMemory


class RepositoryMaintenance:
    """在仓储的同一数据域和锁内维护画像数据。"""

    def initialize_additive_storage(self, profile_id: str) -> List[str]:
        """原子创建缺失的新账本与记忆空 schema，不改写旧业务数据。"""
        with self._feedback_lock(profile_id):
            index_key = self._feedback_index_key(profile_id)
            memory_key = self._profile_key("preference_memory", profile_id)
            old_index = self._plugin.get_data(key=index_key)
            old_memory = self._plugin.get_data(key=memory_key)

            if old_index is not None:
                self._load_feedback_index(profile_id, strict=True)
            if old_memory is not None:
                self._load_preference_memory(profile_id, strict=True)

            created: List[str] = []
            try:
                if old_index is None:
                    empty_index = FeedbackLedgerIndex.empty(profile_id)
                    self._plugin.save_data(key=index_key, value=empty_index.to_dict())
                    if self._load_feedback_index(profile_id, strict=True) != empty_index:
                        raise ValueError("feedback ledger migration readback mismatch")
                    created.append("feedback_event_index")
                if old_memory is None:
                    empty_memory = PreferenceMemory.empty(profile_id)
                    self._plugin.save_data(key=memory_key, value=empty_memory.to_dict())
                    if self._load_preference_memory(profile_id, strict=True) != empty_memory:
                        raise ValueError("preference memory migration readback mismatch")
                    created.append("preference_memory")
            except Exception as error:
                rollback_errors: List[str] = []
                for key, value in (
                    (index_key, old_index),
                    (memory_key, old_memory),
                ):
                    try:
                        self._restore_raw(key, value)
                    except Exception as rollback_error:
                        rollback_errors.append(f"{key}: {rollback_error}")
                detail = type(error).__name__
                if rollback_errors:
                    detail = f"{detail}; rollback_failed={len(rollback_errors)}"
                self._record_recovery(
                    self._profile_key("storage_migration", profile_id),
                    "profile_storage_migration_failed",
                    detail,
                )
                if rollback_errors:
                    raise RuntimeError(
                        "profile storage migration and rollback both failed"
                    ) from error
                raise
            return created

    @staticmethod
    def _backfill_identity_items(items: Any) -> Tuple[Any, int, int]:
        """补全候选或榜单条目身份，非映射项目保持原样。"""
        if not isinstance(items, list):
            return items, 0, 0
        migrated: List[Any] = []
        updated = 0
        unresolved = 0
        for item in items:
            if not isinstance(item, Mapping):
                migrated.append(item)
                continue
            payload, changed, missing = backfill_media_identity_payload(item)
            migrated.append(payload)
            updated += int(changed)
            unresolved += int(missing)
        return migrated, updated, unresolved

    @classmethod
    def _backfill_board_payload(cls, value: Any) -> Tuple[Any, int, int]:
        """复制榜单载荷并补全推荐条目的媒体身份。"""
        if not isinstance(value, Mapping):
            return value, 0, 0
        payload = copy.deepcopy(dict(value))
        recommendations, updated, unresolved = cls._backfill_identity_items(
            payload.get("recommendations")
        )
        if updated:
            payload["recommendations"] = recommendations
        return payload, updated, unresolved

    @classmethod
    def _backfill_snapshot_payload(cls, value: Any) -> Tuple[Any, int, int]:
        """补全候选快照身份并按新内容重新封存哈希。"""
        if not isinstance(value, Mapping):
            return value, 0, 0
        payload = copy.deepcopy(dict(value))
        candidates, updated, unresolved = cls._backfill_identity_items(
            payload.get("candidates")
        )
        if not updated:
            return payload, 0, unresolved
        payload["candidates"] = candidates
        if not unresolved:
            payload["schema_version"] = 4
            snapshot = CandidateSnapshot(
                profile_id=payload.get("profile_id"),
                run_id=payload.get("run_id"),
                profile_version=dict(payload.get("profile_version") or {}),
                retrieval_plan=dict(payload.get("retrieval_plan") or {}),
                candidates=candidates,
                source_stats=dict(payload.get("source_stats") or {}),
                exclusion_counts=dict(payload.get("exclusion_counts") or {}),
                generated_at=str(payload.get("generated_at") or ""),
                schema_version=4,
            ).seal()
        else:
            payload["schema_version"] = min(
                3, int(payload.get("schema_version") or 1)
            )
            snapshot = CandidateSnapshot.from_dict(payload)
        return snapshot.to_dict(), updated, unresolved

    def migrate_media_identities(self, profile_id: str) -> Dict[str, int]:
        """原子迁移旧榜单、榜单历史和候选快照身份，不删除未解析数据。"""
        target = str(profile_id or "").strip()
        if not target:
            raise ValueError("profile_id is required")
        board_key = self._profile_key("recommendation_board", target)
        history_key = self._board_history_key(target)
        updates: Dict[str, Any] = {}
        updated_count = 0
        unresolved_count = 0

        raw_board = self._plugin.get_data(key=board_key)
        board, updated, unresolved = self._backfill_board_payload(raw_board)
        updated_count += updated
        unresolved_count += unresolved
        if updated:
            updates[board_key] = board

        raw_history = self._plugin.get_data(key=history_key)
        if isinstance(raw_history, list):
            migrated_history: List[Any] = []
            history_changed = False
            for item in raw_history:
                migrated, updated, unresolved = self._backfill_board_payload(item)
                migrated_history.append(migrated)
                updated_count += updated
                unresolved_count += unresolved
                history_changed = history_changed or bool(updated)
            if history_changed:
                updates[history_key] = migrated_history

        for reference in self._candidate_index_entries(target, reconcile=False):
            key = self._candidate_key(reference["run_id"], target)
            raw_snapshot = self._plugin.get_data(key=key)
            snapshot, updated, unresolved = self._backfill_snapshot_payload(raw_snapshot)
            updated_count += updated
            unresolved_count += unresolved
            if updated:
                updates[key] = snapshot

        if updates:
            self._atomic_raw_update(
                updates=updates,
                recovery_key=self._profile_key("media_identity_migration", target),
                action="media_identity_migration_failed",
            )
            for key, expected in updates.items():
                if self._plugin.get_data(key=key) != expected:
                    raise ValueError("media identity migration readback mismatch")
        return {
            "identity_updated_count": updated_count,
            "identity_unresolved_count": unresolved_count,
            "identity_storage_count": len(updates),
        }

    def prune_learning_list(self, profile_id: str, prefix: str, limit: int) -> int:
        """裁剪未来队列、对话、分析或归因单键列表。"""
        if str(prefix or "").strip() == "feedback_queue":
            return self.prune_feedback_queue(profile_id, limit)
        if str(prefix or "").strip() == "memory_proposals":
            return self.prune_memory_proposals(profile_id, limit)
        if str(prefix or "").strip() == "pending_questions":
            return self.prune_pending_questions(profile_id, limit)
        if str(prefix or "").strip() == "conversation_messages":
            return self.prune_conversation_records(profile_id, limit)
        keep_limit = max(1, min(int(limit), 100000))
        key = self._learning_key(prefix, profile_id)
        with self._feedback_lock(profile_id):
            value = self._plugin.get_data(key=key)
            if value is None:
                return 0
            if not isinstance(value, list):
                self._record_recovery(
                    key, "ignored_corrupt_data", "bounded learning data must be a list"
                )
                raise ValueError(f"{prefix} data is corrupt")
            if len(value) <= keep_limit:
                return 0
            retained = (
                self._retain_agent_analysis_items(
                    profile_id,
                    value,
                    keep_limit,
                )
                if str(prefix or "").strip() == "agent_analysis"
                else value[-keep_limit:]
            )
            self._atomic_raw_update(
                updates={key: retained},
                recovery_key=key,
                action=f"{prefix}_prune_failed",
            )
            return len(value) - len(retained)

    @staticmethod
    def _retain_pending_records(
        items: List[Any], keep_limit: int, pending_statuses: Iterable[str]
    ) -> List[Any]:
        """保留全部未完成记录，并用剩余名额保存最新终态记录。"""
        pending = {str(value or "").strip() for value in pending_statuses}
        active_indexes = {
            index
            for index, item in enumerate(items)
            if isinstance(item, Mapping)
            and str(item.get("status") or "").strip() in pending
        }
        terminal_indexes = [
            index for index in range(len(items)) if index not in active_indexes
        ]
        terminal_slots = max(0, int(keep_limit) - len(active_indexes))
        selected = active_indexes | set(
            terminal_indexes[-terminal_slots:] if terminal_slots else []
        )
        return [item for index, item in enumerate(items) if index in selected]

    def _prune_pending_record_list(
        self,
        profile_id: str,
        prefix: str,
        limit: int,
        pending_statuses: Iterable[str],
    ) -> int:
        """裁剪指定待确认列表，同时保护所有未完成项。"""
        keep_limit = max(1, min(int(limit), 100000))
        key = self._learning_key(prefix, profile_id)
        with self._feedback_lock(profile_id):
            value = self._plugin.get_data(key=key)
            if value is None:
                return 0
            if not isinstance(value, list):
                self._record_recovery(
                    key, "ignored_corrupt_data", f"{prefix} data must be a list"
                )
                raise ValueError(f"{prefix} data is corrupt")
            retained = self._retain_pending_records(
                list(value), keep_limit, pending_statuses
            )
            removed = len(value) - len(retained)
            if removed:
                self._atomic_raw_update(
                    updates={key: retained},
                    recovery_key=key,
                    action=f"{prefix}_prune_failed",
                )
            return removed

    def prune_memory_proposals(self, profile_id: str, limit: int) -> int:
        """裁剪记忆提案终态历史，但保留全部待确认提案。"""
        return self._prune_pending_record_list(
            profile_id, "memory_proposals", limit, {"pending_confirmation"}
        )

    def prune_pending_questions(self, profile_id: str, limit: int) -> int:
        """裁剪问询终态历史，但保留全部未回答问题。"""
        return self._prune_pending_record_list(
            profile_id, "pending_questions", limit, {"pending"}
        )

    @staticmethod
    def _raw_run_ids(value: Any) -> List[str]:
        """从已知榜单或运行历史载荷中提取非空 run_id。"""
        items = value if isinstance(value, list) else [value]
        result: List[str] = []
        for item in items:
            if not isinstance(item, Mapping):
                continue
            for field_name in ("previous_run_id", "run_id"):
                run_id = str(item.get(field_name) or "").strip()
                if run_id and run_id not in result:
                    result.append(run_id)
        return result

    def _feedback_segment_keys_from_raw(self, profile_id: str) -> List[str]:
        """从原始索引安全提取反馈段键，供显式重置损坏账本。"""
        raw = self._plugin.get_data(key=self._feedback_index_key(profile_id))
        if not isinstance(raw, Mapping):
            return []
        result: List[str] = []
        for item in raw.get("segments") or []:
            if not isinstance(item, Mapping):
                continue
            try:
                segment_id = int(item.get("segment_id") or 0)
            except (TypeError, ValueError):
                continue
            if segment_id > 0:
                result.append(self._feedback_segment_key(profile_id, segment_id))
        return list(dict.fromkeys(result))

    def _candidate_keys_from_raw(self, profile_id: str) -> List[str]:
        """从候选索引、榜单和历史提取可达快照键。"""
        run_ids: List[str] = []
        raw_index = self._plugin.get_data(key=self._candidate_index_key(profile_id))
        if isinstance(raw_index, Mapping):
            for item in raw_index.get("snapshots") or []:
                if not isinstance(item, Mapping):
                    continue
                run_id = str(item.get("run_id") or "").strip()
                if run_id and run_id not in run_ids:
                    run_ids.append(run_id)
        for prefix in ("run_history", "recommendation_board", self.board_history_prefix):
            value = self._plugin.get_data(key=self._profile_key(prefix, profile_id))
            for run_id in self._raw_run_ids(value):
                if run_id not in run_ids:
                    run_ids.append(run_id)
        return [self._candidate_key(run_id, profile_id) for run_id in run_ids]

    def learning_storage_keys(self, profile_id: str) -> List[str]:
        """列出仅学习重置覆盖的当前与预留 profile 键。"""
        return list(
            dict.fromkeys(
                [
                    self._feedback_index_key(profile_id),
                    self._profile_key("preference_memory", profile_id),
                    *self._feedback_segment_keys_from_raw(profile_id),
                    *[
                        self._learning_key(prefix, profile_id)
                        for prefix in self.learning_profile_prefixes
                    ],
                ]
            )
        )

    def full_profile_storage_keys(self, profile_id: str) -> List[str]:
        """列出 AgentRank 自有 profile 数据，不包含宿主订阅或媒体库。"""
        fixed_prefixes = (
            "profile_snapshot",
            "recommendation_board",
            self.board_history_prefix,
            "archive",
            "profile_preferences",
            self.playback_snapshot_prefix,
            "run_history",
            self.candidate_snapshot_index_prefix,
            "feedback_event_index",
            "preference_memory",
        )
        return list(
            dict.fromkeys(
                [
                    *[self._profile_key(prefix, profile_id) for prefix in fixed_prefixes],
                    *self._candidate_keys_from_raw(profile_id),
                    *self._feedback_segment_keys_from_raw(profile_id),
                    *[
                        self._learning_key(prefix, profile_id)
                        for prefix in self.learning_profile_prefixes
                    ],
                    self._confirmation_key(profile_id),
                ]
            )
        )

    def reset_learning_data(self, profile_id: str) -> List[str]:
        """清空学习事实和确认记忆，保留画像、榜单、归档与人工偏好。"""
        with self._feedback_lock(profile_id), self._telegram_pending_lock:
            keys = self.learning_storage_keys(profile_id)
            index_key = self._feedback_index_key(profile_id)
            memory_key = self._profile_key("preference_memory", profile_id)
            updates = {
                index_key: FeedbackLedgerIndex.empty(profile_id).to_dict(),
                memory_key: PreferenceMemory.empty(profile_id).to_dict(),
            }
            pending_keys = [
                self._telegram_pending_session_key(session.token)
                for session in self.load_all_telegram_pending_sessions(status="")
                if session.profile_id == str(profile_id)
            ]
            delete_keys = [
                key for key in [*keys, *pending_keys] if key not in updates
            ]
            self._atomic_raw_update(
                updates=updates,
                delete_keys=delete_keys,
                recovery_key=index_key,
                action="learning_reset_failed",
            )
            return [*delete_keys, *updates]

    def reset_all_profile_data(self, profile_id: str) -> List[str]:
        """删除 AgentRank 自有 profile 数据，并保留插件配置和宿主数据。"""
        with (
            self._board_archive_lock,
            self._feedback_lock(profile_id),
            self._telegram_retry_lock,
            self._telegram_pending_lock,
        ):
            keys = self.full_profile_storage_keys(profile_id)
            updates: Dict[str, Any] = {}
            retry_sessions = self._plugin.get_data(key=self.telegram_retry_sessions_key)
            if isinstance(retry_sessions, Mapping):
                updates[self.telegram_retry_sessions_key] = {
                    token: value for token, value in retry_sessions.items()
                    if not isinstance(value, Mapping)
                    or str(value.get("profile_id") or "") != str(profile_id)
                }
            raw_sessions = self._plugin.get_data(key=self.telegram_sessions_key)
            if isinstance(raw_sessions, Mapping):
                retained_sessions = {
                    str(token): value
                    for token, value in raw_sessions.items()
                    if not isinstance(value, Mapping)
                    or str(value.get("profile_id") or "") != str(profile_id)
                }
                if retained_sessions != dict(raw_sessions):
                    updates[self.telegram_sessions_key] = retained_sessions
            pending_keys = [
                self._telegram_pending_session_key(session.token)
                for session in self.load_all_telegram_pending_sessions(status="")
                if session.profile_id == str(profile_id)
            ]
            keys = list(dict.fromkeys([*keys, *pending_keys]))
            self._atomic_raw_update(
                updates=updates,
                delete_keys=keys,
                recovery_key=self._profile_key("full_reset", profile_id),
                action="full_reset_failed",
            )
            return keys
