"""基于 MoviePilot 插件数据接口的稳定画像身份存储仓库。"""

import copy
import threading
import uuid
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Tuple, Type, TypeVar
from urllib.parse import quote

from ..model.archive import ArchiveFeedback
from ..model.analysis import RecommendationAnalysis
from ..model.board import RecommendationBoard
from ..model.candidate import Candidate, backfill_media_identity_payload
from ..model.candidate_snapshot import CandidateSnapshot
from ..model.conversation import (
    ConversationCommand,
    ConversationMessage,
    ConversationThread,
)
from ..model.feedback import (
    BoardConsumption,
    FeedbackAppendResult,
    FeedbackEvent,
    FeedbackEventPointer,
    FeedbackEventSegment,
    FeedbackLedgerIndex,
    ShortTermSignal,
)
from ..model.feedback_queue import FeedbackQueueJob
from ..model.feedback_decision import MemoryProposal, PendingQuestion
from ..model.feedback_understanding import FeedbackUnderstandingRecord
from ..model.memory import (
    MemoryProjectionResult,
    PreferenceMemory,
    PreferenceMemoryItem,
)
from ..model.outcome import OutcomeAttribution
from ..model.profile import UserProfile
from ..model.profile_preferences import ProfilePreferences
from ..model.playback import PlaybackSnapshot
from ..model.policy import PolicySnapshot
from ..model.run import AdaptiveFingerprints, LearningHealth, RecommendationRun
from ..model.telegram_selection import TelegramSelectionSession
from ..model.telegram_pending import TelegramPendingSession
from ..model.telegram_retry import TelegramRetrySession
from .data import PluginDataStore
from .feedback_projection import FeedbackPolarityCache
from .locks import RepositoryLocks
from .telegram import TelegramSessionStore


ModelType = TypeVar("ModelType")


from . import board_store
from . import candidate_store
from . import feedback_store
from . import memory_store
from . import conversation_store
from . import profile_store
from . import analysis_store


