"""Agent 输出严格解析与确定性推荐校验。"""

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from ..model.board import RecommendationItem
from ..model.candidate import Candidate, normalize_library_state
from ..model.constants import RANKING_OUTPUT_LIMIT, RECOMMENDATION_LIMIT
from ..model.retrieval import (
    ISO_639_1_CODES,
    MEDIA_TYPES,
    SORT_OPTIONS,
    TMDB_GENRE_IDS,
    RetrievalFilters,
)
from .scoring import DeterministicSupportScorer, StableRecommendationRanker


# 兼容既有导入入口；值类型保持与叶子模块同一对象身份。
from .validation_common import (
    compact_profile_text,
    is_process_or_generic_reason,
    has_unbalanced_copy_pairs,
    is_complete_recommendation_copy,
    AgentOutputError,
    ParsedProfile,
    ParsedProfilePlan,
    ParsedEvidenceClaim,
    ParsedRecommendation,
    ParsedRankingOutput,
    DroppedRecommendation,
    RecommendationValidationResult,
    _StrictOutputParser,
    fallback_summary,
    fallback_reason,
    FILLER_END_PATTERN,
    AMBIGUOUS_WATCH_COUNT_PATTERN,
    EXPLICIT_PLAYBACK_TITLE_PATTERN,
    PLAYBACK_EXAMPLE_PATTERN,
    PERSON_HISTORY_PATTERN,
    USER_HISTORY_CUE_PATTERN,
    CANDIDATE_ROLE_CLAIM_PATTERN,
    PLAYBACK_CLAIM_SPLIT_PATTERN,
    CLAIM_DIGIT_ALIASES,
    CLAIM_NOISE_TERMS,
    CLAIM_CONNECTOR_TERMS,
    PLAYBACK_GENERIC_MARKER_PATTERN,
    PLAYBACK_DISPLAY_NOISE_TERMS,
    GENERIC_PLAYBACK_QUANTITY_TERMS,
    GENERIC_PLAYBACK_NOUN_TERMS,
    GENERIC_PLAYBACK_CATEGORY_TERMS,
    VAGUE_REASON_PHRASES,
    PROCESS_REASON_PHRASES,
    GENERIC_REASON_PATTERN,
    REGION_LABELS,
    RECOMMENDATION_COPY_LIMIT,
    INCOMPLETE_COPY_ENDINGS,
    COPY_PAIR_MARKS,
    COPY_TERMINAL_MARKS,
    INCOMPLETE_COPY_SUFFIXES,
    INCOMPLETE_LATIN_END_PATTERN,
    COPY_REWRITE_REASON_CODES,
    ParsedProfileOutput,
)


from .validation_profile import ProfileOutputParser, RankingOutputParser
from . import validation_evidence


