"""完整榜单校验与原子提交阶段；通过原编排器方法分派。"""

import logging
import time
from datetime import datetime, timezone
from typing import List, Set
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.board import RecommendationBoard
from ..model.run import AdaptiveFingerprints
from .prompt import effective_persona_prompt
from .feedback_action import FeedbackActionService
from .recommendation_support import RecommendationRunResult




logger = logging.getLogger(__name__.rsplit(".", 1)[0] + ".recommendation")


def validate_ranked_board(self, context, config, inputs, retrieval, frozen, ranked):
    """收集补位诊断，仅完整 Agent Top 5 才能进入原子保存。"""
    target = context.profile_id
    username = context.username
    run_id = context.run_id
    started_at = context.started_at
    started_clock = context.started_clock
    metrics = context.metrics
    errors = context.errors
    playback_snapshot = inputs.playback_snapshot
    policy_snapshot = inputs.policy_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    archived_ids = retrieval.archived_ids
    candidate_plan = retrieval.candidate_plan
    candidates = frozen.candidates
    disliked_ids = frozen.disliked_ids
    short_term_scores = frozen.short_term_scores
    agent_order = ranked.agent_order
    tournament_protocol = ranked.tournament_protocol
    ranking_fallback_reason = ranked.ranking_fallback_reason
    ranking_fallback_errors = ranked.ranking_fallback_errors
    accepted = ranked.accepted
    copy_rewrite_candidate_ids = ranked.copy_rewrite_candidate_ids
    tournament_fallback_candidate_ids = ranked.tournament_fallback_candidate_ids
    fallback_candidate_ids = ranked.fallback_candidate_ids
    subscribed_ids = ranked.subscribed_ids
    fallback_candidate_ids: Set[str] = set()
    if len(accepted) < RECOMMENDATION_LIMIT:
        ranking_fallback_reason = ranking_fallback_reason or (
            "refill_insufficient"
            if metrics.get("refill_attempted")
            else "ranking_insufficient"
        )
        fallback_scoring_errors: List[str] = []
        fallback_candidates = candidates
        if tournament_protocol and tournament_fallback_candidate_ids:
            finalist_ids = set(tournament_fallback_candidate_ids)
            finalist_candidates = [
                candidate
                for candidate in candidates
                if candidate.candidate_id in finalist_ids
            ]
            fallback_candidates = [
                *finalist_candidates,
                *[
                    candidate
                    for candidate in candidates
                    if candidate.candidate_id not in finalist_ids
                ],
            ]
        fallback_items = self._validator.build_fallback_items(
            fallback_candidates,
            accepted,
            blocked_candidate_ids={
                *archived_ids,
                *disliked_ids,
                *subscribed_ids,
            },
            preference_evidence=[
                *current_profile.tags,
                *candidate_plan.ranking_tags,
            ],
            limit=RECOMMENDATION_LIMIT,
            policy_snapshot=policy_snapshot,
            confirmed_memory=confirmed_memory,
            profile_preferences=profile_preferences,
            playback_snapshot=playback_snapshot,
            scoring_errors=fallback_scoring_errors,
        )
        ranking_fallback_errors.extend(fallback_scoring_errors)
        accepted.extend(fallback_items)
        fallback_candidate_ids.update(
            item.candidate_id for item in fallback_items
        )
        metrics["copy_template_fallback_count"] = len(
            copy_rewrite_candidate_ids & fallback_candidate_ids
        )

    try:
        accepted = self._rank_final_items(
            accepted,
            candidates,
            agent_order=agent_order,
            preserve_agent_order=tournament_protocol,
            short_term_scores=short_term_scores,
        )[:RECOMMENDATION_LIMIT]
    except Exception as error:
        errors.append(f"stable ranking: {error}")
        return self._failure(
            target,
            username,
            run_id,
            "ranking_validation_failed",
            "确定性排序失败，已保留当前画像和旧榜单",
            started_at,
            started_clock,
            metrics,
            errors,
            agent_calls=int(metrics["agent_calls"]),
        )
    metrics["short_term_rank_adjusted_count"] = 0

    fallback_count = len(fallback_candidate_ids)
    metrics["ranking_fallback_count"] = fallback_count
    metrics["ranking_fallback_reason"] = (
        ranking_fallback_reason if fallback_count else ""
    )
    metrics["ranking_fallback_errors"] = (
        ranking_fallback_errors if fallback_count else []
    )
    metrics["archive_commit_excluded_count"] = 0
    metrics["dislike_commit_excluded_count"] = 0
    selection_source_counts = {
        source: sum(item.selection_source == source for item in accepted)
        for source in ("agent", "safe_fallback")
    }
    metrics["selection_source_counts"] = selection_source_counts
    metrics["agent_selected_count"] = selection_source_counts["agent"]
    metrics["safe_fallback_selected_count"] = selection_source_counts[
        "safe_fallback"
    ]

    # 只有完整的 Agent Top 5 才能进入保存阶段。
    # 补位和不足五条都只能作为失败诊断，不能覆盖上一版成功榜单。
    if (
        fallback_count
        or len(accepted) != RECOMMENDATION_LIMIT
        or selection_source_counts["agent"] != RECOMMENDATION_LIMIT
        or selection_source_counts["safe_fallback"] != 0
    ):
        failure_status = (
            "recommendation_degraded"
            if fallback_count or selection_source_counts["safe_fallback"]
            else "ranking_validation_failed"
            if not accepted
            else "recommendation_incomplete"
        )
        failure_message = (
            "Agent 榜单未通过校验，已保留上一版榜单；本轮未保存安全补位结果"
            if fallback_count or selection_source_counts["safe_fallback"]
            else "排序 Agent 没有安全可用推荐，已保留当前画像和旧榜单"
            if not accepted
            else f"Agent 仅生成 {selection_source_counts['agent']} 条有效推荐，已保留上一版榜单"
        )
        return self._failure(
            target,
            username,
            run_id,
            failure_status,
            failure_message,
            started_at,
            started_clock,
            metrics,
            [*errors, *ranking_fallback_errors],
            agent_calls=int(metrics["agent_calls"]),
        )

    if not accepted:
        errors.extend(ranking_fallback_errors)
        return self._failure(
            target,
            username,
            run_id,
            "ranking_validation_failed",
            "排序 Agent 没有安全可用推荐，已保留当前画像和旧榜单",
            started_at,
            started_clock,
            metrics,
            errors,
            agent_calls=int(metrics["agent_calls"]),
        )

    ranked.accepted = accepted
    ranked.fallback_candidate_ids = fallback_candidate_ids
    ranked.ranking_fallback_reason = ranking_fallback_reason
    ranked.ranking_fallback_errors = ranking_fallback_errors
    return ranked


