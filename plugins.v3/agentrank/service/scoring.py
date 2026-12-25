"""短期排序、证据贡献校验与确定性支持度评分。"""

import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..model.board import RecommendationItem
from ..model.config import WEIGHT_DEFAULTS as WEIGHT_DEFAULTS
from ..model.feedback import ShortTermSignal
from ..model.memory import PreferenceMemory
from ..model.playback import PlaybackSample as PlaybackSample, PlaybackSnapshot
from ..model.profile_preferences import ProfilePreferences
from ..model.policy import (
    POLICY_DELTA_LIMIT as POLICY_DELTA_LIMIT,
    POLICY_WEIGHT_NAMES as POLICY_WEIGHT_NAMES,
    PolicySnapshot,
)
from ..model.support import SUPPORT_UNIT_SCALE, SupportContribution, SupportScore
from .scoring_policy import (
    POLICY_ALGORITHM_VERSION as POLICY_ALGORITHM_VERSION,
    MIN_INDEPENDENT_PLAYBACK_EVIDENCE as MIN_INDEPENDENT_PLAYBACK_EVIDENCE,
    MEMORY_DELTA_SCALE as MEMORY_DELTA_SCALE,
    PLAYBACK_DELTA_SCALE as PLAYBACK_DELTA_SCALE,
    ABANDONMENT_DELTA_SCALE as ABANDONMENT_DELTA_SCALE,
    PolicyLearningService as PolicyLearningService,
    _PolicySignal as _PolicySignal,
)
from .scoring_signals import SupportSignals, _CandidateFact, _TrustedPreferenceSignal


# 短期行为只作为候选级软排序微调，不能压过完整的确定性支持度。
SHORT_TERM_RANKING_UNIT_SCALE = 1_200
SHORT_TERM_FIT_ADJUSTMENT_SCALE = 12
_SHORT_TERM_FEEDBACK_KINDS = frozenset({"like", "dislike"})

class ShortTermPreferenceRanker:
    """把近期行为投影为可衰减、有界且可复算的候选级排序信号。"""

    @staticmethod
    def _clamp(value: Any, minimum: float = -1.0, maximum: float = 1.0) -> float:
        """将短期强度限制在稳定的闭区间。"""
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return 0.0
        if not math.isfinite(number):
            return 0.0
        return max(minimum, min(maximum, number))

    @staticmethod
    def _signal_value(signal: Any, at: Any = None) -> float:
        """读取一条信号在指定时刻的衰减强度，损坏数据按零处理。"""
        try:
            if isinstance(signal, ShortTermSignal):
                return ShortTermPreferenceRanker._clamp(signal.decayed_strength(at))
            if isinstance(signal, Mapping):
                restored = ShortTermSignal.from_dict(signal)
                return ShortTermPreferenceRanker._clamp(restored.decayed_strength(at))
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return 0.0

    @classmethod
    def summarize(
        cls,
        signals: Iterable[Any],
        *,
        active_feedback_polarities: Mapping[str, str] = None,
        candidate_ids: Iterable[str] = None,
        at: Any = None,
    ) -> List[Dict[str, Any]]:
        """聚合近期信号并返回不含原始文本的候选级摘要。"""
        active = {
            str(candidate_id or "").strip(): str(polarity or "").strip().casefold()
            for candidate_id, polarity in dict(active_feedback_polarities or {}).items()
            if str(candidate_id or "").strip()
        }
        has_allowed = candidate_ids is not None
        allowed = (
            {
                str(candidate_id or "").strip()
                for candidate_id in (candidate_ids or ())
                if str(candidate_id or "").strip()
            }
            if has_allowed
            else set()
        )
        totals: Dict[str, float] = {}
        kinds: Dict[str, set[str]] = {}
        counts: Dict[str, int] = {}
        for raw_signal in signals or ():
            if isinstance(raw_signal, ShortTermSignal):
                signal = raw_signal
            elif isinstance(raw_signal, Mapping):
                try:
                    signal = ShortTermSignal.from_dict(raw_signal)
                except (TypeError, ValueError, KeyError):
                    continue
            else:
                continue
            candidate_id = str(signal.candidate_id or "").strip()
            kind = str(signal.kind or "").strip().casefold()
            if not candidate_id or kind == "rotation":
                continue
            # 赞踩是可被中立操作取消或反转的当前状态；旧信号不能继续生效。
            if kind in _SHORT_TERM_FEEDBACK_KINDS and candidate_id in active:
                if active[candidate_id] != kind:
                    continue
            strength = cls._signal_value(signal, at)
            if abs(strength) < 0.000001:
                continue
            # 先累计原始浮点值，最后一次性 clamp；否则 +1、+1、-1 与
            # +1、-1、+1 会因中途截断得到不同结果。
            totals[candidate_id] = totals.get(candidate_id, 0.0) + strength
            kinds.setdefault(candidate_id, set()).add(kind)
            counts[candidate_id] = counts.get(candidate_id, 0) + 1

        result: List[Dict[str, Any]] = []
        for candidate_id in sorted(totals):
            if has_allowed and candidate_id not in allowed:
                continue
            strength = round(cls._clamp(totals[candidate_id]), 6)
            if abs(strength) < 0.000001:
                continue
            result.append(
                {
                    "candidate_id": candidate_id,
                    "strength": strength,
                    "polarity": "negative" if strength < 0 else "positive",
                    "kinds": sorted(kinds.get(candidate_id, set())),
                    "signal_count": counts.get(candidate_id, 0),
                }
            )
        return result

    @classmethod
    def score_map(
        cls,
        signals: Iterable[Any],
        *,
        active_feedback_polarities: Mapping[str, str] = None,
        candidate_ids: Iterable[str] = None,
        at: Any = None,
    ) -> Dict[str, float]:
        """返回候选身份到当前短期软分的稳定映射。"""
        return {
            str(item["candidate_id"]): float(item["strength"])
            for item in cls.summarize(
                signals,
                active_feedback_polarities=active_feedback_polarities,
                candidate_ids=candidate_ids,
                at=at,
            )
        }

    @classmethod
    def adjustment_units(cls, value: Any) -> int:
        """把短期软分转换为不超过确定性支持度的小幅整数微调。"""
        return int(round(cls._clamp(value) * SHORT_TERM_RANKING_UNIT_SCALE))

    @classmethod
    def fit_adjustment(cls, value: Any) -> int:
        """把短期软分转换为初赛 0-100 契合度的有界微调。"""
        return int(round(cls._clamp(value) * SHORT_TERM_FIT_ADJUSTMENT_SCALE))


