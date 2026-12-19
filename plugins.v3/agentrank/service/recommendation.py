"""按用户锁定的 Agent 榜单推荐编排服务。"""

import asyncio
import hashlib
import json
import logging
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from ..agent_tools.context import (
    FINAL_AGENT_ROLE,
    PRELIMINARY_AGENT_ROLE,
    RANKING_AGENT_ROLE,
    RETRIEVAL_AGENT_ROLE,
    build_trusted_context,
)
from ..agent_tools.schemas import SubmitBatchResultInput, SubmitRetrievalPlanInput
from ..model.candidate import typed_tmdb_candidate_id
from ..model.config import (
    DISCOVERY_SOURCE_DEFAULTS,
    WEIGHT_DEFAULTS,
)
from ..model.feedback import ShortTermSignal
from ..model.constants import (
    RANKING_OUTPUT_LIMIT,
    RECOMMENDATION_LIMIT,
)
from ..model.board import RecommendationBoard, RecommendationItem
from ..model.judgment import JudgmentBatchCheckpoint, PreliminaryJudgment
from ..model.profile import (
    UserProfile,
)
from ..model.retrieval import RetrievalAction, RetrievalFilters, RetrievalPlan
from ..model.run import AdaptiveFingerprints
from ..model.policy import PolicySnapshot
from ..storage.repository import AgentRankRepository
from ..storage.judgment import JudgmentCheckpointStore
from .prompt import (
    DEFAULT_PERSONA_PROMPT,
    build_retrieval_prompt,
    build_preliminary_prompt,
    build_final_prompt,
    build_ranking_prompt,
    build_refill_prompt,
    effective_persona_prompt,
)
from .analysis import RecommendationAnalysisBuilder
from .keyword_resolution import (
    ControlledRetrievalPlanResolver,
    RetrievalPlanResolution,
)
from .feedback_action import FeedbackActionService
from .scoring import (
    DeterministicSupportScorer,
    ShortTermPreferenceRanker,
    StableRecommendationRanker,
)
from .tournament import (
    PreliminaryBatch,
    PreliminaryBatchResult,
    judgment_weights_fingerprint,
    partition_preliminary_batches,
    retrieval_fingerprint,
)
from .validation import (
    AgentOutputError,
    COPY_REWRITE_REASON_CODES,
    ProfileOutputParser,
    RankingOutputParser,
    RecommendationValidator,
)


from .recommendation_input import RecommendationInputStage, RecommendationRunContext
from .recommendation_support import RecommendationRunResult, _safe_agent_failure_reason


from . import (
    recommendation_retrieval,
    recommendation_ranking,
    recommendation_finalize,
    recommendation_tournament,
)
from .recommendation_state import TournamentOutcome, TournamentRequest


logger = logging.getLogger(__name__)


_BOARD_RECENCY_ROUND_WEIGHTS = (0.0, 0.35, 0.7, 1.0)
_BOARD_RECENCY_HISTORY_LIMIT = len(_BOARD_RECENCY_ROUND_WEIGHTS) - 1
_DEFAULT_PERSONA_REASON_CUES = (
    "唔",
    "诶",
    "嗦嘎",
    "真是的",
    "别误会",
    "知道啦",
    "嘛",
    "哼",
    "机关",
    "世界线",
    "实验数据",
    "未来道具研究所",
)
_DEFAULT_PERSONA_REASON_PREFIXES = ("唔，", "嘛，")
_RECOMMENDATION_COPY_LIMIT = 30






