"""推荐评审、文案修正与补选阶段；通过原编排器方法分派。"""

import logging
import time
from typing import Any, Dict, List, Optional, Set
from ..agent_tools.context import RANKING_AGENT_ROLE, build_trusted_context
from ..model.constants import RANKING_OUTPUT_LIMIT, RECOMMENDATION_LIMIT
from ..model.board import RecommendationItem
from .prompt import build_ranking_prompt, build_refill_prompt, effective_persona_prompt
from .validation import AgentOutputError, COPY_REWRITE_REASON_CODES


from .recommendation_state import RankingArtifacts


logger = logging.getLogger(__name__.rsplit(".", 1)[0] + ".recommendation")


async def run_ranking_stage(self, context, config, inputs, retrieval, frozen):
    """调用初决赛或兼容排序协议，保留校验与调用诊断。"""
    target = context.profile_id
    username = context.username
    run_id = context.run_id
    metrics = context.metrics
    errors = context.errors
    playback_snapshot = inputs.playback_snapshot
    policy_snapshot = inputs.policy_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    archive = retrieval.archive
    archived_ids = retrieval.archived_ids
    previous_board_candidate_ids = retrieval.previous_board_candidate_ids
    board_recency_weights = retrieval.board_recency_weights
    candidate_plan = retrieval.candidate_plan
    candidates = frozen.candidates
    disliked_ids = frozen.disliked_ids
    short_term_scores = frozen.short_term_scores
    short_term_summary = frozen.short_term_summary
    self._start_stage(metrics, "ranking")
    subscribed_ids: Set[str] = set()
    ranking_profile = current_profile.to_dict()
    ranking_profile["tags"] = profile_preferences.effective_tags(
        current_profile.tags
    )
    ranking_profile["negative_tags"] = (
        profile_preferences.effective_negative_tags(
            current_profile.negative_tags
        )
    )
    ranking_profile["short_term_preferences"] = short_term_summary
    ranking_profile["retrieval_plan"] = candidate_plan.to_dict()
    trusted_weights = self._trusted_weights(
        config,
        policy_snapshot,
        confirmed_memory,
        profile_preferences,
        playback_snapshot,
    )
    ranking_context = build_trusted_context(
        username=username,
        run_id=run_id,
        candidates=[candidate.to_dict() for candidate in candidates],
        archive_feedback=archive.to_dict(),
        weights=trusted_weights,
        previous_profile=None,
        profile_preferences=profile_preferences.to_dict(),
        playback=playback_snapshot.to_dict(),
        profile=ranking_profile,
        agent_role=RANKING_AGENT_ROLE,
    )

    validation = None
    agent_order: Dict[str, int] = {}
    tournament_validation_drops: List[Dict[str, Any]] = []
    tournament_fallback_candidate_ids: List[str] = []
    base_ranking_prompt = build_ranking_prompt(
        max_recommendations=RANKING_OUTPUT_LIMIT,
        ranking_prompt=str(config.get("ranking_prompt") or ""),
        copy_prompt=str(config.get("copy_prompt") or ""),
        persona_prompt=effective_persona_prompt(
            config.get("persona_preset"),
            config.get("persona_prompt"),
        ),
    )
    analysis_prompt_fingerprint = self._analysis_builder.prompt_fingerprint(
        base_ranking_prompt,
        "",
    )
    ranking_attempt_errors: List[str] = []
    ranking_fallback_reason = ""
    ranking_fallback_errors: List[str] = []
    tournament_protocol = self._uses_tournament_protocol()
    if tournament_protocol:
        tournament = await self._run_tournament(
            profile_id=target,
            run_id=run_id,
            username=username,
            candidates=candidates,
            current_profile=current_profile,
            retrieval_plan=candidate_plan,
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
        validation = tournament.validation
        agent_order.update(tournament.agent_order or {})
        tournament_validation_drops = list(tournament.validation_drops or [])
        tournament_fallback_candidate_ids = list(
            tournament.fallback_candidate_ids or []
        )
        ranking_fallback_reason = tournament.fallback_reason
        ranking_fallback_errors.extend(tournament.errors or ())
        analysis_prompt_fingerprint = (
            self._analysis_builder.prompt_fingerprint(
                tournament.prompt_fingerprint_source,
                "",
            )
        )
    for attempt in (() if tournament_protocol else range(2)):
        prompt = base_ranking_prompt
        if attempt:
            prompt += (
                "\n\n上一次输出未通过严格校验。请在本次独立会话中各读取一次受限工具数据，"
                "这次只返回一个符合既定 schema 的 JSON 对象，禁止代码块、"
                "解释、前后缀或额外字段。"
            )
        call_entry: Optional[Dict[str, Any]] = None
        try:
            metrics["agent_calls"] += 1
            metrics["ranking_agent_calls"] = (
                metrics.get("ranking_agent_calls", 0) + 1
            )
            stage_clock = time.monotonic()
            raw_output = await self._run_agent_role(
                RANKING_AGENT_ROLE, prompt, ranking_context
            )
            call_entry = self._record_agent_provenance(
                metrics,
                RANKING_AGENT_ROLE,
                raw_output,
                stage="ranking",
                attempt=attempt + 1,
                duration_ms=max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                ),
            )
            metrics["agent_ms"] = metrics.get("agent_ms", 0) + max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )
        except Exception as error:
            call_entry = self._record_agent_provenance(
                metrics,
                RANKING_AGENT_ROLE,
                error,
                stage="ranking",
                attempt=attempt + 1,
                duration_ms=max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                ),
            )
            self._finish_agent_provenance(call_entry, "failed", error)
            metrics["agent_ms"] = metrics.get("agent_ms", 0) + max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )
            detail = f"attempt {attempt + 1}: {error}"
            if attempt == 0 and bool(getattr(error, "retryable", False)):
                ranking_attempt_errors.append(detail)
                self._record_retry(metrics, "ranking", attempt + 1, error)
                continue
            ranking_fallback_errors.extend(ranking_attempt_errors)
            ranking_fallback_errors.append(detail)
            ranking_fallback_reason = "ranking_agent_failed"
            logger.warning(
                "AgentRank Agent失败，转安全候选保底 profile_id=%s run_id=%s calls=%s reason=%s",
                target,
                run_id,
                metrics["agent_calls"],
                error,
            )
            break
        try:
            parsed = self._ranking_parser.parse(raw_output)
            validation = self._validator.validate(
                parsed,
                candidates,
                archived_ids,
                subscribed_ids,
                preference_evidence=[
                    *current_profile.tags,
                    *candidate_plan.ranking_tags,
                ],
                playback_samples=playback_snapshot.samples,
                disliked_candidate_ids=disliked_ids,
                policy_snapshot=policy_snapshot,
                confirmed_memory=confirmed_memory,
                profile_preferences=profile_preferences,
                playback_snapshot=playback_snapshot,
            )
            if validation.support_warnings:
                metrics.setdefault("support_warnings", []).extend(
                    validation.support_warnings
                )
            self._finish_agent_provenance(call_entry, "completed")
            break
        except AgentOutputError as error:
            self._finish_agent_provenance(
                call_entry, "validation_failed", error
            )
            detail = f"attempt {attempt + 1}: {error}"
            if attempt == 0:
                ranking_attempt_errors.append(detail)
                self._record_retry(metrics, "ranking", attempt + 1, error)
                continue
            ranking_fallback_errors.extend(ranking_attempt_errors)
            ranking_fallback_errors.append(detail)
            ranking_fallback_reason = "ranking_validation_failed"
            break
        except Exception as error:
            self._finish_agent_provenance(call_entry, "failed", error)
            raise
    if validation is None:
        metrics["ranking_valid_count"] = 0
        metrics["ranking_reserve_count"] = 0
        metrics["validation_drops"] = [
            item["reason"]
            for item in tournament_validation_drops
            if item.get("reason")
        ]
        metrics["validation_drop_details"] = tournament_validation_drops
        accepted: List[RecommendationItem] = []
    else:
        metrics["ranking_valid_count"] = len(validation.accepted)
        metrics["ranking_reserve_count"] = max(
            0, len(validation.accepted) - RECOMMENDATION_LIMIT
        )
        accepted = list(validation.accepted)
        agent_order.update(
            {
                item.candidate_id: index
                for index, item in enumerate(accepted)
            }
        )
        metrics["validation_drops"] = [
            drop.reason for drop in validation.dropped
        ]
        metrics["validation_drop_details"] = [
            {
                "candidate_id": drop.candidate_id,
                "reason": drop.reason,
                "index": drop.index,
            }
            for drop in validation.dropped
        ]

    copy_rewrite_candidate_ids = set()
    return RankingArtifacts(
        validation=validation,
        agent_order=agent_order,
        tournament_protocol=tournament_protocol,
        subscribed_ids=subscribed_ids,
        analysis_prompt_fingerprint=analysis_prompt_fingerprint,
        ranking_fallback_reason=ranking_fallback_reason,
        ranking_fallback_errors=ranking_fallback_errors,
        accepted=accepted,
        base_ranking_prompt=base_ranking_prompt,
        ranking_context=ranking_context,
        copy_rewrite_candidate_ids=copy_rewrite_candidate_ids,
        tournament_fallback_candidate_ids=tournament_fallback_candidate_ids,
    )


