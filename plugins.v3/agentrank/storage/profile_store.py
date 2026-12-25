"""profile_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

from typing import Any, Dict, List, Mapping, Optional
from ..model.feedback import BoardConsumption
from ..model.feedback_decision import PendingQuestion
from ..model.memory import PreferenceMemory
from ..model.outcome import OutcomeAttribution
from ..model.profile import UserProfile
from ..model.profile_preferences import ProfilePreferences
from ..model.playback import PlaybackSnapshot
from ..model.policy import PolicySnapshot
from ..model.run import AdaptiveFingerprints, LearningHealth


def save_profile(self, profile: UserProfile) -> None:
    """保存当前用户画像快照。"""
    self._plugin.save_data(
        key=self._profile_key("profile_snapshot", profile.profile_id),
        value=profile.to_dict(),
    )

def load_profile(self, profile_id: str) -> Optional[UserProfile]:
    """读取当前用户画像；损坏或不存在时返回空。"""
    return self._load_scoped_model(
        self._profile_key("profile_snapshot", profile_id), UserProfile, profile_id
    )

def save_profile_preferences(self, preferences: ProfilePreferences) -> None:
    """保存当前用户人工画像标签偏好。"""
    self._plugin.save_data(
        key=self._profile_key("profile_preferences", preferences.profile_id),
        value=preferences.to_dict(),
    )

def load_profile_preferences(self, profile_id: str) -> ProfilePreferences:
    """读取人工画像标签偏好；不存在或损坏时返回空偏好。"""
    preferences = self._load_scoped_model(
        self._profile_key("profile_preferences", profile_id),
        ProfilePreferences,
        profile_id,
    )
    return preferences or ProfilePreferences(profile_id=profile_id)

def save_playback_snapshot(self, snapshot: PlaybackSnapshot) -> None:
    """保存按用户隔离的播放画像快照。"""
    self._plugin.save_data(
        key=self._profile_key(self.playback_snapshot_prefix, snapshot.profile_id),
        value=snapshot.to_dict(),
    )

def load_playback_snapshot(self, profile_id: str) -> Optional[PlaybackSnapshot]:
    """读取播放画像快照；损坏或不存在时返回空。"""
    return self._load_scoped_model(
        self._profile_key(self.playback_snapshot_prefix, profile_id),
        PlaybackSnapshot,
        profile_id,
    )

def load_adaptive_fingerprints(
    self, profile_id: str
) -> Optional[AdaptiveFingerprints]:
    """读取当前 profile 最近一次生成门控指纹。"""
    return self._load_scoped_model(
        self._learning_key("adaptive_fingerprints", profile_id),
        AdaptiveFingerprints,
        profile_id,
    )

def save_adaptive_fingerprints(
    self, fingerprints: AdaptiveFingerprints
) -> AdaptiveFingerprints:
    """保存来源、偏好和榜单消费三类门控指纹。"""
    if not isinstance(fingerprints, AdaptiveFingerprints):
        raise TypeError("fingerprints must be AdaptiveFingerprints")
    self._plugin.save_data(
        key=self._learning_key("adaptive_fingerprints", fingerprints.profile_id),
        value=fingerprints.to_dict(),
    )
    return fingerprints

def load_learning_health(self, profile_id: str) -> Optional[LearningHealth]:
    """读取最近一次持久化的学习健康度摘要。"""
    return self._load_scoped_model(
        self._learning_key("learning_health", profile_id),
        LearningHealth,
        profile_id,
    )

def build_learning_health(self, profile_id: str) -> LearningHealth:
    """重新计算并保存健康摘要，保留业务事件的持久化入口。"""
    return self.save_learning_health(self.calculate_learning_health(profile_id))

def calculate_learning_health(
    self,
    profile_id: str,
    *,
    memory: Optional[PreferenceMemory] = None,
    questions: Optional[List[PendingQuestion]] = None,
    consumptions: Optional[List[BoardConsumption]] = None,
    attributions: Optional[List[OutcomeAttribution]] = None,
) -> LearningHealth:
    """只计算健康摘要，可复用同次查询已读取的数据，不持有跨请求缓存。"""
    target = str(profile_id or "").strip()
    signals = self.load_short_term_signals(target)
    if consumptions is None:
        consumptions = self.load_board_consumptions(target)
    if memory is None:
        memory = self.load_preference_memory(target)
    proposals = self.load_memory_proposals(target)
    if questions is None:
        questions = self.load_pending_questions(target)
    understandings = self.load_feedback_understandings(target)
    if attributions is None:
        attributions = self.load_outcome_attributions(target)
    stage_counts: Dict[str, int] = {}
    for record in attributions:
        stage = str(record.state or "").strip()
        if stage:
            stage_counts[stage] = stage_counts.get(stage, 0) + 1
    effective = [item for item in signals if item.kind != "rotation"]
    last_effective = max(
        (item.observed_at for item in effective if item.observed_at),
        default="",
    )
    pending_count = sum(
        str(item.status or "") in {"pending", "open", "awaiting_confirmation"}
        for item in [*proposals, *questions]
    )
    attention_required = bool(effective and not understandings)
    attention_reason = (
        "近期有效反馈尚未形成可回读的理解记录" if attention_required else ""
    )
    if not stage_counts:
        coverage = "none"
    elif any(
        stage_counts.get(stage, 0) == 0
        for stage in ("subscription_observed", "playback_observed")
    ):
        coverage = "partial"
    else:
        coverage = "complete"
    return LearningHealth(
        profile_id=target,
        short_term_signal_count=len(signals),
        confirmed_memory_count=len(memory.active_items()),
        pending_count=pending_count,
        processed_count=len(understandings),
        exposure_count=sum(item.exposure_count for item in consumptions),
        effective_feedback_count=len(effective),
        last_effective_feedback_at=last_effective,
        attribution_stage_counts=stage_counts,
        attribution_coverage=coverage,
        attention_required=attention_required,
        attention_reason=attention_reason,
        legacy_baseline=not signals and not consumptions,
    )

def save_learning_health(self, health: LearningHealth) -> LearningHealth:
    """保存可公开投影的学习健康度摘要。"""
    if not isinstance(health, LearningHealth):
        raise TypeError("health must be LearningHealth")
    self._plugin.save_data(
        key=self._learning_key("learning_health", health.profile_id),
        value=health.to_dict(),
    )
    return health

def load_policy_snapshot(self, profile_id: str) -> Optional[PolicySnapshot]:
    """读取当前 profile 最近一次经过校验的版本化策略快照。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    with self._feedback_lock(target):
        return self._load_scoped_model(
            self._learning_key("policy_snapshot", target),
            PolicySnapshot,
            target,
        )