class RecommendationValidator:
    """依据冻结候选、订阅和归档集合执行确定性安全校验。"""

    def __init__(self, support_scorer: Any = None) -> None:
        """注入确定性支持度评分器。"""
        self._support_scorer = support_scorer or DeterministicSupportScorer()
        self._ranker = StableRecommendationRanker()

    @staticmethod
    def _match_tags(tags: Sequence[str]) -> List[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._match_tags(tags)

    @staticmethod
    def _supported_tag(tag: str, evidence: Sequence[str]) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._supported_tag(tag, evidence)

    @staticmethod
    def _mentioned_in_reason(label: str, reason: str) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._mentioned_in_reason(label, reason)

    def _preference_label_in_reason(self, value: str, reason: str) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._preference_label_in_reason(self, value, reason)

    @staticmethod
    def _evidence_label(value: str) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._evidence_label(value)

    def _evidence_tags(
        self,
        tags: Sequence[str],
        reason: str,
        candidate: Candidate,
        preference_evidence: Sequence[str],
    ) -> List[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._evidence_tags(self, tags, reason, candidate, preference_evidence)

    @staticmethod
    def _evidence_claim_key(claim: Any) -> Tuple[str, str, str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._evidence_claim_key(claim)

    @classmethod
    def _verified_evidence_tags(
        cls,
        claims: Sequence[Any],
    ) -> List[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._verified_evidence_tags(cls, claims)

    @staticmethod
    def _playback_field(value: Any, name: str) -> Any:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._playback_field(value, name)

    @staticmethod
    def _claim_text(value: Any) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._claim_text(value)

    @classmethod
    def _claim_alias_text(cls, value: Any) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._claim_alias_text(cls, value)

    @staticmethod
    def _is_subsequence(needle: str, haystack: str) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._is_subsequence(needle, haystack)

    @classmethod
    def _playback_claim_parts(cls, value: Any) -> List[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._playback_claim_parts(cls, value)

    @classmethod
    def _claim_person_text(cls, value: Any) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._claim_person_text(cls, value)

    @classmethod
    def _playback_evidence(cls, samples: Iterable[Any]) -> tuple[Set[str], str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._playback_evidence(cls, samples)

    @classmethod
    def _generic_playback_claim_supported(
        cls, value: Any, searchable: str
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._generic_playback_claim_supported(cls, value, searchable)

    @classmethod
    def _generic_playback_claim_shape(cls, value: Any) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._generic_playback_claim_shape(cls, value)

    @classmethod
    def _display_noise_only(cls, value: Any) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._display_noise_only(cls, value)

    @classmethod
    def _single_title_alias_match(cls, value: Any, titles: Set[str]) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._single_title_alias_match(cls, value, titles)

    @classmethod
    def _explicit_title_sequence_supported(
        cls, value: Any, titles: Set[str]
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._explicit_title_sequence_supported(cls, value, titles)

    @classmethod
    def _title_claim_supported(
        cls, value: str, titles: Set[str], searchable: str = ""
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._title_claim_supported(cls, value, titles, searchable)

    @classmethod
    def _playback_claim_supported(
        cls, value: Any, titles: Set[str], searchable: str = ""
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._playback_claim_supported(cls, value, titles, searchable)

    @classmethod
    def _role_claim_supported(
        cls, value: Any, known_people: Iterable[Any]
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._role_claim_supported(cls, value, known_people)

    @classmethod
    def _unsupported_candidate_claim(
        cls, reason: str, candidate: Candidate
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._unsupported_candidate_claim(cls, reason, candidate)

    @classmethod
    def _unsupported_playback_claim(
        cls, reason: str, playback_samples: Iterable[Any]
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return validation_evidence._unsupported_playback_claim(cls, reason, playback_samples)

    @classmethod
    def _fallback_tags(
        cls,
        candidate: Candidate,
        _preference_evidence: Sequence[str],
    ) -> List[str]:
        """只从候选结构化事实中提取保底条目的可回溯短标签。"""
        media_type_label = {
            "movie": "电影",
            "tv": "剧集",
            "anime": "动画",
        }.get(str(candidate.media_type or "").casefold(), "影视")
        facts = [
            *candidate.genres,
            *candidate.regions,
            *candidate.actors,
            *candidate.directors,
            media_type_label,
            candidate.title,
        ]
        return cls._match_tags(facts)[:2]

    def build_fallback_items(
        self,
        candidates: Sequence[Candidate],
        accepted: Sequence[RecommendationItem],
        blocked_candidate_ids: Iterable[str] = (),
        preference_evidence: Sequence[str] = (),
        limit: int = RECOMMENDATION_LIMIT,
        policy_snapshot: Any = None,
        confirmed_memory: Any = None,
        profile_preferences: Any = None,
        playback_snapshot: Any = None,
        scoring_errors: Optional[List[str]] = None,
    ) -> List[RecommendationItem]:
        """用同一策略评分并构建不重复、不编造经历的安全补位。"""
        target_limit = max(1, min(int(limit), RECOMMENDATION_LIMIT))
        remaining_slots = max(0, target_limit - len(accepted or ()))
        if remaining_slots <= 0:
            return []
        errors = scoring_errors if scoring_errors is not None else []
        if any(
            value is None
            for value in (
                policy_snapshot,
                confirmed_memory,
                profile_preferences,
                playback_snapshot,
            )
        ):
            errors.append("support_context_unavailable")
            return []
        accepted_ids = {item.candidate_id for item in accepted or ()}
        blocked_ids = {
            str(candidate_id or "").strip()
            for candidate_id in blocked_candidate_ids or ()
            if str(candidate_id or "").strip()
        }
        result: List[RecommendationItem] = []
        for candidate in candidates or ():
            if (
                candidate.candidate_id in accepted_ids
                or candidate.candidate_id in blocked_ids
            ):
                continue
            accepted_ids.add(candidate.candidate_id)
            tags = self._fallback_tags(candidate, preference_evidence)
            reason = fallback_reason(tags)
            try:
                scoring = self._support_scorer.score_candidate(
                    candidate,
                    policy_snapshot,
                    (),
                    (),
                    confirmed_memory,
                    profile_preferences,
                    playback_snapshot,
                )
            except Exception:
                errors.append(f"{candidate.candidate_id}:support_scoring_failed")
                continue
            if scoring.verified_counter_count > 0:
                continue
            result.append(
                RecommendationItem(
                    candidate_id=candidate.candidate_id,
                    rank=1,
                    summary=fallback_summary(candidate),
                    reason=reason,
                    confidence=scoring.score.percentage,
                    support=scoring.score,
                    selection_source="safe_fallback",
                    title=candidate.title,
                    original_title=candidate.original_title,
                    names=list(candidate.names),
                    media_type=candidate.media_type,
                    year=candidate.year,
                    media_source=candidate.media_source,
                    media_id=candidate.media_id,
                    source_ids=dict(candidate.source_ids),
                    sources=list(candidate.sources),
                    poster_path=candidate.poster_path,
                    backdrop_path=candidate.backdrop_path,
                    match_tags=tags,
                    in_library=normalize_library_state(candidate.metadata.get("in_library")),
                    subscribed=bool(candidate.metadata.get("subscribed")),
                    watch_status=str(
                        candidate.metadata.get("watch_status") or "unwatched"
                    ),
                )
            )
        ranked = self._ranker.rank(result, candidates, agent_order={})
        return ranked[:remaining_slots]

    def validate(
        self,
        parsed: ParsedRankingOutput,
        candidates: Sequence[Candidate],
        archived_candidate_ids: Set[str],
        subscribed_candidate_ids: Set[str],
        preference_evidence: Sequence[str] = (),
        playback_samples: Iterable[Any] = (),
        disliked_candidate_ids: Set[str] = None,
        policy_snapshot: Any = None,
        confirmed_memory: Any = None,
        profile_preferences: Any = None,
        playback_snapshot: Any = None,
        agent_fit_scores: Optional[Mapping[str, int]] = None,
    ) -> RecommendationValidationResult:
        """按 Agent 原顺序校验并保留决赛最终评分，最终排序由编排器完成。"""
        candidate_map: Dict[str, Candidate] = {
            candidate.candidate_id: candidate for candidate in candidates
        }
        normalized_fit_scores: Dict[str, int] = {}
        for raw_candidate_id, raw_score in dict(agent_fit_scores or {}).items():
            if isinstance(raw_score, bool):
                continue
            try:
                score = int(raw_score)
            except (TypeError, ValueError):
                continue
            candidate_id = str(raw_candidate_id or "").strip()
            if candidate_id and 0 <= score <= 100:
                normalized_fit_scores[candidate_id] = score
        archived = set(archived_candidate_ids or set())
        # 已订阅但未观看的候选仍可推荐；订阅服务在动作执行时做幂等复核。
        subscribed = set(subscribed_candidate_ids or set())
        disliked = set(disliked_candidate_ids or set())
        seen: Set[str] = set()
        result = RecommendationValidationResult()
        for index, recommendation in enumerate(parsed.recommendations):
            candidate_id = recommendation.candidate_id
            candidate = candidate_map.get(candidate_id)
            if candidate is None:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "unknown_candidate", index)
                )
                continue
            if candidate_id in seen:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "duplicate_candidate", index)
                )
                continue
            seen.add(candidate_id)
            if candidate_id in disliked:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "disliked_candidate", index)
                )
                continue
            if candidate_id in archived:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "archived_candidate", index)
                )
                continue
            deterministic_support = policy_snapshot is not None
            if deterministic_support and recommendation.confidence is not None:
                result.dropped.append(
                    DroppedRecommendation(
                        candidate_id, "legacy_evidence_schema", index
                    )
                )
                continue
            if not deterministic_support and (
                recommendation.confidence is None
                or not 0 <= recommendation.confidence <= 100
            ):
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "invalid_confidence", index)
                )
                continue
            summary = " ".join(str(recommendation.summary or "").split()).strip()
            reason = " ".join(str(recommendation.reason or "").split()).strip()
            if not summary:
                summary = fallback_summary(candidate)
            if len(summary) > RECOMMENDATION_COPY_LIMIT:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "summary_too_long", index)
                )
                continue
            if len(reason) > RECOMMENDATION_COPY_LIMIT:
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "reason_too_long", index)
                )
                continue
            match_tags = (
                []
                if deterministic_support
                else self._evidence_tags(
                    recommendation.match_tags,
                    reason,
                    candidate,
                    preference_evidence,
                )
            )
            unsupported_playback_claim = self._unsupported_playback_claim(
                reason, playback_samples
            )
            unsupported_candidate_claim = self._unsupported_candidate_claim(
                reason, candidate
            )
            process_or_generic_reason = is_process_or_generic_reason(reason)
            if not is_complete_recommendation_copy(summary):
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "invalid_summary", index)
                )
                continue
            if (
                not reason
                or reason == summary
                or not is_complete_recommendation_copy(reason)
                or any(phrase in reason for phrase in VAGUE_REASON_PHRASES)
                or FILLER_END_PATTERN.search(reason)
                or AMBIGUOUS_WATCH_COUNT_PATTERN.search(reason)
                or unsupported_playback_claim
                or unsupported_candidate_claim
                or process_or_generic_reason
            ):
                result.dropped.append(
                    DroppedRecommendation(
                        candidate_id,
                        "ambiguous_playback_count"
                        if AMBIGUOUS_WATCH_COUNT_PATTERN.search(reason)
                        else "process_or_generic_reason"
                        if process_or_generic_reason
                        else "unsupported_playback_claim"
                        if unsupported_playback_claim
                        else "invalid_reason",
                        index,
                    )
                )
                continue
            if not deterministic_support and len(match_tags) < 2:
                result.dropped.append(
                    DroppedRecommendation(
                        candidate_id, "insufficient_match_evidence", index
                    )
                )
                continue
            support = None
            confidence = int(recommendation.confidence or 0)
            fit_score = recommendation.fit_score
            if fit_score is None:
                fit_score = normalized_fit_scores.get(candidate_id)
            if (
                isinstance(fit_score, bool)
                or not isinstance(fit_score, int)
                or not 0 <= fit_score <= 100
            ):
                result.dropped.append(
                    DroppedRecommendation(candidate_id, "invalid_fit_score", index)
                )
                continue
            if deterministic_support:
                scoring = self._support_scorer.score_candidate(
                    candidate,
                    policy_snapshot,
                    recommendation.positive_evidence,
                    recommendation.counter_evidence,
                    confirmed_memory,
                    profile_preferences,
                    playback_snapshot,
                )
                if scoring.unsupported_claims:
                    result.support_warnings.extend(
                        f"{candidate_id}:{warning}"
                        for warning in scoring.unsupported_claims
                    )
                if scoring.verified_positive_count < 2:
                    result.dropped.append(
                        DroppedRecommendation(
                            candidate_id,
                            "insufficient_verified_evidence",
                            index,
                        )
                    )
                    continue
                verified_options = self._support_scorer.verified_evidence_options(
                    candidate,
                    policy_snapshot,
                    confirmed_memory,
                    profile_preferences,
                    playback_snapshot,
                )
                allowed_positive = {
                    self._evidence_claim_key(claim)
                    for claim in verified_options.get("positive_evidence_options") or ()
                }
                verified_positive_claims = [
                    claim
                    for claim in recommendation.positive_evidence
                    if self._evidence_claim_key(claim) in allowed_positive
                ]
                match_tags = self._verified_evidence_tags(
                    verified_positive_claims,
                )
                if len(match_tags) < 2:
                    result.dropped.append(
                        DroppedRecommendation(
                            candidate_id, "insufficient_match_evidence", index
                        )
                    )
                    continue
                if (
                    scoring.verified_counter_count > 0
                    and scoring.verified_counter_claim_count < 1
                ):
                    result.dropped.append(
                        DroppedRecommendation(
                            candidate_id,
                            "missing_counter_evidence",
                            index,
                        )
                    )
                    continue
                support = scoring.score
                confidence = support.percentage
            result.accepted.append(
                RecommendationItem(
                    candidate_id=candidate_id,
                    rank=len(result.accepted) + 1,
                    summary=summary,
                    reason=reason,
                    confidence=confidence,
                    fit_score=fit_score,
                    support=support,
                    selection_source="agent",
                    title=candidate.title,
                    original_title=candidate.original_title,
                    names=list(candidate.names),
                    media_type=candidate.media_type,
                    year=candidate.year,
                    media_source=candidate.media_source,
                    media_id=candidate.media_id,
                    source_ids=dict(candidate.source_ids),
                    sources=list(candidate.sources),
                    poster_path=candidate.poster_path,
                    backdrop_path=candidate.backdrop_path,
                    match_tags=match_tags,
                    in_library=normalize_library_state(candidate.metadata.get("in_library")),
                    subscribed=bool(candidate.metadata.get("subscribed")),
                    watch_status=str(
                        candidate.metadata.get("watch_status") or "unwatched"
                    ),
                )
            )
        return result