@dataclass(frozen=True)
class SupportScoringResult:
    """返回确定性支持度及未被受信数据支撑的声明位置。"""

    score: SupportScore
    verified_positive_count: int
    verified_counter_count: int
    verified_counter_claim_count: int
    unsupported_claims: Tuple[str, ...]


class DeterministicSupportScorer(SupportSignals):
    """用受信候选、确认偏好与独立播放证据重算支持度。"""

    def verified_evidence_options(
        self,
        candidate: Any,
        policy: PolicySnapshot,
        memory: PreferenceMemory,
        preferences: ProfilePreferences,
        playback: PlaybackSnapshot,
    ) -> Dict[str, List[Dict[str, str]]]:
        """为候选生成与确定性校验器同源且可直接提交的证据选项。"""
        if not isinstance(policy, PolicySnapshot):
            raise TypeError("policy must be PolicySnapshot")
        if not isinstance(memory, PreferenceMemory):
            raise TypeError("memory must be PreferenceMemory")
        if not isinstance(preferences, ProfilePreferences):
            raise TypeError("preferences must be ProfilePreferences")
        if not isinstance(playback, PlaybackSnapshot):
            raise TypeError("playback must be PlaybackSnapshot")
        profile_ids = {
            policy.profile_id,
            memory.profile_id,
            preferences.profile_id,
            playback.profile_id,
        }
        if len(profile_ids) != 1 or policy.memory_revision != memory.memory_revision:
            raise RuntimeError("support inputs do not share one current policy revision")

        facts = self._candidate_facts(candidate)
        signals = [
            *self._memory_signals(memory),
            *self._manual_signals(preferences),
            *self._playback_signals(playback),
        ]
        result: Dict[str, List[Dict[str, str]]] = {
            "positive_evidence_options": [],
            "counter_evidence_options": [],
        }
        for polarity, direction, output_key in (
            ("positive", "positive", "positive_evidence_options"),
            ("negative", "counter", "counter_evidence_options"),
        ):
            contributions = self._automatic_contributions(
                signals,
                facts,
                policy,
                polarity=polarity,
                direction=direction,
            )
            contributions.sort(
                key=lambda item: (
                    -item.contribution_units,
                    -item.certainty_units,
                    item.dimension,
                    item.user_refs,
                    item.candidate_ref,
                    item.user_value.casefold(),
                    item.candidate_value.casefold(),
                )
            )
            seen = set()
            for contribution in contributions:
                option = self._public_evidence_option(contribution)
                if option is None:
                    continue
                identity = (
                    option["dimension"],
                    option["user_value"],
                    option["candidate_value"],
                )
                if identity in seen:
                    continue
                seen.add(identity)
                result[output_key].append(option)
                if len(result[output_key]) >= 8:
                    break
        return result

    @staticmethod
    def _units(value: float) -> int:
        """把零到一数值转换为可重放整数单位。"""
        return max(
            0,
            min(
                SUPPORT_UNIT_SCALE,
                int(float(value) * SUPPORT_UNIT_SCALE + 0.5),
            ),
        )

    @classmethod
    def _contribution(
        cls,
        policy: PolicySnapshot,
        direction: str,
        dimension: str,
        signal: _TrustedPreferenceSignal,
        fact: _CandidateFact,
    ) -> Optional[SupportContribution]:
        """根据已验证信号和候选事实生成整数贡献。"""
        weight_units = cls._units(policy.effective_weights[dimension])
        certainty_units = cls._units(signal.certainty)
        contribution_units = (
            weight_units * certainty_units + SUPPORT_UNIT_SCALE // 2
        ) // SUPPORT_UNIT_SCALE
        if contribution_units <= 0:
            return None
        return SupportContribution(
            dimension=dimension,
            direction=direction,
            user_value=signal.value,
            candidate_value=fact.value,
            user_refs=signal.refs,
            candidate_ref=fact.ref,
            weight_units=weight_units,
            certainty_units=certainty_units,
            contribution_units=contribution_units,
        )

    @classmethod
    def _resolve_claim(
        cls,
        claim: Any,
        direction: str,
        signals: Sequence[_TrustedPreferenceSignal],
        facts: Sequence[_CandidateFact],
        policy: PolicySnapshot,
    ) -> Optional[SupportContribution]:
        """把一项 Agent 声明约束到真实用户信号与候选事实。"""
        dimension = cls._claim_dimension(claim)
        user_value = cls._claim_field(claim, "user_value")
        candidate_value = cls._claim_field(claim, "candidate_value")
        if not dimension or not user_value or not candidate_value:
            return None
        expected_polarity = "positive" if direction == "positive" else "negative"
        matched_signals = [
            signal
            for signal in signals
            if signal.polarity == expected_polarity
            and signal.dimension in {"", dimension}
            and cls._value_matches(user_value, signal.value)
        ]
        matched_facts = [
            fact
            for fact in facts
            if fact.dimension == dimension
            and cls._value_matches(candidate_value, fact.value)
        ]
        pairs = [
            (signal, fact)
            for signal in matched_signals
            for fact in matched_facts
            if cls._values_compatible(dimension, signal.value, fact.value)
        ]
        if not pairs:
            return None
        signal, fact = sorted(
            pairs,
            key=lambda pair: (
                -pair[0].certainty,
                pair[0].refs,
                pair[1].ref,
                pair[0].value.casefold(),
            ),
        )[0]
        return cls._contribution(policy, direction, dimension, signal, fact)

    @classmethod
    def _automatic_contributions(
        cls,
        signals: Sequence[_TrustedPreferenceSignal],
        facts: Sequence[_CandidateFact],
        policy: PolicySnapshot,
        *,
        polarity: str,
        direction: str,
    ) -> List[SupportContribution]:
        """按用户信号和候选事实自动生成每个维度的可验证贡献。"""
        result = []
        for signal in signals:
            if signal.polarity != polarity:
                continue
            dimensions = sorted(
                {
                    fact.dimension
                    for fact in facts
                    if not signal.dimension or signal.dimension == fact.dimension
                }
            )
            for dimension in dimensions:
                matched_facts = [
                    fact
                    for fact in facts
                    if fact.dimension == dimension
                    and cls._values_compatible(
                        dimension,
                        signal.value,
                        fact.value,
                    )
                ]
                if not matched_facts:
                    continue
                fact = sorted(
                    matched_facts,
                    key=lambda item: (item.ref, item.value.casefold()),
                )[0]
                contribution = cls._contribution(
                    policy,
                    direction,
                    dimension,
                    signal,
                    fact,
                )
                if contribution is not None:
                    result.append(contribution)
        return result

    @staticmethod
    def _strongest_per_dimension(
        contributions: Iterable[SupportContribution],
    ) -> List[SupportContribution]:
        """每个方向和权重维度只保留最强且确定性破局的贡献。"""
        selected: Dict[Tuple[str, str], SupportContribution] = {}
        for item in contributions or ():
            key = (item.direction, item.dimension)
            current = selected.get(key)
            if current is None or (
                item.contribution_units,
                item.certainty_units,
                tuple(item.user_refs),
                item.candidate_ref,
                item.user_value.casefold(),
                item.candidate_value.casefold(),
            ) > (
                current.contribution_units,
                current.certainty_units,
                tuple(current.user_refs),
                current.candidate_ref,
                current.user_value.casefold(),
                current.candidate_value.casefold(),
            ):
                selected[key] = item
        return [selected[key] for key in sorted(selected)]

    def score_candidate(
        self,
        candidate: Any,
        policy: PolicySnapshot,
        positive_claims: Sequence[Any],
        counter_claims: Sequence[Any],
        memory: PreferenceMemory,
        preferences: ProfilePreferences,
        playback: PlaybackSnapshot,
    ) -> SupportScoringResult:
        """验证 Agent 证据声明并返回零误差可重算的候选支持度。"""
        if not isinstance(policy, PolicySnapshot):
            raise TypeError("policy must be PolicySnapshot")
        if not isinstance(memory, PreferenceMemory):
            raise TypeError("memory must be PreferenceMemory")
        if not isinstance(preferences, ProfilePreferences):
            raise TypeError("preferences must be ProfilePreferences")
        if not isinstance(playback, PlaybackSnapshot):
            raise TypeError("playback must be PlaybackSnapshot")
        profile_ids = {
            policy.profile_id,
            memory.profile_id,
            preferences.profile_id,
            playback.profile_id,
        }
        if len(profile_ids) != 1 or policy.memory_revision != memory.memory_revision:
            raise RuntimeError("support inputs do not share one current policy revision")
        facts = self._candidate_facts(candidate)
        signals = [
            *self._memory_signals(memory),
            *self._manual_signals(preferences),
            *self._playback_signals(playback),
        ]
        claimed_contributions: Dict[str, List[SupportContribution]] = {
            "positive": [],
            "counter": [],
        }
        unsupported: List[str] = []
        for direction, claims in (
            ("positive", positive_claims),
            ("counter", counter_claims),
        ):
            for index, claim in enumerate(claims or ()):
                contribution = self._resolve_claim(
                    claim,
                    direction,
                    signals,
                    facts,
                    policy,
                )
                if contribution is None:
                    unsupported.append(
                        f"{direction}:{index}:{self._claim_dimension(claim) or 'invalid'}"
                    )
                    continue
                claimed_contributions[direction].append(contribution)
        contributions = [
            *claimed_contributions["positive"],
            *claimed_contributions["counter"],
            *self._automatic_contributions(
                signals,
                facts,
                policy,
                polarity="positive",
                direction="positive",
            ),
            *self._automatic_contributions(
                signals,
                facts,
                policy,
                polarity="negative",
                direction="counter",
            ),
        ]
        contributions = self._strongest_per_dimension(contributions)
        verified_positive_claims = {
            item.identity for item in claimed_contributions["positive"]
        }
        score = SupportScore.from_contributions(
            policy.policy_version,
            contributions,
        )
        return SupportScoringResult(
            score=score,
            verified_positive_count=len(verified_positive_claims),
            verified_counter_count=sum(
                item.direction == "counter" for item in score.contributions
            ),
            verified_counter_claim_count=len(
                {
                    item.identity
                    for item in claimed_contributions["counter"]
                }
            ),
            unsupported_claims=tuple(unsupported),
        )


