"""受控检索规划与候选冻结阶段；通过原编排器方法分派。"""

import logging
import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from ..agent_tools.context import RETRIEVAL_AGENT_ROLE, build_trusted_context
from ..agent_tools.schemas import SubmitRetrievalPlanInput
from ..model.config import DISCOVERY_SOURCE_DEFAULTS
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.retrieval import RetrievalAction, RetrievalPlan
from ..model.run import AdaptiveFingerprints
from .prompt import build_retrieval_prompt
from .keyword_resolution import RetrievalPlanResolution
from .feedback_action import FeedbackActionService
from .recommendation_support import RecommendationRunResult, _safe_agent_failure_reason


from .recommendation_state import RetrievalArtifacts, CandidateArtifacts


logger = logging.getLogger(__name__.rsplit(".", 1)[0] + ".recommendation")


async def run_retrieval_stage(self, context, config, inputs):
    """读取旧榜单与归档，生成并解析受控检索计划。"""
    target = context.profile_id
    username = context.username
    run_id = context.run_id
    metrics = context.metrics
    errors = context.errors
    playback_snapshot = inputs.playback_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    archive = self._repository.load_archive(target)
    archived_ids = self._archive_candidate_ids(archive)
    previous_board = self._repository.load_board(target)
    previous_board_candidate_ids = self._board_candidate_ids(previous_board)
    board_recency_weights = self._board_recency_weights(
        target, previous_board_candidate_ids
    )
    metrics["previous_board_candidate_count"] = len(
        previous_board_candidate_ids
    )
    metrics["board_recency_candidate_count"] = len(board_recency_weights)
    metrics["board_recency_penalized_candidate_count"] = sum(
        value < 1.0 for value in board_recency_weights.values()
    )

    self._start_stage(metrics, "retrieval")
    tool_names = tuple(DISCOVERY_SOURCE_DEFAULTS)
    confirmed_preferences = [
        item.to_dict() for item in confirmed_memory.active_items()
    ]
    fallback_plan = RetrievalPlan(
        goal="结合稳定偏好与当前新鲜度要求生成本轮候选池",
        actions=tuple(
            RetrievalAction(tool=name, purpose="trend")
            for name in tool_names
        ),
        ranking_tags=tuple(
            profile_preferences.effective_ranking_tags(
                current_profile.tags
            )
        ),
        hard_constraints=("排除已观看媒体",),
        soft_signals=tuple(
            profile_preferences.effective_tags(current_profile.tags)
        ),
        relaxation_order=("评分与热度", "年代与语言", "题材相似度"),
    )
    candidate_plan = fallback_plan
    metrics["retrieval_plan_status"] = "fallback"
    retrieval_method = getattr(self.agent_adapter, "run_retrieval", None)
    if callable(retrieval_method):
        retrieval_context = build_trusted_context(
            username=username,
            run_id=run_id,
            candidates=[],
            archive_feedback={"entries": []},
            weights={},
            previous_profile=None,
            profile_preferences=None,
            playback=None,
            profile=None,
            agent_role=RETRIEVAL_AGENT_ROLE,
            retrieval_context={
                "goal": {
                    "candidate_pool_size": int(
                        config.get("candidate_pool_size") or 15
                    ),
                    "minimum_new_items": RECOMMENDATION_LIMIT,
                    "exclude_watched": True,
                    "library_presence_is_not_an_exclusion": True,
                },
                "available_tools": list(tool_names),
                "stable_profile": {
                    "summary": current_profile.summary,
                    "tags": profile_preferences.effective_tags(
                        current_profile.tags
                    ),
                    "negative_tags": (
                        profile_preferences.effective_negative_tags(
                            current_profile.negative_tags
                        )
                    ),
                },
                "confirmed_preferences": confirmed_preferences[:30],
                "recent_playback": [
                    sample.to_dict()
                    for sample in playback_snapshot.samples[-20:]
                ],
                "previous_board_candidate_ids": list(
                    previous_board_candidate_ids
                )[:20],
                "host_hard_constraints": ["排除已观看媒体"],
            },
        )
        retrieval_errors: List[str] = []
        for attempt in range(2):
            stage_clock = time.monotonic()
            call_entry: Optional[Dict[str, Any]] = None
            try:
                metrics["agent_calls"] += 1
                metrics["retrieval_agent_calls"] = int(
                    metrics.get("retrieval_agent_calls", 0) or 0
                ) + 1
                raw_plan = await self._run_agent_role(
                    RETRIEVAL_AGENT_ROLE,
                    build_retrieval_prompt()
                    + (
                        "\n\n上一次提交未通过严格校验。请重新读取上下文，"
                        "并只通过提交工具交付完整计划。"
                        if attempt
                        else ""
                    ),
                    retrieval_context,
                )
                duration_ms = max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                )
                call_entry = self._record_agent_provenance(
                    metrics,
                    RETRIEVAL_AGENT_ROLE,
                    raw_plan,
                    stage="retrieval",
                    attempt=attempt + 1,
                    duration_ms=duration_ms,
                )
                parsed_plan = SubmitRetrievalPlanInput.model_validate_json(
                    str(raw_plan)
                )
                candidate_plan = RetrievalPlan.from_dict(
                    parsed_plan.model_dump(mode="json")
                )
                self._finish_agent_provenance(call_entry, "completed")
                metrics["retrieval_plan_status"] = "agent"
                break
            except Exception as error:
                if call_entry is None:
                    call_entry = self._record_agent_provenance(
                        metrics,
                        RETRIEVAL_AGENT_ROLE,
                        error,
                        stage="retrieval",
                        attempt=attempt + 1,
                        duration_ms=max(
                            0,
                            int((time.monotonic() - stage_clock) * 1000),
                        ),
                    )
                self._finish_agent_provenance(
                    call_entry, "validation_failed", error
                )
                retrieval_errors.append(
                    f"retrieval attempt {attempt + 1}: "
                    f"{_safe_agent_failure_reason(error)}"
                )
                if attempt == 0:
                    self._record_retry(
                        metrics, "retrieval", attempt + 1, error
                    )
                    continue
        if metrics["retrieval_plan_status"] != "agent":
            errors.extend(retrieval_errors)
    else:
        metrics["retrieval_plan_fallback_reason"] = (
            "agent_adapter_without_retrieval_role"
        )

    effective_plan = RetrievalPlan(
        filters=candidate_plan.filters,
        ranking_tags=tuple(
            profile_preferences.effective_ranking_tags(
                [*current_profile.tags, *candidate_plan.ranking_tags]
            )
        ),
        goal=candidate_plan.goal,
        actions=candidate_plan.actions,
        hard_constraints=candidate_plan.hard_constraints,
        soft_signals=candidate_plan.soft_signals,
        relaxation_order=candidate_plan.relaxation_order,
    )
    try:
        plan_resolution = await asyncio.to_thread(
            self._retrieval_plan_resolver.resolve,
            effective_plan,
        )
    except Exception as error:
        errors.append(f"retrieval resolution fallback: {error}")
        plan_resolution = RetrievalPlanResolution(plan=effective_plan)
    metrics.update(plan_resolution.metrics())
    candidate_plan, softened_media_types = self._soften_profile_media_types(
        plan_resolution.plan
    )
    metrics["softened_profile_media_types"] = list(softened_media_types)
    metrics["ranking_tag_count"] = len(candidate_plan.ranking_tags)
    metrics["retrieval_trace"] = candidate_plan.to_dict()
    metrics["retrieval_action_count"] = len(candidate_plan.actions)
    self._finish_stage(metrics, metrics["retrieval_plan_status"])

    return RetrievalArtifacts(
        archive=archive,
        archived_ids=archived_ids,
        previous_board=previous_board,
        previous_board_candidate_ids=previous_board_candidate_ids,
        board_recency_weights=board_recency_weights,
        candidate_plan=candidate_plan,
    )


