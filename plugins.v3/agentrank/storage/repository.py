"""AgentRank 画像隔离、数据访问与子域仓储门面。"""

import threading
from contextlib import contextmanager
from typing import Any, Iterable, Iterator, List, Mapping, Optional, Tuple, Type, TypeVar
from urllib.parse import quote

from ..model.archive import ArchiveFeedback as ArchiveFeedback
from ..model.analysis import RecommendationAnalysis as RecommendationAnalysis
from ..model.board import RecommendationBoard as RecommendationBoard
from ..model.candidate import (
    Candidate as Candidate,
    backfill_media_identity_payload as backfill_media_identity_payload,
)
from ..model.candidate_snapshot import CandidateSnapshot as CandidateSnapshot
from ..model.conversation import (
    ConversationCommand as ConversationCommand,
    ConversationMessage as ConversationMessage,
    ConversationThread as ConversationThread,
)
from ..model.feedback import (
    BoardConsumption as BoardConsumption,
    FeedbackAppendResult as FeedbackAppendResult,
    FeedbackEvent as FeedbackEvent,
    FeedbackEventPointer as FeedbackEventPointer,
    FeedbackEventSegment as FeedbackEventSegment,
    FeedbackLedgerIndex as FeedbackLedgerIndex,
    ShortTermSignal as ShortTermSignal,
)
from ..model.feedback_queue import FeedbackQueueJob as FeedbackQueueJob
from ..model.feedback_decision import (
    MemoryProposal as MemoryProposal,
    PendingQuestion as PendingQuestion,
)
from ..model.feedback_understanding import (
    FeedbackUnderstandingRecord as FeedbackUnderstandingRecord,
)
from ..model.memory import (
    MemoryProjectionResult as MemoryProjectionResult,
    PreferenceMemory as PreferenceMemory,
    PreferenceMemoryItem as PreferenceMemoryItem,
)
from ..model.outcome import OutcomeAttribution as OutcomeAttribution
from ..model.profile import UserProfile as UserProfile
from ..model.profile_preferences import ProfilePreferences as ProfilePreferences
from ..model.playback import PlaybackSnapshot as PlaybackSnapshot
from ..model.policy import PolicySnapshot as PolicySnapshot
from ..model.run import (
    AdaptiveFingerprints as AdaptiveFingerprints,
    LearningHealth as LearningHealth,
    RecommendationRun as RecommendationRun,
)
from ..model.telegram_selection import TelegramSelectionSession
from ..model.telegram_pending import TelegramPendingSession
from ..model.telegram_retry import TelegramRetrySession
from .data import PluginDataStore
from .feedback_projection import FeedbackPolarityCache
from .locks import RepositoryLocks
from .telegram import TelegramSessionStore
from . import board_store
from . import candidate_store
from . import feedback_store
from . import memory_store
from . import conversation_store
from . import profile_store
from . import analysis_store
from .maintenance import RepositoryMaintenance


ModelType = TypeVar("ModelType")