async def run_refill_stage(self, context, config, inputs, retrieval, frozen, ranked):
    """仅在兼容排序协议下修正文案并补选，原错误码保持不变。"""
    metrics = context.metrics
    playback_snapshot = inputs.playback_snapshot
    policy_snapshot = inputs.policy_snapshot
    confirmed_memory = inputs.confirmed_memory
    current_profile = inputs.current_profile
    profile_preferences = inputs.profile_preferences
    archived_ids = retrieval.archived_ids
    candidate_plan = retrieval.candidate_plan
    candidates = frozen.candidates
    disliked_ids = frozen.disliked_ids
    validation = ranked.validation
    agent_order = ranked.agent_order
    tournament_protocol = ranked.tournament_protocol
    analysis_prompt_fingerprint = ranked.analysis_prompt_fingerprint
    ranking_fallback_reason = ranked.ranking_fallback_reason
    ranking_fallback_errors = ranked.ranking_fallback_errors
    accepted = ranked.accepted
    base_ranking_prompt = ranked.base_ranking_prompt
    ranking_context = ranked.ranking_context
    copy_rewrite_candidate_ids = ranked.copy_rewrite_candidate_ids
    tournament_fallback_candidate_ids = ranked.tournament_fallback_candidate_ids
    subscribed_ids = ranked.subscribed_ids
    copy_rewrite_candidate_ids = {
        drop.candidate_id
        for drop in (validation.dropped if validation is not None else ())
        if drop.reason in COPY_REWRITE_REASON_CODES
    }
    metrics["copy_rewrite_candidate_count"] = len(
        copy_rewrite_candidate_ids
    )

    if (
        not tournament_protocol
        and validation is not None
        and len(accepted) < RECOMMENDATION_LIMIT
    ):
        trusted_candidate_ids = {
            candidate.candidate_id for candidate in candidates
        }
        refill_feedback = [
            {"candidate_id": drop.candidate_id, "reason": drop.reason}
            for drop in validation.dropped
            if drop.candidate_id in trusted_candidate_ids
        ]
        refill_drop_reasons: List[str] = []
        for refill_attempt in range(1):
            accepted_ids = {item.candidate_id for item in accepted}
            remaining_candidates = [
                candidate
                for candidate in candidates
                if candidate.candidate_id not in accepted_ids
            ]
            if (
                not remaining_candidates
                or len(accepted) >= RECOMMENDATION_LIMIT
            ):
                break
            metrics["refill_attempted"] = True
            if copy_rewrite_candidate_ids:
                metrics["copy_rewrite_attempted"] = True
            metrics["refill_agent_calls"] = refill_attempt + 1
            refill_slots = RECOMMENDATION_LIMIT - len(accepted)
            current_refill_prompt = build_refill_prompt(
                [item.candidate_id for item in accepted],
                refill_slots,
                ranking_prompt=str(config.get("ranking_prompt") or ""),
                copy_prompt=str(config.get("copy_prompt") or ""),
                rejected_candidates=refill_feedback,
                persona_prompt=effective_persona_prompt(
                    config.get("persona_preset"),
                    config.get("persona_prompt"),
                ),
            )
            analysis_prompt_fingerprint = (
                self._analysis_builder.prompt_fingerprint(
                    base_ranking_prompt,
                    current_refill_prompt,
                )
            )
            stage_clock = time.monotonic()
            call_entry: Optional[Dict[str, Any]] = None
            metrics["agent_calls"] += 1
            metrics["ranking_agent_calls"] = (
                metrics.get("ranking_agent_calls", 0) + 1
            )
            try:
                refill_output = await self._run_agent_role(
                    RANKING_AGENT_ROLE,
                    current_refill_prompt,
                    ranking_context,
                )
                call_entry = self._record_agent_provenance(
                    metrics,
                    RANKING_AGENT_ROLE,
                    refill_output,
                    stage="refill",
                    attempt=refill_attempt + 1,
                    duration_ms=max(
                        0,
                        int((time.monotonic() - stage_clock) * 1000),
                    ),
                )
                (
                    refill_parsed,
                    refill_parse_warnings,
                ) = self._ranking_parser.parse_recoverable(refill_output)
                if refill_parse_warnings:
                    metrics.setdefault("refill_parse_warnings", []).extend(
                        refill_parse_warnings
                    )
                refill_validation = self._validator.validate(
                    refill_parsed,
                    remaining_candidates,
                    archived_ids,
                    subscribed_ids,
                    preference_evidence=[
                        *current_profile.tags,
                        *candidate_plan.ranking_tags,
                    ],
                    playback_samples=playback_snapshot.samples,
                    disliked_candidate_ids=disliked_ids,
                    policy_snapshot=policy_snapshot,
                    confirmed_memory=confirmed_memory,
                    profile_preferences=profile_preferences,
                    playback_snapshot=playback_snapshot,
                )
                if refill_validation.support_warnings:
                    metrics.setdefault("support_warnings", []).extend(
                        refill_validation.support_warnings
                    )
                for item in refill_validation.accepted[:refill_slots]:
                    agent_order.setdefault(
                        item.candidate_id, len(agent_order)
                    )
                    accepted.append(item)
                metrics["copy_rewrite_success_count"] = len(
                    copy_rewrite_candidate_ids
                    & {item.candidate_id for item in accepted}
                )
                round_drop_reasons = [
                    drop.reason for drop in refill_validation.dropped
                ]
                refill_drop_reasons.extend(round_drop_reasons)
                metrics["refill_drops"] = refill_drop_reasons
                if (
                    not refill_parsed.recommendations
                    and refill_parse_warnings
                ):
                    self._finish_agent_provenance(
                        call_entry,
                        "validation_failed",
                        "; ".join(refill_parse_warnings),
                    )
                    ranking_fallback_reason = "refill_validation_failed"
                    ranking_fallback_errors.extend(
                        f"refill attempt {refill_attempt + 1}: {warning}"
                        for warning in refill_parse_warnings
                    )
                else:
                    self._finish_agent_provenance(call_entry, "completed")
            except AgentOutputError as error:
                if call_entry is None:
                    call_entry = self._record_agent_provenance(
                        metrics,
                        RANKING_AGENT_ROLE,
                        error,
                        stage="refill",
                        attempt=refill_attempt + 1,
                        duration_ms=max(
                            0,
                            int((time.monotonic() - stage_clock) * 1000),
                        ),
                    )
                    self._finish_agent_provenance(call_entry, "failed", error)
                else:
                    self._finish_agent_provenance(
                        call_entry, "validation_failed", error
                    )
                detail = f"refill attempt {refill_attempt + 1}: {error}"
                ranking_fallback_errors.append(detail)
                ranking_fallback_reason = "refill_validation_failed"
                break
            except Exception as error:
                if call_entry is None:
                    call_entry = self._record_agent_provenance(
                        metrics,
                        RANKING_AGENT_ROLE,
                        error,
                        stage="refill",
                        attempt=refill_attempt + 1,
                        duration_ms=max(
                            0,
                            int((time.monotonic() - stage_clock) * 1000),
                        ),
                    )
                self._finish_agent_provenance(call_entry, "failed", error)
                detail = f"refill attempt {refill_attempt + 1}: {error}"
                ranking_fallback_errors.append(detail)
                ranking_fallback_reason = "refill_agent_failed"
                break
            finally:
                metrics["agent_ms"] = metrics.get("agent_ms", 0) + max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                )

    return RankingArtifacts(
        validation=validation,
        agent_order=agent_order,
        tournament_protocol=tournament_protocol,
        subscribed_ids=subscribed_ids,
        analysis_prompt_fingerprint=analysis_prompt_fingerprint,
        ranking_fallback_reason=ranking_fallback_reason,
        ranking_fallback_errors=ranking_fallback_errors,
        accepted=accepted,
        base_ranking_prompt=base_ranking_prompt,
        ranking_context=ranking_context,
        copy_rewrite_candidate_ids=copy_rewrite_candidate_ids,
        tournament_fallback_candidate_ids=tournament_fallback_candidate_ids,
    )