def _ensure_default_persona_visibility(
    recommendations: List[RecommendationItem], persona_prompt: str
) -> Tuple[int, int]:
    """让默认人设至少覆盖两条理由，且不改候选、证据或事实文本。"""
    if str(persona_prompt or "").strip() != DEFAULT_PERSONA_PROMPT:
        return 0, 0
    eligible = [
        item
        for item in recommendations
        if item.selection_source == "agent" and str(item.reason or "").strip()
    ]
    target = min(2, len(eligible))
    visible = sum(
        any(cue in str(item.reason or "") for cue in _DEFAULT_PERSONA_REASON_CUES)
        for item in eligible
    )
    applied = 0
    for item in eligible:
        if visible >= target:
            break
        reason = str(item.reason or "").strip()
        if any(cue in reason for cue in _DEFAULT_PERSONA_REASON_CUES):
            continue
        prefix = _DEFAULT_PERSONA_REASON_PREFIXES[applied % len(_DEFAULT_PERSONA_REASON_PREFIXES)]
        if len(prefix) + len(reason) > _RECOMMENDATION_COPY_LIMIT:
            continue
        item.reason = prefix + reason
        visible += 1
        applied += 1
    return visible, applied




class RecommendationOrchestrator(RecommendationInputStage):
    """串联输入、候选、受限 Agent、校验、补选与原子保存。"""

    def __init__(
        self,
        repository: AgentRankRepository,
        candidate_service: Any,
        agent_adapter: Any,
        run_id_factory: Callable[[], str] = None,
        parser: Any = None,
        profile_parser: ProfileOutputParser = None,
        ranking_parser: RankingOutputParser = None,
        validator: RecommendationValidator = None,
        library_adapter: Any = None,
        playback_service: Any = None,
        retrieval_plan_resolver: Any = None,
        policy_service: Any = None,
        ranker: Any = None,
        analysis_builder: Any = None,
        progress_callback: Callable[[Mapping[str, Any]], Any] = None,
        judgment_store: Any = None,
        support_scorer: Any = None,
    ):
        """注入可测试的领域依赖并初始化用户锁集合。"""
        self._repository = repository
        self._candidate_service = candidate_service
        self.agent_adapter = agent_adapter
        self._run_id_factory = run_id_factory or (lambda: uuid.uuid4().hex)
        self._profile_parser = profile_parser or ProfileOutputParser()
        self._ranking_parser = (
            ranking_parser
            or parser
            or RankingOutputParser(max_recommendations=RANKING_OUTPUT_LIMIT)
        )
        self._validator = validator or RecommendationValidator()
        self._library_adapter = library_adapter
        self._playback_service = playback_service
        if policy_service is None:
            from .scoring import PolicyLearningService

            policy_service = PolicyLearningService(repository)
        self._policy_service = policy_service
        self._ranker = ranker or StableRecommendationRanker()
        self._analysis_builder = analysis_builder or RecommendationAnalysisBuilder()
        self._judgment_store = judgment_store or JudgmentCheckpointStore(repository)
        self._support_scorer = support_scorer or DeterministicSupportScorer()
        self._progress_callback = progress_callback
        self._retrieval_plan_resolver = (
            retrieval_plan_resolver or ControlledRetrievalPlanResolver()
        )
        self._running_profiles: Set[str] = set()
        self._running_guard = threading.Lock()

    def _enter_profile(self, profile_id: str) -> bool:
        """原子登记运行画像身份；已运行时返回假。"""
        with self._running_guard:
            if profile_id in self._running_profiles:
                return False
            self._running_profiles.add(profile_id)
            return True

    def _leave_profile(self, profile_id: str) -> None:
        """释放画像身份运行标记。"""
        with self._running_guard:
            self._running_profiles.discard(profile_id)





    @staticmethod
    def _board_candidate_ids(board: Any) -> List[str]:
        """提取榜单中的规范候选身份。"""
        return [
            str(item.candidate_id or "").strip()
            for item in (getattr(board, "recommendations", ()) or ())
            if str(getattr(item, "candidate_id", "") or "").strip()
        ]

    def _board_recency_weights(
        self,
        profile_id: str,
        previous_board_candidate_ids: Iterable[str],
    ) -> Dict[str, float]:
        """按最近成功榜单轮次生成可解释的重复惩罚权重。"""
        weights: Dict[str, float] = {
            str(candidate_id or "").strip(): _BOARD_RECENCY_ROUND_WEIGHTS[0]
            for candidate_id in previous_board_candidate_ids or ()
            if str(candidate_id or "").strip()
        }
        try:
            history = self._repository.load_run_history(profile_id)
        except Exception:
            history = []
        previous_board_id_set = {
            str(candidate_id or "").strip()
            for candidate_id in previous_board_candidate_ids or ()
            if str(candidate_id or "").strip()
        }
        skipped_current_board_history = False
        observed_rounds = 0
        for run in history:
            metrics = dict(getattr(run, "metrics", {}) or {})
            candidate_ids = [
                str(candidate_id or "").strip()
                for candidate_id in metrics.get("recommendation_candidate_ids") or ()
                if str(candidate_id or "").strip()
            ]
            if not candidate_ids:
                continue
            if (
                previous_board_id_set
                and not skipped_current_board_history
                and set(candidate_ids) == previous_board_id_set
            ):
                skipped_current_board_history = True
                continue
            observed_rounds += 1
            if observed_rounds > _BOARD_RECENCY_HISTORY_LIMIT:
                break
            factor = _BOARD_RECENCY_ROUND_WEIGHTS[observed_rounds]
            for candidate_id in candidate_ids:
                weights.setdefault(candidate_id, factor)
        return weights

    @staticmethod
    def _board_recency_factor(
        candidate_id: Any, weights: Mapping[str, Any]
    ) -> float:
        """读取候选榜单新鲜度权重并限制在零到一。"""
        try:
            value = float((weights or {}).get(str(candidate_id or "").strip(), 1.0))
        except (TypeError, ValueError):
            value = 1.0
        return max(0.0, min(1.0, value))

    @classmethod
    def _order_candidates_by_board_recency(
        cls, candidates: Iterable[Any], weights: Mapping[str, Any]
    ) -> List[Any]:
        """按榜单新鲜度优先排序候选，并保留原始稳定顺序。"""
        indexed = list(enumerate(candidates or ()))
        indexed.sort(
            key=lambda item: (
                -cls._board_recency_factor(item[1].candidate_id, weights),
                item[0],
            )
        )
        return [candidate for _, candidate in indexed]

    @staticmethod
    def _soften_profile_media_types(
        plan: RetrievalPlan,
    ) -> Tuple[RetrievalPlan, Tuple[str, ...]]:
        """将画像推断的媒体类型转为排序标签，避免把偏好误作排他过滤。"""
        media_types = tuple(plan.filters.media_types)
        if not media_types:
            return plan, ()
        labels = {"movie": "电影", "tv": "电视剧", "anime": "动画"}
        ranking_tags = list(plan.ranking_tags)
        for media_type in media_types:
            tag = labels.get(media_type, media_type)
            if tag and tag not in ranking_tags:
                ranking_tags.append(tag)
        filters = plan.filters
        return RetrievalPlan(
            filters=RetrievalFilters(
                media_types=(),
                genre_ids=filters.genre_ids,
                keyword_ids=filters.keyword_ids,
                original_languages=filters.original_languages,
                year_min=filters.year_min,
                year_max=filters.year_max,
                rating_min=filters.rating_min,
                vote_count_min=filters.vote_count_min,
                sort_by=filters.sort_by,
            ),
            ranking_tags=tuple(ranking_tags),
            goal=plan.goal,
            actions=plan.actions,
            hard_constraints=plan.hard_constraints,
            soft_signals=plan.soft_signals,
            relaxation_order=plan.relaxation_order,
        ), media_types

    @staticmethod
    def _trusted_weights(
        config: Mapping[str, Any],
        policy: PolicySnapshot = None,
        confirmed_memory: Any = None,
        profile_preferences: Any = None,
        playback_snapshot: Any = None,
    ) -> Dict[str, Any]:
        """选择 Agent 允许读取的权重和筛选配置。"""
        values = {
            "weights": (
                dict(policy.effective_weights)
                if policy is not None
                else dict(WEIGHT_DEFAULTS)
            ),
            "candidate_pool_size": int(config.get("candidate_pool_size") or 15),
        }
        if policy is not None:
            values.update(
                {
                    "base_weights": dict(policy.base_weights),
                    "learned_deltas": dict(policy.learned_deltas),
                    "evidence_certainty": dict(policy.evidence_certainty),
                    "policy_version": policy.policy_version,
                    "memory_revision": policy.memory_revision,
                    "confirmed_preferences": [
                        {
                            "category": item.category,
                            "value": item.value,
                            "polarity": item.polarity,
                            "strength": item.strength,
                            "certainty": item.certainty,
                            "evidence_refs": [f"memory:{item.item_id}"],
                        }
                        for item in (
                            confirmed_memory.active_items()
                            if confirmed_memory is not None
                            else ()
                        )
                    ],
                    "evidence_catalog": (
                        DeterministicSupportScorer.trusted_signal_catalog(
                            confirmed_memory,
                            profile_preferences,
                            playback_snapshot,
                        )
                        if confirmed_memory is not None
                        and profile_preferences is not None
                        and playback_snapshot is not None
                        else []
                    ),
                }
            )
        return values











    def _exclude_library_candidates(
        self, candidates: List[Any]
    ) -> tuple[List[Any], List[Any]]:
        """同步检查媒体库并返回保留候选与已存在候选。"""
        if self._library_adapter is None:
            return list(candidates), []
        excluded = [
            candidate
            for candidate in candidates
            if self._library_adapter.exists(candidate)
        ]
        excluded_ids = {item.candidate_id for item in excluded}
        remaining = [
            candidate
            for candidate in candidates
            if candidate.candidate_id not in excluded_ids
        ]
        return remaining, excluded

    @staticmethod
    def _archive_candidate_ids(archive: Any) -> Set[str]:
        """从新旧归档载荷中提取可证明类型的 TMDB 身份。"""
        result: Set[str] = set()
        for entry in getattr(archive, "entries", []) or []:
            candidate_id = str(getattr(entry, "candidate_id", "") or "").strip()
            try:
                result.add(typed_tmdb_candidate_id(candidate_id))
                continue
            except ValueError:
                pass
            recommendation = getattr(entry, "recommendation", {}) or {}
            if not isinstance(recommendation, Mapping):
                continue
            source_ids = recommendation.get("source_ids") or {}
            metadata = recommendation.get("metadata") or {}
            try:
                result.add(
                    typed_tmdb_candidate_id(
                        source_ids.get("tmdb"),
                        recommendation.get("media_type"),
                        metadata.get("mp_media_type"),
                    )
                )
            except (AttributeError, ValueError):
                continue
        return result


    def _uses_tournament_protocol(self) -> bool:
        """生产适配器必须同时实现初赛和决赛终结角色。"""
        return all(
            callable(getattr(self.agent_adapter, name, None))
            for name in ("run_preliminary", "run_final")
        )

    def _rank_final_items(
        self,
        items: List[RecommendationItem],
        candidates: List[Any],
        agent_order: Mapping[str, int],
        *,
        preserve_agent_order: bool,
        short_term_scores: Mapping[str, Any] = None,
    ) -> List[RecommendationItem]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return recommendation_tournament._rank_final_items(
            self,
            items,
            candidates,
            agent_order,
            preserve_agent_order=preserve_agent_order,
            short_term_scores=short_term_scores,
        )

    async def _run_preliminary_batch(
        self,
        *,
        profile_id: str,
        run_id: str,
        username: str,
        batch: PreliminaryBatch,
        profile_fingerprint: str,
        retrieval_plan_fingerprint: str,
        ranking_profile: Mapping[str, Any],
        trusted_weights: Mapping[str, Any],
        metrics: Dict[str, Any],
    ) -> PreliminaryBatchResult:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return await recommendation_tournament._run_preliminary_batch(
            self,
            profile_id=profile_id,
            run_id=run_id,
            username=username,
            batch=batch,
            profile_fingerprint=profile_fingerprint,
            retrieval_plan_fingerprint=retrieval_plan_fingerprint,
            ranking_profile=ranking_profile,
            trusted_weights=trusted_weights,
            metrics=metrics,
        )

    def _support_fill_candidates(
        self,
        candidates: List[Any],
        quota: int,
        *,
        policy_snapshot: PolicySnapshot,
        confirmed_memory: Any,
        profile_preferences: Any,
        playback_snapshot: Any,
        errors: List[str],
    ) -> List[Tuple[Any, int]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return recommendation_tournament._support_fill_candidates(
            self,
            candidates,
            quota,
            policy_snapshot=policy_snapshot,
            confirmed_memory=confirmed_memory,
            profile_preferences=profile_preferences,
            playback_snapshot=playback_snapshot,
            errors=errors,
        )

    async def _run_tournament(
        self,
        *,
        profile_id: str,
        run_id: str,
        username: str,
        candidates: List[Any],
        current_profile: UserProfile,
        retrieval_plan: RetrievalPlan,
        ranking_profile: Mapping[str, Any],
        trusted_weights: Mapping[str, Any],
        policy_snapshot: PolicySnapshot,
        confirmed_memory: Any,
        profile_preferences: Any,
        playback_snapshot: Any,
        archived_ids: Set[str],
        disliked_ids: Set[str],
        subscribed_ids: Set[str],
        config: Mapping[str, Any],
        metrics: Dict[str, Any],
        previous_board_candidate_ids: Optional[Iterable[str]] = None,
        board_recency_weights: Optional[Mapping[str, Any]] = None,
        short_term_scores: Optional[Mapping[str, Any]] = None,
    ) -> TournamentOutcome:
        """协调初赛席位冻结与独立决赛，沿用全部原调用参数。"""
        request = TournamentRequest(
            profile_id=profile_id,
            run_id=run_id,
            username=username,
            candidates=candidates,
            current_profile=current_profile,
            retrieval_plan=retrieval_plan,
            ranking_profile=ranking_profile,
            trusted_weights=trusted_weights,
            policy_snapshot=policy_snapshot,
            confirmed_memory=confirmed_memory,
            profile_preferences=profile_preferences,
            playback_snapshot=playback_snapshot,
            archived_ids=archived_ids,
            disliked_ids=disliked_ids,
            subscribed_ids=subscribed_ids,
            config=config,
            metrics=metrics,
            previous_board_candidate_ids=previous_board_candidate_ids,
            board_recency_weights=board_recency_weights,
            short_term_scores=short_term_scores,
        )
        prepared = await recommendation_tournament.prepare_tournament(
            self, request, partition_preliminary_batches=partition_preliminary_batches,
        )
        return await recommendation_tournament.judge_finalists(self, request, prepared)

    @staticmethod
    def _adaptive_fingerprint(value: Any) -> str:
        """对自适应门控输入计算稳定 SHA-256，不含运行时间和 run_id。"""
        payload = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _adaptive_source_fingerprint(
        self,
        retrieval_plan: RetrievalPlan,
        candidate_result: Any,
        candidates: Iterable[Any],
    ) -> str:
        """根据来源配方、分页层级和候选事实计算来源指纹。"""
        candidate_payload = [
            item.to_dict() if hasattr(item, "to_dict") else dict(item)
            for item in candidates or ()
        ]
        payload = {
            "retrieval_plan": retrieval_plan.to_dict(),
            "candidate_ids": [
                str(item.get("candidate_id") or "") for item in candidate_payload
            ],
            "candidate_facts": candidate_payload,
            "request_recipes": list(
                getattr(candidate_result, "request_recipes", []) or []
            ),
            "source_counts": dict(
                getattr(candidate_result, "accepted_source_counts", {}) or {}
            ),
            "layer_counts": dict(getattr(candidate_result, "layer_counts", {}) or {}),
        }
        return self._adaptive_fingerprint(payload)

    def _adaptive_preference_fingerprint(
        self,
        profile_id: str,
        current_profile: UserProfile,
        profile_preferences: Any,
        confirmed_memory: Any,
        feedback_polarities: Optional[Mapping[str, str]] = None,
    ) -> str:
        """根据画像、确认记忆和近期信号计算偏好指纹。"""
        signals = self._repository.load_short_term_signals(profile_id)
        if feedback_polarities is None:
            feedback_polarities = FeedbackActionService(
                self._repository
            ).latest_candidate_polarities(profile_id)
        normalized_feedback_polarities = sorted(
            (
                str(candidate_id or "").strip(),
                str(polarity or "").strip(),
            )
            for candidate_id, polarity in dict(feedback_polarities or {}).items()
            if str(candidate_id or "").strip()
        )
        payload = {
            "profile_input_fingerprint": current_profile.profile_input_fingerprint,
            "preferences_fingerprint": profile_preferences.fingerprint(),
            "memory_revision": int(getattr(confirmed_memory, "memory_revision", 0) or 0),
            "signals": [
                {
                    "idempotency_key": item.idempotency_key,
                    "kind": item.kind,
                    "candidate_id": item.candidate_id,
                    "run_id": item.run_id,
                    "board_revision": item.board_revision,
                    "strength": item.strength,
                    "decay_days": item.decay_days,
                    "observed_at": item.observed_at,
                }
                for item in signals
            ],
            "feedback_polarities": [
                {
                    "candidate_id": candidate_id,
                    "polarity": polarity,
                }
                for candidate_id, polarity in normalized_feedback_polarities
            ],
        }
        return self._adaptive_fingerprint(payload)

    def _adaptive_consumption_fingerprint(self, board: Any) -> str:
        """根据当前榜单曝光和交互状态计算消费指纹。"""
        if board is None:
            return self._adaptive_fingerprint({"consumption": "none"})
        consumption = self._repository.load_board_consumption(
            board.profile_id, board.run_id, board.revision
        )
        return self._adaptive_fingerprint(
            consumption.to_dict() if consumption is not None else {"consumption": "none"}
        )

    def _record_rotation_signal_if_needed(
        self, profile_id: str, board: Any, metrics: Dict[str, Any]
    ) -> None:
        """为已曝光且无交互的榜单写入一次独立轮换信号。"""
        if board is None:
            return
        consumption = self._repository.load_board_consumption(
            profile_id, board.run_id, board.revision
        )
        if consumption is None or not consumption.exposed or consumption.interacted:
            return
        key = f"rotation:{board.run_id}:{board.revision}"
        if any(
            item.idempotency_key == key
            for item in self._repository.load_short_term_signals(profile_id)
        ):
            metrics["rotation_signal_created"] = False
            return
        signal = ShortTermSignal(
            profile_id=profile_id,
            kind="rotation",
            idempotency_key=key,
            run_id=board.run_id,
            board_revision=board.revision,
            strength=1.0,
            decay_days=7,
            observed_at=datetime.now(timezone.utc).isoformat(),
            source="board_exposed_without_action",
        )
        self._repository.append_short_term_signal(signal)
        metrics["rotation_signal_created"] = True

    def _short_term_state(
        self,
        profile_id: str,
        candidate_ids: Iterable[str],
        *,
        feedback_polarities: Optional[Mapping[str, str]] = None,
        at: Any = None,
    ) -> Tuple[List[ShortTermSignal], Dict[str, float], List[Dict[str, Any]]]:
        """读取同一时刻的短期信号、候选软分和受限摘要。"""
        if feedback_polarities is None:
            feedback_polarities = FeedbackActionService(
                self._repository
            ).latest_candidate_polarities(profile_id)
        candidate_scope = (
            None if candidate_ids is None else tuple(candidate_ids)
        )
        signals = self._repository.load_short_term_signals(profile_id)
        observed_at = at if at is not None else datetime.now(timezone.utc)
        scores = ShortTermPreferenceRanker.score_map(
            signals,
            active_feedback_polarities=feedback_polarities,
            candidate_ids=candidate_scope,
            at=observed_at,
        )
        summary = ShortTermPreferenceRanker.summarize(
            signals,
            active_feedback_polarities=feedback_polarities,
            candidate_ids=candidate_scope,
            at=observed_at,
        )
        return signals, scores, summary

    async def _run_retrieval_stage(self, context, config, inputs):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return await recommendation_retrieval.run_retrieval_stage(
            self, context, config, inputs,
        )

    async def _run_candidate_stage(self, context, config, inputs, retrieval):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return await recommendation_retrieval.run_candidate_stage(
            self, context, config, inputs, retrieval,
        )

    async def _run_ranking_stage(self, context, config, inputs, retrieval, frozen):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return await recommendation_ranking.run_ranking_stage(
            self, context, config, inputs, retrieval, frozen,
        )

    async def _run_refill_stage(self, context, config, inputs, retrieval, frozen, ranked):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return await recommendation_ranking.run_refill_stage(
            self, context, config, inputs, retrieval, frozen, ranked,
        )

    def _validate_ranked_board(self, context, config, inputs, retrieval, frozen, ranked):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return recommendation_finalize.validate_ranked_board(
            self, context, config, inputs, retrieval, frozen, ranked,
        )

    def _commit_ranked_board(self, context, config, inputs, retrieval, frozen, ranked):
        """委托推荐阶段，保留可替换的实例编排入口。"""
        return recommendation_finalize.commit_ranked_board(
            self, context, config, inputs, retrieval, frozen, ranked,
            _ensure_default_persona_visibility=_ensure_default_persona_visibility,
        )

    async def run(
        self,
        profile_id: str,
        config: Mapping[str, Any],
        *,
        trigger_reason: str = "manual",
    ) -> RecommendationRunResult:
        """为一个画像身份执行完整推荐；同身份并发请求立即返回 running。"""
        target = str(profile_id or "").strip()
        if not target:
            raise ValueError("profile_id is required")
        username = self._display_name(target, config)
        if not self._enter_profile(target):
            return RecommendationRunResult(
                target,
                "",
                "running",
                username=username,
                message="该画像榜单正在生成",
            )
        run_id = str(self._run_id_factory())
        started_at = datetime.now(timezone.utc).isoformat()
        started_clock = time.monotonic()
        metrics: Dict[str, Any] = {
            "_profile_id": target,
            "_run_id": run_id,
            "trigger_reason": str(trigger_reason or "manual").strip()[:32],
            "agent_calls": 0,
            "short_term_commit_recomputed": False,
            "refill_attempted": False,
            "copy_rewrite_attempted": False,
            "copy_rewrite_candidate_count": 0,
            "copy_rewrite_success_count": 0,
            "copy_template_fallback_count": 0,
            "stage_order": [],
            "stage_status": {},
            "stage_ms": {},
        }
        errors: List[str] = []
        context = RecommendationRunContext(target, username, run_id, started_at, started_clock, metrics, errors)
        try:
            logger.info("AgentRank 运行开始 profile_id=%s run_id=%s", target, run_id)

            inputs = await self._run_input_stage(context, config)
            if isinstance(inputs, RecommendationRunResult):
                return inputs
            retrieval = await self._run_retrieval_stage(context, config, inputs)
            frozen = await self._run_candidate_stage(context, config, inputs, retrieval)
            if isinstance(frozen, RecommendationRunResult):
                return frozen
            ranked = await self._run_ranking_stage(context, config, inputs, retrieval, frozen)
            ranked = await self._run_refill_stage(
                context, config, inputs, retrieval, frozen, ranked
            )
            ranked = self._validate_ranked_board(
                context, config, inputs, retrieval, frozen, ranked
            )
            if isinstance(ranked, RecommendationRunResult):
                return ranked
            return self._commit_ranked_board(
                context, config, inputs, retrieval, frozen, ranked
            )
        finally:
            self._leave_profile(target)