class AgentRankRepository(RepositoryMaintenance):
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
        """释放内存投影，保留持久化数据的读取能力。"""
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
        """委托共享数据层处理插件数据。"""
        return self._data_store.record_recovery(key, action, detail)

    def _atomic_raw_update(
        self,
        *,
        updates: Mapping[str, Any] = None,
        delete_keys: Iterable[str] = (),
        recovery_key: str,
        action: str,
    ) -> None:
        """委托共享数据层处理插件数据。"""
        return self._data_store.atomic_update(updates=updates, delete_keys=delete_keys, recovery_key=recovery_key, action=action)

    def _load_model(
        self,
        key: str,
        model_type: Type[ModelType],
    ) -> Optional[ModelType]:
        """委托共享数据层处理插件数据。"""
        return self._data_store.load_model(key, model_type)

    def _load_scoped_model(
        self,
        key: str,
        model_type: Type[ModelType],
        profile_id: str,
    ) -> Optional[ModelType]:
        """委托共享数据层处理插件数据。"""
        return self._data_store.load_scoped_model(key, model_type, profile_id)

    def _restore_raw(self, key: str, value: Any) -> None:
        """委托共享数据层处理插件数据。"""
        return self._data_store.restore_raw(key, value)

    # 子域函数直接绑定到实例，统一使用本仓储的锁、缓存及可替换的方法。
    save_profile = profile_store.save_profile
    load_profile = profile_store.load_profile
    save_profile_preferences = profile_store.save_profile_preferences
    load_profile_preferences = profile_store.load_profile_preferences
    save_playback_snapshot = profile_store.save_playback_snapshot
    load_playback_snapshot = profile_store.load_playback_snapshot
    load_adaptive_fingerprints = profile_store.load_adaptive_fingerprints
    save_adaptive_fingerprints = profile_store.save_adaptive_fingerprints
    load_learning_health = profile_store.load_learning_health
    build_learning_health = profile_store.build_learning_health
    calculate_learning_health = profile_store.calculate_learning_health
    save_learning_health = profile_store.save_learning_health
    load_policy_snapshot = profile_store.load_policy_snapshot
    save_policy_snapshot = profile_store.save_policy_snapshot
    save_reset_confirmation = profile_store.save_reset_confirmation
    load_reset_confirmation = profile_store.load_reset_confirmation
    delete_reset_confirmation = profile_store.delete_reset_confirmation
    delete_profile = profile_store.delete_profile
    delete_board = profile_store.delete_board

    load_conversation_thread = conversation_store.load_conversation_thread
    load_conversation_records = conversation_store.load_conversation_records
    load_conversation_read_marker = conversation_store.load_conversation_read_marker
    save_conversation_read_marker = conversation_store.save_conversation_read_marker
    save_conversation_state = conversation_store.save_conversation_state
    prune_conversation_records = conversation_store.prune_conversation_records
    load_pending_questions = conversation_store.load_pending_questions
    load_pending_question = conversation_store.load_pending_question
    get_pending_question = conversation_store.get_pending_question
    append_pending_question = conversation_store.append_pending_question
    replace_pending_question = conversation_store.replace_pending_question

    load_outcome_attributions = board_store.load_outcome_attributions
    save_outcome_attributions = board_store.save_outcome_attributions
    _load_board_consumptions = board_store._load_board_consumptions
    load_board_consumptions = board_store.load_board_consumptions
    load_board_consumption = board_store.load_board_consumption
    save_board_consumption = board_store.save_board_consumption
    record_board_exposure = board_store.record_board_exposure
    record_board_detail_opened = board_store.record_board_detail_opened
    record_board_interaction = board_store.record_board_interaction
    save_board = board_store.save_board
    load_board = board_store.load_board
    _board_history_after_save = board_store._board_history_after_save
    load_board_history = board_store.load_board_history
    save_board_with_recommendation_analyses = board_store.save_board_with_recommendation_analyses
    append_run = board_store.append_run
    load_run_history = board_store.load_run_history
    annotate_run = board_store.annotate_run
    save_board_and_archive = board_store.save_board_and_archive
    capture_board_archive_raw = board_store.capture_board_archive_raw
    restore_board_archive_raw = board_store.restore_board_archive_raw
    capture_feedback_action_raw = board_store.capture_feedback_action_raw
    restore_feedback_action_raw = board_store.restore_feedback_action_raw
    save_profile_and_board = board_store.save_profile_and_board
    clear_profile_and_board = board_store.clear_profile_and_board

    _load_short_term_signals = feedback_store._load_short_term_signals
    load_short_term_signals = feedback_store.load_short_term_signals
    append_short_term_signal = feedback_store.append_short_term_signal
    _load_feedback_index = feedback_store._load_feedback_index
    _load_feedback_segment = feedback_store._load_feedback_segment
    _find_feedback_event = feedback_store._find_feedback_event
    _enforce_feedback_retention = feedback_store._enforce_feedback_retention
    append_feedback_event = feedback_store.append_feedback_event
    load_feedback_event = feedback_store.load_feedback_event
    load_feedback_events = feedback_store.load_feedback_events
    load_feedback_polarities = feedback_store.load_feedback_polarities
    prune_feedback_events = feedback_store.prune_feedback_events
    _load_feedback_queue_locked = feedback_store._load_feedback_queue_locked
    load_feedback_queue = feedback_store.load_feedback_queue
    _save_feedback_queue_locked = feedback_store._save_feedback_queue_locked
    enqueue_feedback_job = feedback_store.enqueue_feedback_job
    claim_next_feedback_job = feedback_store.claim_next_feedback_job
    replace_feedback_job = feedback_store.replace_feedback_job
    recover_feedback_queue = feedback_store.recover_feedback_queue
    prune_feedback_queue = feedback_store.prune_feedback_queue

    save_archive = memory_store.save_archive
    load_archive = memory_store.load_archive
    _load_preference_memory = memory_store._load_preference_memory
    load_preference_memory = memory_store.load_preference_memory
    project_preference_memory = memory_store.project_preference_memory
    load_memory_proposals = memory_store.load_memory_proposals
    load_memory_proposal = memory_store.load_memory_proposal
    get_memory_proposal = memory_store.get_memory_proposal
    append_memory_proposal = memory_store.append_memory_proposal
    replace_memory_proposal = memory_store.replace_memory_proposal
    project_memory_proposal = memory_store.project_memory_proposal

    _load_candidate_index = candidate_store._load_candidate_index
    _candidate_index_entries = candidate_store._candidate_index_entries
    candidate_snapshot_references = candidate_store.candidate_snapshot_references
    save_candidate_snapshot = candidate_store.save_candidate_snapshot
    load_candidate_snapshot_record = candidate_store.load_candidate_snapshot_record
    load_candidate_snapshot = candidate_store.load_candidate_snapshot
    prune_candidate_snapshots = candidate_store.prune_candidate_snapshots

    _retain_agent_analysis_items = analysis_store._retain_agent_analysis_items
    load_feedback_understandings = analysis_store.load_feedback_understandings
    load_recommendation_analyses = analysis_store.load_recommendation_analyses
    revise_recommendation_analysis = analysis_store.revise_recommendation_analysis
    load_feedback_understanding = analysis_store.load_feedback_understanding
    append_feedback_understanding = analysis_store.append_feedback_understanding

    def load_telegram_retry_session(self, token: str) -> TelegramRetrySession | None:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.load_telegram_retry_session(token)

    def save_telegram_retry_session(
        self, session: TelegramRetrySession, *, expected_status: str = "",
        expected_attempt: int | None = None,
    ) -> bool:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.save_telegram_retry_session(session, expected_status=expected_status, expected_attempt=expected_attempt)

    def save_telegram_session(self, session: TelegramSelectionSession) -> None:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.save_telegram_session(session)

    def load_telegram_session(self, token: str) -> Optional[TelegramSelectionSession]:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.load_telegram_session(token)

    @classmethod
    def _telegram_pending_session_key(cls, token: str) -> str:
        """返回单条 Telegram 待办会话的独立插件数据键。"""
        target = str(token or "").strip()
        if not target:
            raise ValueError("telegram pending token is required")
        return f"{cls.telegram_pending_session_prefix}:{quote(target, safe='')}"

    def _plugin_data_entries(self) -> List[Tuple[str, Any]]:
        """委托共享数据层处理插件数据。"""
        return self._data_store.data_entries()

    def save_telegram_pending_session(
        self, session: TelegramPendingSession
    ) -> None:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.save_telegram_pending_session(session)

    def load_telegram_pending_session(
        self, token: str
    ) -> Optional[TelegramPendingSession]:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.load_telegram_pending_session(token)

    def delete_telegram_pending_session(self, token: str) -> bool:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.delete_telegram_pending_session(token)

    def load_telegram_pending_sessions(
        self,
        profile_id: str,
        item_type: str,
        item_id: str,
        *,
        status: str = "open",
    ) -> List[TelegramPendingSession]:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.load_telegram_pending_sessions(profile_id, item_type, item_id, status=status)

    def load_all_telegram_pending_sessions(
        self, *, status: str = ""
    ) -> List[TelegramPendingSession]:
        """委托会话仓储处理 Telegram 数据。"""
        return self._telegram_store.load_all_telegram_pending_sessions(status=status)