async def run_candidate_stage(self, context, config, inputs, retrieval):
    """冻结候选并执行自适应跳过；失败仍由原诊断入口结算。"""
    target = context.profile_id
    username = context.username
    run_id = context.run_id
    started_at = context.started_at
    started_clock = context.started_clock
    metrics = context.metrics
    errors = context.errors
    playback_snapshot = inputs.playback_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    archived_ids = retrieval.archived_ids
    previous_board = retrieval.previous_board
    previous_board_candidate_ids = retrieval.previous_board_candidate_ids
    candidate_plan = retrieval.candidate_plan
    trigger_reason = metrics.get("trigger_reason", "manual")
    self._start_stage(metrics, "candidate")
    feedback_actions = FeedbackActionService(self._repository)
    disliked_ids = feedback_actions.active_disliked_candidate_ids(target)
    latest_feedback_polarities = feedback_actions.latest_candidate_polarities(
        target
    )
    metrics["active_disliked_candidate_count"] = len(disliked_ids)
    stage_clock = time.monotonic()
    try:
        candidate_result = await asyncio.to_thread(
            self._candidate_service.collect_and_freeze,
            target,
            run_id,
            candidate_plan.enabled_sources(),
            int(config.get("candidate_pool_size") or 15),
            candidate_plan,
            playback_samples=playback_snapshot.samples,
            archived_candidate_ids=archived_ids,
            negative_keywords=[],
            profile_version={
                "run_id": current_profile.run_id,
                "schema_version": current_profile.schema_version,
                "profile_input_fingerprint": (
                    current_profile.profile_input_fingerprint
                ),
            },
            disliked_candidate_ids=disliked_ids,
            previous_board_candidate_ids=previous_board_candidate_ids,
            exclude_library_candidates=False,
        )
    except Exception as error:
        errors.append(f"candidate: {error}")
        return self._failure(
            target,
            username,
            run_id,
            "candidate_failed",
            "候选采集失败，已保留当前画像和旧榜单",
            started_at,
            started_clock,
            metrics,
            errors,
            agent_calls=int(metrics["agent_calls"]),
        )
    metrics["candidate_collect_ms"] = max(
        0, int((time.monotonic() - stage_clock) * 1000)
    )
    candidate_snapshot = getattr(candidate_result, "snapshot", None)
    candidates = (
        list(candidate_snapshot.candidates)
        if candidate_snapshot is not None
        else list(candidate_result.candidates)
    )
    stage_clock = time.monotonic()
    library_excluded = []
    metrics["library_check_ms"] = max(
        0, int((time.monotonic() - stage_clock) * 1000)
    )
    metrics["candidate_count"] = len(candidates)
    self._publish_progress(
        metrics,
        "candidate",
        f"已筛选 {len(candidates)} 个候选，正在整理候选池",
    )
    metrics["library_excluded_count"] = len(library_excluded)
    metrics["candidate_rejected_count"] = candidate_result.rejected_count
    metrics["source_errors"] = {
        str(source): _safe_agent_failure_reason(error)
        for source, error in dict(candidate_result.source_errors or {}).items()
    }
    metrics["fetched_source_counts"] = dict(
        getattr(candidate_result, "fetched_source_counts", {}) or {}
    )
    metrics["candidate_source_counts"] = dict(
        getattr(candidate_result, "accepted_source_counts", {}) or {}
    )
    metrics["request_recipes"] = list(
        getattr(candidate_result, "request_recipes", []) or []
    )
    metrics["candidate_layer_counts"] = dict(
        getattr(candidate_result, "layer_counts", {}) or {}
    )
    metrics["candidate_exclusion_counts"] = dict(
        getattr(candidate_result, "exclusion_counts", {}) or {}
    )
    metrics["candidate_filter_errors"] = dict(
        getattr(candidate_result, "filter_errors", {}) or {}
    )
    metrics["candidate_snapshot_hash"] = str(
        getattr(candidate_snapshot, "content_hash", "") or ""
    )
    metrics["candidate_snapshot_generated_at"] = str(
        getattr(candidate_snapshot, "generated_at", "") or ""
    )
    metrics["candidate_snapshot_error"] = str(
        getattr(candidate_result, "snapshot_error", "") or ""
    )
    candidate_timings = dict(
        getattr(candidate_result, "timings_ms", {}) or {}
    )
    for timing_name, timing_value in candidate_timings.items():
        metrics[f"candidate_{timing_name}_ms"] = max(
            0, int(timing_value or 0)
        )
    candidate_processing_counts = dict(
        getattr(candidate_result, "processing_counts", {}) or {}
    )
    metrics["candidate_processing_counts"] = candidate_processing_counts
    metrics["candidate_target"] = int(
        config.get("candidate_pool_size") or 15
    )
    metrics["candidate_survival_rate_used"] = float(
        getattr(candidate_result, "survival_rate_used", 0.0) or 0.0
    )
    metrics["candidate_survival_rate"] = float(
        getattr(candidate_result, "candidate_survival_rate", 0.0) or 0.0
    )
    metrics["candidate_recognition_cache_hit_count"] = max(
        0,
        int(
            candidate_processing_counts.get(
                "candidate_recognition_cache_hit_count", 0
            )
            or 0
        ),
    )
    metrics["candidate_recognition_cache_miss_count"] = max(
        0,
        int(
            candidate_processing_counts.get(
                "candidate_recognition_cache_miss_count", 0
            )
            or 0
        ),
    )
    minimum_frozen_candidates = max(
        0,
        int(
            getattr(
                candidate_result,
                "minimum_frozen_candidates",
                0,
            )
            or 0
        ),
    )
    metrics["minimum_frozen_candidates"] = minimum_frozen_candidates
    logger.info(
        "AgentRank TMDB候选 profile_id=%s run_id=%s accepted=%s rejected=%s source_errors=%s",
        target,
        run_id,
        len(candidates),
        candidate_result.rejected_count,
        len(candidate_result.source_errors),
    )
    if (
        candidate_result.status != "ready"
        or len(candidates) < minimum_frozen_candidates
    ):
        filter_failed = candidate_result.status == "candidate_filter_failed"
        snapshot_failed = (
            candidate_result.status == "candidate_snapshot_failed"
        )
        return self._failure(
            target,
            username,
            run_id,
            (
                "candidate_filter_failed"
                if filter_failed
                else (
                    "candidate_snapshot_failed"
                    if snapshot_failed
                    else "candidate_insufficient"
                )
            ),
            (
                "候选硬过滤失败，未调用排序 Agent"
                if filter_failed
                else (
                    "候选快照保存失败，未调用排序 Agent"
                    if snapshot_failed
                    else "发现候选不足，未调用排序 Agent"
                )
            ),
            started_at,
            started_clock,
            metrics,
            errors,
            agent_calls=int(metrics["agent_calls"]),
        )

    self._record_rotation_signal_if_needed(target, previous_board, metrics)
    short_term_signals, short_term_scores, short_term_summary = (
        self._short_term_state(
            target,
            [candidate.candidate_id for candidate in candidates],
            feedback_polarities=latest_feedback_polarities,
        )
    )
    short_term_signal_keys = {
        item.idempotency_key for item in short_term_signals
    }
    metrics["short_term_signal_count"] = len(short_term_signals)
    metrics["short_term_active_candidate_count"] = len(short_term_scores)
    metrics["short_term_positive_candidate_count"] = sum(
        value > 0 for value in short_term_scores.values()
    )
    metrics["short_term_negative_candidate_count"] = sum(
        value < 0 for value in short_term_scores.values()
    )
    metrics["short_term_rank_adjusted_count"] = 0
    metrics["short_term_rank_adjustment_max_units"] = 0
    source_fingerprint = self._adaptive_source_fingerprint(
        candidate_plan, candidate_result, candidates
    )
    preference_fingerprint = self._adaptive_preference_fingerprint(
        target,
        current_profile,
        profile_preferences,
        confirmed_memory,
        latest_feedback_polarities,
    )
    consumption_fingerprint = self._adaptive_consumption_fingerprint(
        previous_board
    )
    metrics["source_fingerprint"] = source_fingerprint
    metrics["preference_fingerprint"] = preference_fingerprint
    metrics["consumption_fingerprint"] = consumption_fingerprint
    previous_fingerprints = self._repository.load_adaptive_fingerprints(target)
    same_adaptive_inputs = bool(
        previous_fingerprints is not None
        and previous_fingerprints.complete
        and previous_fingerprints.source_fingerprint == source_fingerprint
        and previous_fingerprints.preference_fingerprint == preference_fingerprint
        and previous_fingerprints.consumption_fingerprint == consumption_fingerprint
    )
    current_consumption = (
        self._repository.load_board_consumption(
            target, previous_board.run_id, previous_board.revision
        )
        if previous_board is not None
        else None
    )
    allow_no_change_skip = (
        str(trigger_reason or "manual").strip().casefold() == "scheduled"
        and previous_board is not None
        and same_adaptive_inputs
        and not bool(current_consumption and current_consumption.exposed)
    )
    metrics["adaptive_gate"] = (
        "skipped_no_change" if allow_no_change_skip else "run"
    )
    if allow_no_change_skip:
        metrics["ranking_agent_calls"] = 0
        metrics["recommendation_candidate_ids"] = self._board_candidate_ids(
            previous_board
        )
        metrics["final_count"] = len(previous_board.recommendations)
        metrics["adaptive_gate_reason"] = "source_preference_consumption_unchanged"
        self._repository.save_adaptive_fingerprints(
            AdaptiveFingerprints(
                profile_id=target,
                source_fingerprint=source_fingerprint,
                preference_fingerprint=preference_fingerprint,
                consumption_fingerprint=consumption_fingerprint,
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
        )
        self._finish_stage(metrics, "skipped_no_change")
        message = "来源、偏好和榜单消费均未变化，保留当前榜单且未调用排序 Agent"
        self._append_run(
            target,
            username,
            run_id,
            "skipped_no_change",
            started_at,
            started_clock,
            message,
            errors,
            metrics,
        )
        return RecommendationRunResult(
            profile_id=target,
            run_id=run_id,
            status="skipped_no_change",
            username=username,
            message=message,
            final_count=len(previous_board.recommendations),
            agent_calls=int(metrics.get("agent_calls", 0) or 0),
            board=previous_board,
        )

    self._finish_stage(metrics, "ready")

    return CandidateArtifacts(
        candidates=candidates,
        disliked_ids=disliked_ids,
        latest_feedback_polarities=latest_feedback_polarities,
        short_term_scores=short_term_scores,
        short_term_summary=short_term_summary,
        short_term_signal_keys=short_term_signal_keys,
    )