def save_policy_snapshot(
    self,
    snapshot: PolicySnapshot,
    *,
    expected_memory_revision: int,
) -> Optional[PolicySnapshot]:
    """仅在确认记忆 revision 未变化时原子替换策略快照。"""
    if not isinstance(snapshot, PolicySnapshot):
        raise TypeError("snapshot must be PolicySnapshot")
    target = snapshot.profile_id
    with self._feedback_lock(target):
        memory = self._load_preference_memory(target, strict=True)
        if memory.memory_revision != int(expected_memory_revision):
            return None
        if snapshot.memory_revision != memory.memory_revision:
            raise ValueError("policy snapshot memory_revision mismatch")
        key = self._learning_key("policy_snapshot", target)
        existing_raw = self._plugin.get_data(key=key)
        if existing_raw is not None:
            try:
                existing = PolicySnapshot.from_dict(existing_raw)
                if existing.profile_id != target:
                    raise ValueError("policy snapshot profile_id mismatch")
            except (TypeError, ValueError, KeyError) as error:
                self._record_recovery(
                    key, "replaced_corrupt_policy_snapshot", str(error)
                )
                existing = None
            if (
                existing is not None
                and existing.policy_version == snapshot.policy_version
            ):
                return existing
        self._atomic_raw_update(
            updates={key: snapshot.to_dict()},
            recovery_key=key,
            action="policy_snapshot_write_failed",
        )
        stored = self._load_scoped_model(key, PolicySnapshot, target)
        if stored != snapshot:
            raise ValueError("policy snapshot readback mismatch")
        return stored

def save_reset_confirmation(
    self, profile_id: str, value: Mapping[str, Any]
) -> None:
    """保存不含明文令牌的彻底重置确认记录。"""
    record = dict(value or {})
    required = {"token_hash", "requester_id", "issued_at", "expires_at"}
    if not required.issubset(record) or any(not str(record[key]) for key in required):
        raise ValueError("reset confirmation record is incomplete")
    if "token" in record or "authorization" in record or "cookie" in record:
        raise ValueError("reset confirmation record contains plaintext secrets")
    key = self._confirmation_key(profile_id)
    with self._feedback_lock(profile_id):
        self._atomic_raw_update(
            updates={key: record},
            recovery_key=key,
            action="reset_confirmation_write_failed",
        )

def load_reset_confirmation(self, profile_id: str) -> Optional[Dict[str, Any]]:
    """读取彻底重置确认记录；无效载荷按不存在处理。"""
    value = self._plugin.get_data(key=self._confirmation_key(profile_id))
    if not isinstance(value, Mapping):
        return None
    required = {"token_hash", "requester_id", "issued_at", "expires_at"}
    if not required.issubset(value):
        return None
    return {str(key): item for key, item in value.items()}

def delete_reset_confirmation(self, profile_id: str) -> None:
    """删除一次性确认记录。"""
    self._plugin.del_data(key=self._confirmation_key(profile_id))

def delete_profile(self, profile_id: str) -> None:
    """删除当前用户画像，不触碰其他用户或 MoviePilot 订阅。"""
    self._plugin.del_data(key=self._profile_key("profile_snapshot", profile_id))

def delete_board(self, profile_id: str) -> None:
    """删除当前用户榜单，不触碰归档和运行历史。"""
    self._plugin.del_data(key=self._profile_key("recommendation_board", profile_id))