def commit_ranked_board(
    self, context, config, inputs, retrieval, frozen, ranked,
    *, _ensure_default_persona_visibility,
):
    """在原榜单锁内复核最新反馈、生成分析并提交，失败保留旧榜单。"""
    target = context.profile_id
    username = context.username
    run_id = context.run_id
    started_at = context.started_at
    started_clock = context.started_clock
    metrics = context.metrics
    errors = context.errors
    playback_snapshot = inputs.playback_snapshot
    policy_snapshot = inputs.policy_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    previous_board = retrieval.previous_board
    candidate_plan = retrieval.candidate_plan
    candidates = frozen.candidates
    latest_feedback_polarities = frozen.latest_feedback_polarities
    short_term_scores = frozen.short_term_scores
    short_term_signal_keys = frozen.short_term_signal_keys
    agent_order = ranked.agent_order
    tournament_protocol = ranked.tournament_protocol
    analysis_prompt_fingerprint = ranked.analysis_prompt_fingerprint
    ranking_fallback_reason = ranked.ranking_fallback_reason
    ranking_fallback_errors = ranked.ranking_fallback_errors
    accepted = ranked.accepted
    fallback_candidate_ids = ranked.fallback_candidate_ids
    subscribed_ids = ranked.subscribed_ids
    self._candidate_service.enrich_recommendation_sources(accepted)
    try:
        with self._repository.feedback_action_guard(target):
            latest_memory = self._repository.load_preference_memory(target)
            if latest_memory.memory_revision != policy_snapshot.memory_revision:
                errors.append(
                    "confirmed preference memory changed during ranking"
                )
                return self._failure(
                    target,
                    username,
                    run_id,
                    "policy_superseded",
                    "偏好记忆已更新，本轮旧策略结果未保存",
                    started_at,
                    started_clock,
                    metrics,
                    errors,
                    agent_calls=int(metrics["agent_calls"]),
                )
            latest_archive = self._repository.load_archive(target)
            latest_archived_ids = self._archive_candidate_ids(latest_archive)
            latest_feedback_actions = FeedbackActionService(
                self._repository
            )
            latest_disliked_ids = (
                latest_feedback_actions.active_disliked_candidate_ids(target)
            )
            latest_commit_feedback_polarities = (
                latest_feedback_actions.latest_candidate_polarities(target)
            )
            (
                commit_short_term_signals,
                commit_short_term_scores,
                _commit_short_term_summary,
            ) = self._short_term_state(
                target,
                [candidate.candidate_id for candidate in candidates],
                feedback_polarities=latest_commit_feedback_polarities,
            )
            metrics["short_term_commit_recomputed"] = bool(
                latest_commit_feedback_polarities
                != latest_feedback_polarities
                or {
                    item.idempotency_key
                    for item in commit_short_term_signals
                }
                != short_term_signal_keys
            )
            short_term_signals = commit_short_term_signals
            short_term_scores = commit_short_term_scores
            metrics["short_term_signal_count"] = len(short_term_signals)
            metrics["short_term_active_candidate_count"] = len(
                short_term_scores
            )
            metrics["short_term_positive_candidate_count"] = sum(
                value > 0 for value in short_term_scores.values()
            )
            metrics["short_term_negative_candidate_count"] = sum(
                value < 0 for value in short_term_scores.values()
            )
            metrics["short_term_rank_adjustment_max_units"] = 0
            if metrics["short_term_commit_recomputed"]:
                metrics["preference_fingerprint"] = (
                    self._adaptive_preference_fingerprint(
                        target,
                        current_profile,
                        profile_preferences,
                        confirmed_memory,
                        latest_commit_feedback_polarities,
                    )
                )
            archive_commit_excluded_ids = {
                item.candidate_id
                for item in accepted
                if item.candidate_id in latest_archived_ids
            }
            dislike_commit_excluded_ids = {
                item.candidate_id
                for item in accepted
                if item.candidate_id in latest_disliked_ids
            }
            commit_excluded_ids = {
                *archive_commit_excluded_ids,
                *dislike_commit_excluded_ids,
            }
            if commit_excluded_ids:
                accepted = [
                    item
                    for item in accepted
                    if item.candidate_id not in commit_excluded_ids
                ]
                fallback_candidate_ids.difference_update(commit_excluded_ids)
                commit_scoring_errors: List[str] = []
                commit_fallback_items = self._validator.build_fallback_items(
                    candidates,
                    accepted,
                    blocked_candidate_ids={
                        *latest_archived_ids,
                        *latest_disliked_ids,
                        *subscribed_ids,
                    },
                    preference_evidence=[
                        *current_profile.tags,
                        *candidate_plan.ranking_tags,
                    ],
                    limit=RECOMMENDATION_LIMIT,
                    policy_snapshot=policy_snapshot,
                    confirmed_memory=confirmed_memory,
                    profile_preferences=profile_preferences,
                    playback_snapshot=playback_snapshot,
                    scoring_errors=commit_scoring_errors,
                )
                ranking_fallback_errors.extend(commit_scoring_errors)
                accepted.extend(commit_fallback_items)
                fallback_candidate_ids.update(
                    item.candidate_id for item in commit_fallback_items
                )
                self._candidate_service.enrich_recommendation_sources(
                    commit_fallback_items
                )
            try:
                accepted = self._rank_final_items(
                    accepted,
                    candidates,
                    agent_order=agent_order,
                    preserve_agent_order=tournament_protocol,
                    short_term_scores=short_term_scores,
                )[:RECOMMENDATION_LIMIT]
            except Exception as error:
                errors.append(f"commit stable ranking: {error}")
                return self._failure(
                    target,
                    username,
                    run_id,
                    "ranking_validation_failed",
                    "提交前确定性排序失败，已保留旧榜单",
                    started_at,
                    started_clock,
                    metrics,
                    errors,
                    agent_calls=int(metrics["agent_calls"]),
                )
            metrics["short_term_rank_adjusted_count"] = 0
            persona_visibility_prompt = effective_persona_prompt(
                config.get("persona_preset"),
                config.get("persona_prompt"),
            )
            (
                metrics["persona_visible_reason_count"],
                metrics["persona_fallback_applied_count"],
            ) = _ensure_default_persona_visibility(
                accepted,
                persona_visibility_prompt,
            )

            fallback_count = sum(
                item.candidate_id in fallback_candidate_ids
                for item in accepted
            )
            metrics["archive_commit_excluded_count"] = len(
                archive_commit_excluded_ids
            )
            metrics["dislike_commit_excluded_count"] = len(
                dislike_commit_excluded_ids
            )
            metrics["ranking_fallback_count"] = fallback_count
            metrics["ranking_fallback_reason"] = (
                (
                    ranking_fallback_reason
                    or (
                        "feedback_updated_during_run"
                        if archive_commit_excluded_ids
                        and dislike_commit_excluded_ids
                        else "dislike_updated_during_run"
                        if dislike_commit_excluded_ids
                        else "archive_updated_during_run"
                    )
                )
                if fallback_count
                else ""
            )
            metrics["ranking_fallback_errors"] = (
                ranking_fallback_errors if fallback_count else []
            )
            selection_source_counts = {
                source: sum(
                    item.selection_source == source for item in accepted
                )
                for source in ("agent", "safe_fallback")
            }
            metrics["selection_source_counts"] = selection_source_counts
            metrics["agent_selected_count"] = selection_source_counts[
                "agent"
            ]
            metrics["safe_fallback_selected_count"] = (
                selection_source_counts["safe_fallback"]
            )
            if (
                fallback_count
                or len(accepted) != RECOMMENDATION_LIMIT
                or selection_source_counts["agent"] != RECOMMENDATION_LIMIT
                or selection_source_counts["safe_fallback"] != 0
            ):
                failure_status = (
                    "recommendation_degraded"
                    if fallback_count
                    or selection_source_counts["safe_fallback"]
                    else "ranking_validation_failed"
                    if not accepted
                    else "recommendation_incomplete"
                )
                failure_message = (
                    "榜单提交期间反馈发生变化，已保留上一版榜单；本轮未保存安全补位结果"
                    if fallback_count
                    or selection_source_counts["safe_fallback"]
                    else "最新忽略或不喜欢记录生效后没有安全可用推荐，已保留旧榜单"
                    if not accepted
                    else f"榜单提交前仅剩 {selection_source_counts['agent']} 条 Agent 推荐，已保留上一版榜单"
                )
                return self._failure(
                    target,
                    username,
                    run_id,
                    failure_status,
                    failure_message,
                    started_at,
                    started_clock,
                    metrics,
                    [*errors, *ranking_fallback_errors],
                    agent_calls=int(metrics["agent_calls"]),
                )
            supported_items = [
                item for item in accepted if item.support is not None
            ]
            metrics["support_scored_count"] = len(supported_items)
            metrics["support_min"] = (
                min(item.support.percentage for item in supported_items)
                if supported_items
                else 0
            )
            metrics["support_max"] = (
                max(item.support.percentage for item in supported_items)
                if supported_items
                else 0
            )
            selection_source_counts = {
                source: sum(
                    item.selection_source == source for item in accepted
                )
                for source in ("agent", "safe_fallback")
            }
            metrics["selection_source_counts"] = selection_source_counts
            metrics["agent_selected_count"] = selection_source_counts[
                "agent"
            ]
            metrics["safe_fallback_selected_count"] = (
                selection_source_counts["safe_fallback"]
            )

            if not accepted:
                errors.extend(ranking_fallback_errors)
                return self._failure(
                    target,
                    username,
                    run_id,
                    "ranking_validation_failed",
                    "最新忽略或不喜欢记录生效后没有安全可用推荐，已保留旧榜单",
                    started_at,
                    started_clock,
                    metrics,
                    errors,
                    agent_calls=int(metrics["agent_calls"]),
                )

            status = (
                "recommendation_incomplete"
                if len(accepted) < RECOMMENDATION_LIMIT
                else "recommendation_degraded"
                if fallback_count and not selection_source_counts["agent"]
                else "success"
            )
            if status != "success":
                errors.extend(ranking_fallback_errors)
            self._finish_stage(metrics, status)
            self._start_stage(metrics, "save")
            generated_at = datetime.now(timezone.utc).isoformat()
            try:
                analyses = [
                    self._analysis_builder.build(
                        target,
                        run_id,
                        item,
                        policy_snapshot,
                        analysis_prompt_fingerprint,
                    )
                    for item in accepted
                ]
                analysis_ids = {
                    item.candidate_id: item.analysis_id for item in analyses
                }
                for item in accepted:
                    item.analysis_id = analysis_ids[item.candidate_id]
                metrics["recommendation_analysis_count"] = len(analyses)
            except Exception as error:
                errors.append(f"recommendation analysis: {error}")
                return self._failure(
                    target,
                    username,
                    run_id,
                    "ranking_validation_failed",
                    "结构化Agent分析生成失败，已保留旧榜单",
                    started_at,
                    started_clock,
                    metrics,
                    errors,
                    agent_calls=int(metrics["agent_calls"]),
                )
            previous_board = self._repository.load_board(target)
            board = RecommendationBoard(
                profile_id=target,
                username=username,
                run_id=run_id,
                status=status,
                recommendations=accepted,
                generated_at=generated_at,
                message=(
                    f"榜单降级完成，安全候选池补位 {fallback_count} 条"
                    if status == "recommendation_degraded"
                    else "榜单生成成功"
                    if status == "success"
                    else f"仅生成 {len(accepted)} 条有效推荐"
                ),
                previous_run_id=(
                    previous_board.run_id if previous_board else None
                ),
                revision=(
                    previous_board.revision + 1 if previous_board else 1
                ),
            )
            stage_clock = time.monotonic()
            self._repository.save_board_with_recommendation_analyses(
                board,
                analyses,
                limit=int(config.get("analysis_record_limit") or 500),
            )
    except Exception as error:
        errors.append(str(error))
        return self._failure(
            target,
            username,
            run_id,
            "ranking_save_failed",
            "榜单保存失败，已保留当前画像和旧榜单",
            started_at,
            started_clock,
            metrics,
            errors,
            agent_calls=int(metrics["agent_calls"]),
        )
    metrics["save_ms"] = max(
        0, int((time.monotonic() - stage_clock) * 1000)
    )
    self._finish_stage(metrics, "saved")
    metrics["final_count"] = len(accepted)
    metrics["recommendation_candidate_ids"] = [
        item.candidate_id for item in accepted[:RECOMMENDATION_LIMIT]
    ]
    self._repository.save_adaptive_fingerprints(
        AdaptiveFingerprints(
            profile_id=target,
            source_fingerprint=str(metrics.get("source_fingerprint") or ""),
            preference_fingerprint=str(
                metrics.get("preference_fingerprint") or ""
            ),
            consumption_fingerprint=str(
                metrics.get("consumption_fingerprint") or ""
            ),
            generated_at=generated_at,
        )
    )
    self._append_run(
        target,
        username,
        run_id,
        status,
        started_at,
        started_clock,
        board.message,
        errors,
        metrics,
    )
    logger.info(
        "AgentRank 运行完成 profile_id=%s run_id=%s status=%s recommendations=%s agent_calls=%s",
        target,
        run_id,
        status,
        len(accepted),
        metrics["agent_calls"],
    )
    return RecommendationRunResult(
        profile_id=target,
        username=username,
        run_id=run_id,
        status=status,
        message=board.message,
        final_count=len(accepted),
        agent_calls=int(metrics["agent_calls"]),
        board=board,
    )