class AgentRankRepository:
    """统一封装 AgentRank 的 profile_id 隔离键与容错读取。"""

    recovery_log_key = "agentrank_recovery_log"
    telegram_sessions_key = "telegram_selection_sessions"
    telegram_pending_sessions_key = "telegram_pending_sessions"
    telegram_pending_session_prefix = "telegram_pending_session"
    telegram_retry_sessions_key = "telegram_retry_sessions"
    board_history_prefix = "board_history"
    playback_snapshot_prefix = "playback_snapshot"
    candidate_snapshot_index_prefix = "candidate_snapshot_index"
    confirmation_prefix = "full_reset_confirmation"
    learning_profile_prefixes = (
        "board_consumption",
        "short_term_signals",
        "adaptive_fingerprints",
        "learning_health",
        "feedback_queue",
        "memory_proposals",
        "pending_questions",
        "conversation",
        "conversation_messages",
        "conversation_reads",
        "policy_snapshot",
        "attribution",
        "agent_analysis",
    )

    def __init__(
        self,
        plugin: Any,
        history_limit: int = 50,
        feedback_segment_size: int = 100,
        candidate_snapshot_limit: int = 20,
        feedback_event_limit: int = 1000,
    ):
        """绑定插件数据接口并设置历史、快照和反馈保留上限。"""
        self._plugin = plugin
        self._locks = RepositoryLocks(plugin)
        self._data_store = PluginDataStore(plugin, self.recovery_log_key)
        self._telegram_store = TelegramSessionStore(self._data_store, self._locks)
        self._feedback_projection = FeedbackPolarityCache()
        self._history_limit = max(1, min(int(history_limit), 200))
        self._feedback_segment_size = max(
            1, min(int(feedback_segment_size), 1000)
        )
        self._candidate_snapshot_limit = max(
            1, min(int(candidate_snapshot_limit), 500)
        )
        self._feedback_event_limit = max(
            1, min(int(feedback_event_limit), 100000)
        )

    @staticmethod
    def _scope(value: str, field_name: str) -> str:
        """校验并转义画像 ID 或运行标识，避免键空间碰撞。"""
        text = str(value or "").strip()
        if not text:
            raise ValueError(f"{field_name} is required")
        return quote(text, safe="@._-")

    def _profile_key(self, prefix: str, profile_id: str) -> str:
        """生成带新命名空间的 profile_id 持久化键。"""
        return f"{prefix}:profile:{self._scope(profile_id, 'profile_id')}"

    def _candidate_key(self, run_id: str, profile_id: str) -> str:
        """生成按运行和 profile_id 双重隔离的候选快照键。"""
        return (
            f"candidate_snapshot:profile:{self._scope(profile_id, 'profile_id')}:"
            f"run:{self._scope(run_id, 'run_id')}"
        )

    def _candidate_index_key(self, profile_id: str) -> str:
        """生成按 profile 隔离的候选快照索引键。"""
        return self._profile_key(self.candidate_snapshot_index_prefix, profile_id)

    def _board_history_key(self, profile_id: str) -> str:
        """生成按 profile 隔离的历史榜单快照键。"""
        return self._profile_key(self.board_history_prefix, profile_id)

    def _confirmation_key(self, profile_id: str) -> str:
        """生成彻底重置一次性确认记录键。"""
        return self._profile_key(self.confirmation_prefix, profile_id)

    def _feedback_index_key(self, profile_id: str) -> str:
        """生成按 profile_id 隔离的反馈账本索引键。"""
        return self._profile_key("feedback_event_index", profile_id)

    def _feedback_segment_key(self, profile_id: str, segment_id: int) -> str:
        """生成按 profile_id 和段号隔离的反馈事件段键。"""
        if int(segment_id) <= 0:
            raise ValueError("segment_id must be positive")
        return (
            f"feedback_event_segment:profile:{self._scope(profile_id, 'profile_id')}:"
            f"segment:{int(segment_id):08d}"
        )

    def _learning_key(self, prefix: str, profile_id: str) -> str:
        """生成未来学习辅助存储的 profile 键。"""
        if prefix not in self.learning_profile_prefixes:
            raise ValueError("unknown learning storage prefix")
        return self._profile_key(prefix, profile_id)

    @property
    def _board_archive_lock(self) -> threading.RLock:
        """Share the board lock within the current plugin data namespace."""
        return self._locks.lock("board_archive")

    @property
    def _telegram_pending_lock(self) -> threading.RLock:
        """Serialize Telegram pending sessions within the plugin data namespace."""
        return self._locks.lock("telegram_pending")

    @property
    def _telegram_retry_lock(self) -> threading.RLock:
        """Serialize Telegram retry sessions within the plugin data namespace."""
        return self._locks.lock("telegram_retry")

    def _feedback_lock(self, profile_id: str) -> threading.RLock:
        """Share active profile locks within one plugin data namespace."""
        return self._locks.lock("feedback", self._scope(profile_id, "profile_id"))

    def release_read_caches(self) -> None:
        """Release memory projections while keeping persistent data readable."""
        self._feedback_projection.close()

    @contextmanager
    def profile_data_guard(self, profile_id: str) -> Iterator[None]:
        """串行化 profile 级候选、反馈、记忆和重置写入。"""
        with self._feedback_lock(profile_id):
            yield

    def _mark_retention_failure(self, profile_id: str, data_kind: str) -> None:
        """把保留裁剪失败标记到运行态，不影响已写入的用户事实。"""
        status = getattr(self._plugin, "_data_lifecycle_status", None)
        if not isinstance(status, dict):
            return
        profiles = status.setdefault("profiles", [])
        item = next(
            (
                entry
                for entry in profiles
                if isinstance(entry, dict)
                and str(entry.get("profile_id") or "") == str(profile_id)
            ),
            None,
        )
        if item is None:
            item = {
                "profile_id": str(profile_id),
                "status": "failed",
                "pruned": {},
                "message": "数据保留维护失败，已保留现有数据",
            }
            profiles.append(item)
        item["status"] = "failed"
        item["message"] = "数据保留维护失败，已保留现有数据"
        failures = item.setdefault("retention_failures", [])
        if data_kind not in failures:
            failures.append(str(data_kind))
        status["status"] = "partial_failed"

    @contextmanager
    def board_archive_guard(self, profile_id: str) -> Iterator[None]:
        """串行化榜单提交与归档反馈，避免读改写竞态。"""
        self._scope(profile_id, "profile_id")
        with self._board_archive_lock:
            yield

    @contextmanager
    def feedback_action_guard(self, profile_id: str) -> Iterator[None]:
        """按固定锁顺序串行化榜单、归档与反馈事件复合动作。"""
        with self._board_archive_lock, self._feedback_lock(profile_id):
            yield

    def _record_recovery(self, key: str, action: str, detail: str = "") -> None:
        """Delegate to the shared plugin data facility."""
        return self._data_store.record_recovery(key, action, detail)

    def _atomic_raw_update(
        self,
        *,
        updates: Mapping[str, Any] = None,
        delete_keys: Iterable[str] = (),
        recovery_key: str,
        action: str,
    ) -> None:
        """Delegate to the shared plugin data facility."""
        return self._data_store.atomic_update(updates=updates, delete_keys=delete_keys, recovery_key=recovery_key, action=action)

    def _load_model(
        self,
        key: str,
        model_type: Type[ModelType],
    ) -> Optional[ModelType]:
        """Delegate to the shared plugin data facility."""
        return self._data_store.load_model(key, model_type)

    def _load_scoped_model(
        self,
        key: str,
        model_type: Type[ModelType],
        profile_id: str,
    ) -> Optional[ModelType]:
        """Delegate to the shared plugin data facility."""
        return self._data_store.load_scoped_model(key, model_type, profile_id)

    def save_profile(self, profile: UserProfile) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_profile(self, profile)

    def load_profile(self, profile_id: str) -> Optional[UserProfile]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_profile(self, profile_id)

    def save_profile_preferences(self, preferences: ProfilePreferences) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_profile_preferences(self, preferences)

    def load_profile_preferences(self, profile_id: str) -> ProfilePreferences:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_profile_preferences(self, profile_id)

    def load_conversation_thread(
        self, profile_id: str
    ) -> Optional[ConversationThread]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.load_conversation_thread(self, profile_id)

    def load_conversation_records(
        self, profile_id: str, *, strict: bool = False
    ) -> Tuple[List[ConversationMessage], List[ConversationCommand]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.load_conversation_records(self, profile_id, strict=strict)

    def load_conversation_read_marker(
        self, profile_id: str, actor_id: str
    ) -> Optional[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.load_conversation_read_marker(self, profile_id, actor_id)

    def save_conversation_read_marker(
        self, profile_id: str, actor_id: str, message_id: str
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.save_conversation_read_marker(self, profile_id, actor_id, message_id)

    def save_conversation_state(
        self,
        thread: ConversationThread,
        messages: Iterable[ConversationMessage],
        commands: Iterable[ConversationCommand],
        *,
        limit: int = 200,
        action: str = "conversation_write_failed",
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.save_conversation_state(
            self,
            thread,
            messages,
            commands,
            limit=limit,
            action=action,
        )

    def prune_conversation_records(self, profile_id: str, limit: int) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.prune_conversation_records(self, profile_id, limit)

    def load_outcome_attributions(
        self, profile_id: str, *, strict: bool = False
    ) -> List[OutcomeAttribution]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_outcome_attributions(self, profile_id, strict=strict)

    def save_outcome_attributions(
        self,
        profile_id: str,
        records: Iterable[OutcomeAttribution],
        *,
        limit: int = 500,
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.save_outcome_attributions(self, profile_id, records, limit=limit)

    def save_playback_snapshot(self, snapshot: PlaybackSnapshot) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_playback_snapshot(self, snapshot)

    def load_playback_snapshot(self, profile_id: str) -> Optional[PlaybackSnapshot]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_playback_snapshot(self, profile_id)

    def _load_board_consumptions(self, profile_id: str) -> List[BoardConsumption]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store._load_board_consumptions(self, profile_id)

    def load_board_consumptions(
        self, profile_id: str, *, limit: Optional[int] = None
    ) -> List[BoardConsumption]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_board_consumptions(self, profile_id, limit=limit)

    def load_board_consumption(
        self, profile_id: str, run_id: str, board_revision: int
    ) -> Optional[BoardConsumption]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_board_consumption(self, profile_id, run_id, board_revision)

    def save_board_consumption(self, consumption: BoardConsumption) -> BoardConsumption:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.save_board_consumption(self, consumption)

    def record_board_exposure(
        self,
        profile_id: str,
        run_id: str,
        board_revision: int,
        candidate_ids: Iterable[Any],
        observed_at: str,
    ) -> BoardConsumption:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.record_board_exposure(
            self,
            profile_id,
            run_id,
            board_revision,
            candidate_ids,
            observed_at,
        )

    def record_board_detail_opened(
        self,
        profile_id: str,
        run_id: str,
        board_revision: int,
        candidate_id: str,
        observed_at: str,
    ) -> BoardConsumption:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.record_board_detail_opened(
            self,
            profile_id,
            run_id,
            board_revision,
            candidate_id,
            observed_at,
        )

    def record_board_interaction(
        self,
        profile_id: str,
        run_id: str,
        board_revision: int,
        kind: str,
        observed_at: str,
    ) -> BoardConsumption:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.record_board_interaction(self, profile_id, run_id, board_revision, kind, observed_at)

    def _load_short_term_signals(self, profile_id: str) -> List[ShortTermSignal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._load_short_term_signals(self, profile_id)

    def load_short_term_signals(
        self, profile_id: str, *, limit: Optional[int] = None
    ) -> List[ShortTermSignal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.load_short_term_signals(self, profile_id, limit=limit)

    def append_short_term_signal(
        self, signal: ShortTermSignal
    ) -> Tuple[ShortTermSignal, bool]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.append_short_term_signal(self, signal)

    def load_adaptive_fingerprints(
        self, profile_id: str
    ) -> Optional[AdaptiveFingerprints]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_adaptive_fingerprints(self, profile_id)

    def save_adaptive_fingerprints(
        self, fingerprints: AdaptiveFingerprints
    ) -> AdaptiveFingerprints:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_adaptive_fingerprints(self, fingerprints)

    def load_learning_health(self, profile_id: str) -> Optional[LearningHealth]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_learning_health(self, profile_id)

    def build_learning_health(self, profile_id: str) -> LearningHealth:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.build_learning_health(self, profile_id)

    def calculate_learning_health(
        self,
        profile_id: str,
        *,
        memory: Optional[PreferenceMemory] = None,
        questions: Optional[List[PendingQuestion]] = None,
        consumptions: Optional[List[BoardConsumption]] = None,
        attributions: Optional[List[OutcomeAttribution]] = None,
    ) -> LearningHealth:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.calculate_learning_health(
            self,
            profile_id,
            memory=memory,
            questions=questions,
            consumptions=consumptions,
            attributions=attributions,
        )

    def save_learning_health(self, health: LearningHealth) -> LearningHealth:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_learning_health(self, health)

    def save_board(self, board: RecommendationBoard) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.save_board(self, board)

    def load_board(self, profile_id: str) -> Optional[RecommendationBoard]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_board(self, profile_id)

    def _board_history_after_save(
        self, board: RecommendationBoard
    ) -> List[Dict[str, Any]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store._board_history_after_save(self, board)

    def load_board_history(self, profile_id: str) -> List[RecommendationBoard]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_board_history(self, profile_id)

    def save_archive(self, archive: ArchiveFeedback) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.save_archive(self, archive)

    def load_archive(self, profile_id: str) -> ArchiveFeedback:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.load_archive(self, profile_id)

    def _load_feedback_index(
        self, profile_id: str, *, strict: bool = False
    ) -> FeedbackLedgerIndex:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._load_feedback_index(self, profile_id, strict=strict)

    def _load_feedback_segment(
        self,
        profile_id: str,
        segment_id: int,
        *,
        strict: bool = False,
    ) -> Optional[FeedbackEventSegment]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._load_feedback_segment(self, profile_id, segment_id, strict=strict)

    def _find_feedback_event(
        self,
        index: FeedbackLedgerIndex,
        idempotency_key: str,
        *,
        strict: bool = False,
    ) -> Optional[FeedbackEvent]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._find_feedback_event(self, index, idempotency_key, strict=strict)

    def _enforce_feedback_retention(
        self, profile_id: str, index: FeedbackLedgerIndex
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._enforce_feedback_retention(self, profile_id, index)

    def append_feedback_event(self, event: FeedbackEvent) -> FeedbackAppendResult:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.append_feedback_event(self, event)

    def load_feedback_event(
        self, profile_id: str, idempotency_key: str
    ) -> Optional[FeedbackEvent]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.load_feedback_event(self, profile_id, idempotency_key)

    def load_feedback_events(
        self,
        profile_id: str,
        *,
        after_sequence: int = 0,
        limit: Optional[int] = None,
    ) -> List[FeedbackEvent]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.load_feedback_events(self, profile_id, after_sequence=after_sequence, limit=limit)

    def load_feedback_polarities(self, profile_id: str, run_id: str) -> dict[str, str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.load_feedback_polarities(self, profile_id, run_id)

    def _load_preference_memory(
        self, profile_id: str, *, strict: bool = False
    ) -> PreferenceMemory:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store._load_preference_memory(self, profile_id, strict=strict)

    def load_preference_memory(self, profile_id: str) -> PreferenceMemory:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.load_preference_memory(self, profile_id)

    def load_policy_snapshot(self, profile_id: str) -> Optional[PolicySnapshot]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_policy_snapshot(self, profile_id)

    def save_policy_snapshot(
        self,
        snapshot: PolicySnapshot,
        *,
        expected_memory_revision: int,
    ) -> Optional[PolicySnapshot]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_policy_snapshot(
            self,
            snapshot,
            expected_memory_revision=expected_memory_revision,
        )

    def project_preference_memory(
        self,
        profile_id: str,
        items: List[PreferenceMemoryItem],
        *,
        expected_revision: int,
        source_event_sequence: int,
    ) -> MemoryProjectionResult:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.project_preference_memory(
            self,
            profile_id,
            items,
            expected_revision=expected_revision,
            source_event_sequence=source_event_sequence,
        )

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

    def _load_candidate_index(
        self, profile_id: str, *, strict: bool = False
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store._load_candidate_index(self, profile_id, strict=strict)

    def _candidate_index_entries(
        self, profile_id: str, *, reconcile: bool = False
    ) -> List[Dict[str, str]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store._candidate_index_entries(self, profile_id, reconcile=reconcile)

    def candidate_snapshot_references(
        self, profile_id: str, *, reconcile: bool = False
    ) -> List[Dict[str, str]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store.candidate_snapshot_references(self, profile_id, reconcile=reconcile)

    def save_candidate_snapshot(self, snapshot: CandidateSnapshot) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store.save_candidate_snapshot(self, snapshot)

    def load_candidate_snapshot_record(
        self, run_id: str, profile_id: str
    ) -> Optional[CandidateSnapshot]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store.load_candidate_snapshot_record(self, run_id, profile_id)

    def load_candidate_snapshot(self, run_id: str, profile_id: str) -> List[Candidate]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store.load_candidate_snapshot(self, run_id, profile_id)

    def prune_candidate_snapshots(self, profile_id: str, limit: int) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return candidate_store.prune_candidate_snapshots(self, profile_id, limit)

    def prune_feedback_events(self, profile_id: str, limit: int) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.prune_feedback_events(self, profile_id, limit)

    def _load_feedback_queue_locked(
        self, profile_id: str, *, strict: bool = False
    ) -> List[FeedbackQueueJob]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._load_feedback_queue_locked(self, profile_id, strict=strict)

    def load_feedback_queue(self, profile_id: str) -> List[FeedbackQueueJob]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.load_feedback_queue(self, profile_id)

    def _save_feedback_queue_locked(
        self, profile_id: str, jobs: Iterable[FeedbackQueueJob]
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store._save_feedback_queue_locked(self, profile_id, jobs)

    def enqueue_feedback_job(
        self,
        job: FeedbackQueueJob,
        *,
        limit: int = 200,
        debounce_until: datetime = None,
    ) -> FeedbackQueueJob:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.enqueue_feedback_job(self, job, limit=limit, debounce_until=debounce_until)

    def claim_next_feedback_job(
        self, profile_id: str, *, lease_id: str, now: datetime = None
    ) -> Optional[FeedbackQueueJob]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.claim_next_feedback_job(self, profile_id, lease_id=lease_id, now=now)

    def replace_feedback_job(
        self,
        job: FeedbackQueueJob,
        *,
        expected_lease_id: str = "",
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.replace_feedback_job(self, job, expected_lease_id=expected_lease_id)

    def recover_feedback_queue(
        self, profile_id: str, *, now: datetime = None
    ) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.recover_feedback_queue(self, profile_id, now=now)

    def prune_feedback_queue(self, profile_id: str, limit: int) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return feedback_store.prune_feedback_queue(self, profile_id, limit)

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

    def _retain_agent_analysis_items(
        self,
        profile_id: str,
        items: Iterable[Any],
        keep_limit: int,
        *,
        mandatory_analysis_ids: Iterable[str] = (),
        mandatory_event_ids: Iterable[str] = (),
    ) -> List[Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store._retain_agent_analysis_items(
            self,
            profile_id,
            items,
            keep_limit,
            mandatory_analysis_ids=mandatory_analysis_ids,
            mandatory_event_ids=mandatory_event_ids,
        )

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

    def load_feedback_understandings(
        self, profile_id: str
    ) -> List[FeedbackUnderstandingRecord]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store.load_feedback_understandings(self, profile_id)

    def load_recommendation_analyses(
        self, profile_id: str, run_id: str = ""
    ) -> List[RecommendationAnalysis]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store.load_recommendation_analyses(self, profile_id, run_id)

    def save_board_with_recommendation_analyses(
        self,
        board: RecommendationBoard,
        analyses: Iterable[RecommendationAnalysis],
        *,
        limit: int = 500,
        archive: ArchiveFeedback = None,
    ) -> None:
        """原子保存榜单与同轮分析，并可一并替换忽略归档。"""
        if archive is not None and archive.profile_id != board.profile_id:
            raise ValueError("board and archive profile_id mismatch")
        values = list(analyses or ())
        expected = {item.candidate_id: item.analysis_id for item in board.recommendations}
        actual: Dict[str, str] = {}
        for analysis in values:
            if not isinstance(analysis, RecommendationAnalysis):
                raise TypeError("analyses must contain RecommendationAnalysis")
            if analysis.profile_id != board.profile_id or analysis.run_id != board.run_id:
                raise ValueError("board and recommendation analysis scope mismatch")
            actual[analysis.candidate_id] = analysis.analysis_id
        if (
            actual != expected
            or len(actual) != len(values)
            or len(expected) != len(board.recommendations)
        ):
            raise ValueError("board recommendation analyses are incomplete")
        keep_limit = max(len(values), min(max(1, int(limit)), 100000))
        board_key = self._profile_key("recommendation_board", board.profile_id)
        analysis_key = self._learning_key("agent_analysis", board.profile_id)
        with self._board_archive_lock, self._feedback_lock(board.profile_id):
            raw = self._plugin.get_data(key=analysis_key)
            if raw is None:
                items: List[Any] = []
            elif isinstance(raw, list):
                items = list(raw)
            else:
                self._record_recovery(
                    analysis_key,
                    "ignored_corrupt_data",
                    "agent analysis must be a list",
                )
                raise ValueError("agent analysis data is corrupt")
            replacement_ids = {analysis.analysis_id for analysis in values}
            retained = [
                item
                for item in items
                if not (
                    isinstance(item, Mapping)
                    and str(item.get("record_type") or "")
                    == "recommendation_analysis"
                    and str(item.get("analysis_id") or "") in replacement_ids
                )
            ]
            retained.extend(analysis.to_dict() for analysis in values)
            updates = {
                board_key: board.to_dict(),
                analysis_key: retained[-keep_limit:],
                self._board_history_key(board.profile_id): self._board_history_after_save(
                    board
                ),
            }
            if archive is not None:
                updates[self._profile_key("archive", board.profile_id)] = (
                    archive.to_dict()
                )
            self._atomic_raw_update(
                updates=updates,
                recovery_key=analysis_key,
                action="recommendation_analysis_write_failed",
            )

    def revise_recommendation_analysis(
        self,
        *,
        profile_id: str,
        candidate_id: str,
        run_id: str,
        source_analysis_id: str,
        revision_analysis_id: str,
        revision_event_id: str,
        revised_reason: str,
        correction_note: str,
        prompt_fingerprint: str,
        created_at: str,
        limit: int = 500,
    ) -> RecommendationAnalysis:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store.revise_recommendation_analysis(
            self,
            profile_id=profile_id,
            candidate_id=candidate_id,
            run_id=run_id,
            source_analysis_id=source_analysis_id,
            revision_analysis_id=revision_analysis_id,
            revision_event_id=revision_event_id,
            revised_reason=revised_reason,
            correction_note=correction_note,
            prompt_fingerprint=prompt_fingerprint,
            created_at=created_at,
            limit=limit,
        )

    def load_feedback_understanding(
        self, profile_id: str, event_id: str
    ) -> Optional[FeedbackUnderstandingRecord]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store.load_feedback_understanding(self, profile_id, event_id)

    def append_feedback_understanding(
        self,
        record: FeedbackUnderstandingRecord,
        *,
        limit: int = 500,
        mandatory_analysis_ids: Iterable[str] = (),
    ) -> FeedbackUnderstandingRecord:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return analysis_store.append_feedback_understanding(
            self,
            record,
            limit=limit,
            mandatory_analysis_ids=mandatory_analysis_ids,
        )

    def load_memory_proposals(self, profile_id: str) -> List[MemoryProposal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.load_memory_proposals(self, profile_id)

    def load_memory_proposal(
        self, profile_id: str, event_id: str
    ) -> Optional[MemoryProposal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.load_memory_proposal(self, profile_id, event_id)

    def get_memory_proposal(
        self, profile_id: str, proposal_id: str
    ) -> Optional[MemoryProposal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.get_memory_proposal(self, profile_id, proposal_id)

    def append_memory_proposal(
        self, proposal: MemoryProposal, *, limit: int = 500
    ) -> MemoryProposal:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.append_memory_proposal(self, proposal, limit=limit)

    def replace_memory_proposal(
        self, proposal: MemoryProposal, *, expected_status: str
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.replace_memory_proposal(self, proposal, expected_status=expected_status)

    def project_memory_proposal(
        self,
        proposal: MemoryProposal,
        items: List[PreferenceMemoryItem],
        *,
        confirmed_by_mp_user_id: str,
        resolved_at: str,
    ) -> Tuple[MemoryProjectionResult, MemoryProposal]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return memory_store.project_memory_proposal(
            self,
            proposal,
            items,
            confirmed_by_mp_user_id=confirmed_by_mp_user_id,
            resolved_at=resolved_at,
        )

    def load_pending_questions(self, profile_id: str) -> List[PendingQuestion]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.load_pending_questions(self, profile_id)

    def load_pending_question(
        self, profile_id: str, event_id: str
    ) -> Optional[PendingQuestion]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.load_pending_question(self, profile_id, event_id)

    def get_pending_question(
        self, profile_id: str, question_id: str
    ) -> Optional[PendingQuestion]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.get_pending_question(self, profile_id, question_id)

    def append_pending_question(
        self, question: PendingQuestion, *, limit: int = 500
    ) -> PendingQuestion:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.append_pending_question(self, question, limit=limit)

    def replace_pending_question(
        self, question: PendingQuestion, *, expected_status: str
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_store.replace_pending_question(self, question, expected_status=expected_status)

    def append_run(self, run: RecommendationRun) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.append_run(self, run)

    def load_run_history(self, profile_id: str) -> List[RecommendationRun]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.load_run_history(self, profile_id)

    def load_telegram_retry_session(self, token: str) -> TelegramRetrySession | None:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.load_telegram_retry_session(token)

    def save_telegram_retry_session(
        self, session: TelegramRetrySession, *, expected_status: str = "",
        expected_attempt: int | None = None,
    ) -> bool:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.save_telegram_retry_session(session, expected_status=expected_status, expected_attempt=expected_attempt)

    def save_telegram_session(self, session: TelegramSelectionSession) -> None:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.save_telegram_session(session)

    def load_telegram_session(self, token: str) -> Optional[TelegramSelectionSession]:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.load_telegram_session(token)

    @classmethod
    def _telegram_pending_session_key(cls, token: str) -> str:
        """返回单条 Telegram 待办会话的独立插件数据键。"""
        target = str(token or "").strip()
        if not target:
            raise ValueError("telegram pending token is required")
        return f"{cls.telegram_pending_session_prefix}:{quote(target, safe='')}"

    def _plugin_data_entries(self) -> List[Tuple[str, Any]]:
        """Delegate to the shared plugin data facility."""
        return self._data_store.data_entries()




    def save_telegram_pending_session(
        self, session: TelegramPendingSession
    ) -> None:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.save_telegram_pending_session(session)

    def load_telegram_pending_session(
        self, token: str
    ) -> Optional[TelegramPendingSession]:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.load_telegram_pending_session(token)

    def delete_telegram_pending_session(self, token: str) -> bool:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.delete_telegram_pending_session(token)

    def load_telegram_pending_sessions(
        self,
        profile_id: str,
        item_type: str,
        item_id: str,
        *,
        status: str = "open",
    ) -> List[TelegramPendingSession]:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.load_telegram_pending_sessions(profile_id, item_type, item_id, status=status)

    def load_all_telegram_pending_sessions(
        self, *, status: str = ""
    ) -> List[TelegramPendingSession]:
        """Delegate to the Telegram session store with the existing contract."""
        return self._telegram_store.load_all_telegram_pending_sessions(status=status)

    def annotate_run(
        self,
        profile_id: str,
        run_id: str,
        status: str,
        metrics: Dict[str, Any] = None,
        errors: List[str] = None,
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return board_store.annotate_run(self, profile_id, run_id, status, metrics, errors)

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
        with self._feedback_lock(profile_id):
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
        with self._board_archive_lock, self._feedback_lock(profile_id), self._telegram_retry_lock:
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

    def save_reset_confirmation(
        self, profile_id: str, value: Mapping[str, Any]
    ) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.save_reset_confirmation(self, profile_id, value)

    def load_reset_confirmation(self, profile_id: str) -> Optional[Dict[str, Any]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.load_reset_confirmation(self, profile_id)

    def delete_reset_confirmation(self, profile_id: str) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.delete_reset_confirmation(self, profile_id)

    def delete_profile(self, profile_id: str) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.delete_profile(self, profile_id)

    def delete_board(self, profile_id: str) -> None:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return profile_store.delete_board(self, profile_id)

    def _restore_raw(self, key: str, value: Any) -> None:
        """Delegate to the shared plugin data facility."""
        return self._data_store.restore_raw(key, value)

    def save_board_and_archive(
        self, board: RecommendationBoard, archive: ArchiveFeedback
    ) -> None:
        """原子替换同一用户的榜单和归档，失败时恢复两者。"""
        if board.profile_id != archive.profile_id:
            raise ValueError("board and archive profile_id mismatch")
        board_key = self._profile_key("recommendation_board", board.profile_id)
        archive_key = self._profile_key("archive", archive.profile_id)
        history_key = self._board_history_key(board.profile_id)
        with self._board_archive_lock, self._feedback_lock(board.profile_id):
            self._atomic_raw_update(
                updates={
                    board_key: board.to_dict(),
                    archive_key: archive.to_dict(),
                    history_key: self._board_history_after_save(board),
                },
                recovery_key=board_key,
                action="board_archive_write_failed",
            )

    def capture_board_archive_raw(self, profile_id: str) -> Dict[str, Any]:
        """捕获榜单和归档原始值，供复合反馈失败时逐字段恢复。"""
        board_key = self._profile_key("recommendation_board", profile_id)
        archive_key = self._profile_key("archive", profile_id)
        return {
            board_key: self._plugin.get_data(key=board_key),
            archive_key: self._plugin.get_data(key=archive_key),
        }

    def restore_board_archive_raw(
        self, profile_id: str, values: Mapping[str, Any]
    ) -> None:
        """原子恢复同一 profile 的榜单和归档原始状态。"""
        expected_keys = {
            self._profile_key("recommendation_board", profile_id),
            self._profile_key("archive", profile_id),
        }
        if set(values) != expected_keys:
            raise ValueError("board archive rollback snapshot is invalid")
        updates = {key: value for key, value in values.items() if value is not None}
        deletes = [key for key, value in values.items() if value is None]
        self._atomic_raw_update(
            updates=updates,
            delete_keys=deletes,
            recovery_key=self._profile_key("feedback_action", profile_id),
            action="feedback_action_board_rollback_failed",
        )

    def capture_feedback_action_raw(self, profile_id: str) -> Dict[str, Any]:
        """捕获反馈动作涉及的榜单、归档和结构化分析原始值。"""
        keys = (
            self._profile_key("recommendation_board", profile_id),
            self._profile_key("archive", profile_id),
            self._board_history_key(profile_id),
            self._learning_key("agent_analysis", profile_id),
        )
        return {key: self._plugin.get_data(key=key) for key in keys}

    def restore_feedback_action_raw(
        self, profile_id: str, values: Mapping[str, Any]
    ) -> None:
        """原子恢复反馈动作涉及的榜单、归档和结构化分析。"""
        expected_keys = {
            self._profile_key("recommendation_board", profile_id),
            self._profile_key("archive", profile_id),
            self._board_history_key(profile_id),
            self._learning_key("agent_analysis", profile_id),
        }
        if set(values) != expected_keys:
            raise ValueError("feedback action rollback snapshot is invalid")
        updates = {key: value for key, value in values.items() if value is not None}
        deletes = [key for key, value in values.items() if value is None]
        self._atomic_raw_update(
            updates=updates,
            delete_keys=deletes,
            recovery_key=self._profile_key("feedback_action", profile_id),
            action="feedback_action_rollback_failed",
        )

    def save_profile_and_board(
        self, profile: UserProfile, board: RecommendationBoard
    ) -> None:
        """原子替换同一用户的画像与榜单，失败时恢复两者。"""
        if profile.profile_id != board.profile_id:
            raise ValueError("profile and board profile_id mismatch")
        profile_key = self._profile_key("profile_snapshot", profile.profile_id)
        board_key = self._profile_key("recommendation_board", board.profile_id)
        history_key = self._board_history_key(board.profile_id)
        with self._board_archive_lock, self._feedback_lock(board.profile_id):
            self._atomic_raw_update(
                updates={
                    profile_key: profile.to_dict(),
                    board_key: board.to_dict(),
                    history_key: self._board_history_after_save(board),
                },
                recovery_key=board_key,
                action="profile_board_write_failed",
            )

    def clear_profile_and_board(self, profile_id: str) -> None:
        """原子删除当前用户画像和榜单，失败时恢复原始数据。"""
        profile_key = self._profile_key("profile_snapshot", profile_id)
        board_key = self._profile_key("recommendation_board", profile_id)
        old_profile = self._plugin.get_data(key=profile_key)
        old_board = self._plugin.get_data(key=board_key)
        try:
            self._plugin.del_data(key=profile_key)
            self._plugin.del_data(key=board_key)
        except Exception:
            self._restore_raw(profile_key, old_profile)
            self._restore_raw(board_key, old_board)
            raise