class StableRecommendationRanker:
    """按确定性净分和固定破同分规则生成最终榜单顺序。"""

    @staticmethod
    def rank(
        items: Sequence[RecommendationItem],
        candidates: Sequence[Any],
        agent_order: Mapping[str, int] = None,
        *,
        short_term_scores: Mapping[str, Any] = None,
    ) -> List[RecommendationItem]:
        """依次使用净分、短期微调、Agent 顺序和冻结顺序稳定排序。"""
        values = list(items or ())
        if not values:
            return []
        if any(item.support is None for item in values):
            raise RuntimeError("deterministic ranking requires support for every item")
        policy_versions = {item.support.policy_version for item in values}
        if len(policy_versions) != 1:
            raise RuntimeError("deterministic ranking requires one policy version")
        candidate_order = {
            str(getattr(candidate, "candidate_id", "") or ""): index
            for index, candidate in enumerate(candidates or ())
        }
        trusted_agent_order = {
            str(candidate_id): int(index)
            for candidate_id, index in dict(agent_order or {}).items()
        }
        missing_agent_order = len(trusted_agent_order) + len(values) + 1
        missing_candidate_order = len(candidate_order) + len(values) + 1
        short_term_adjustments = {
            str(candidate_id): ShortTermPreferenceRanker.adjustment_units(value)
            for candidate_id, value in dict(short_term_scores or {}).items()
            if str(candidate_id or "").strip()
        }
        ranked = sorted(
            values,
            key=lambda item: (
                -(
                    item.support.net_units
                    + short_term_adjustments.get(item.candidate_id, 0)
                ),
                trusted_agent_order.get(item.candidate_id, missing_agent_order),
                candidate_order.get(item.candidate_id, missing_candidate_order),
                item.candidate_id,
            ),
        )
        for index, item in enumerate(ranked, start=1):
            item.rank = index
        return ranked
