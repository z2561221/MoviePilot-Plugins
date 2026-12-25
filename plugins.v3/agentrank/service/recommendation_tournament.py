"""初赛检查点、决赛席位冻结与榜单评审；不反向导入推荐门面。"""

import asyncio
import hashlib
import json
import time
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple
from ..agent_tools.context import FINAL_AGENT_ROLE, PRELIMINARY_AGENT_ROLE, build_trusted_context
from ..agent_tools.schemas import SubmitBatchResultInput
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.board import RecommendationItem
from ..model.judgment import JudgmentBatchCheckpoint, PreliminaryJudgment
from ..model.policy import PolicySnapshot
from .prompt import build_preliminary_prompt, build_final_prompt, effective_persona_prompt
from .tournament import (
    PreliminaryBatch,
    PreliminaryBatchResult,
    judgment_weights_fingerprint,
    partition_preliminary_batches,
    retrieval_fingerprint,
)
from .validation import AgentOutputError
from .recommendation_support import _safe_agent_failure_reason


from .recommendation_state import TournamentFinalists, TournamentOutcome


async def prepare_tournament(
    self, request, *, partition_preliminary_batches,
):
    """并行初赛并冻结合法决赛席位与证据。"""
    profile_id = request.profile_id
    run_id = request.run_id
    username = request.username
    candidates = request.candidates
    current_profile = request.current_profile
    retrieval_plan = request.retrieval_plan
    ranking_profile = request.ranking_profile
    trusted_weights = request.trusted_weights
    policy_snapshot = request.policy_snapshot
    confirmed_memory = request.confirmed_memory
    profile_preferences = request.profile_preferences
    playback_snapshot = request.playback_snapshot
    metrics = request.metrics
    previous_board_candidate_ids = request.previous_board_candidate_ids
    board_recency_weights = request.board_recency_weights
    short_term_scores = request.short_term_scores
    board_recency_weights = dict(board_recency_weights or {})
    short_term_scores = dict(short_term_scores or {})
    profile_fingerprint = str(current_profile.profile_input_fingerprint or "")
    if not profile_fingerprint:
        profile_fingerprint = hashlib.sha256(
            json.dumps(
                current_profile.to_dict(),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
    retrieval_plan_fingerprint = retrieval_fingerprint(retrieval_plan)
    weights_fingerprint = judgment_weights_fingerprint(trusted_weights)
    batches = partition_preliminary_batches(
        candidates,
        profile_fingerprint,
        retrieval_plan_fingerprint,
        weights_fingerprint,
    )
    metrics["preliminary_batch_count"] = len(batches)
    metrics["preliminary_candidate_count"] = len(candidates)
    stage_clock = time.monotonic()
    results = await asyncio.gather(
        *[
            self._run_preliminary_batch(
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
            for batch in batches
        ]
    )
    metrics["preliminary_ms"] = max(
        0, int((time.monotonic() - stage_clock) * 1000)
    )
    results.sort(key=lambda item: item.batch.index)
    metrics["preliminary_batch_statuses"] = [
        {
            "batch_id": item.batch.batch_id,
            "status": item.status,
            "candidate_count": len(item.batch.candidates),
        }
        for item in results
    ]
    metrics["preliminary_cache_hit_count"] = sum(
        item.status in {"cache_hit", "cache_recovered"} for item in results
    )
    metrics["preliminary_failed_count"] = sum(
        item.status == "failed" for item in results
    )
    metrics["judgment_card_cache_hit_count"] = metrics[
        "preliminary_cache_hit_count"
    ]

    finalist_pairs: List[Tuple[Any, Dict[str, Any]]] = []
    processing: Dict[str, Dict[str, Any]] = {}
    tournament_errors: List[str] = []
    safe_fill_count = 0
    for result in results:
        candidate_by_id = {
            item.candidate_id: item for item in result.batch.candidates
        }
        if result.judgments:
            indexed = list(enumerate(result.judgments))
            indexed.sort(
                key=lambda item: (
                    not item[1].advance,
                    -(
                        float(item[1].fit_score)
                        * self._board_recency_factor(
                            item[1].candidate_id,
                            board_recency_weights,
                        )
                    ),
                    -item[1].fit_score,
                    item[0],
                )
            )
            selected = indexed[: result.batch.advance_quota]
            selected_ids = {item.candidate_id for _, item in selected}
            for judgment in result.judgments:
                processing[judgment.candidate_id] = {
                    "batch_id": result.batch.batch_id,
                    "status": result.status,
                    "selected": judgment.candidate_id in selected_ids,
                }
            for _, judgment in selected:
                finalist_pairs.append(
                    (candidate_by_id[judgment.candidate_id], judgment.to_dict())
                )
        else:
            if result.error:
                tournament_errors.append(
                    f"{result.batch.batch_id}: {result.error}"
                )
            filled = self._support_fill_candidates(
                result.batch.candidates,
                result.batch.advance_quota,
                policy_snapshot=policy_snapshot,
                confirmed_memory=confirmed_memory,
                profile_preferences=profile_preferences,
                playback_snapshot=playback_snapshot,
                errors=tournament_errors,
            )
            filled_ids = {candidate.candidate_id for candidate, _ in filled}
            safe_fill_count += len(filled)
            for candidate in result.batch.candidates:
                processing[candidate.candidate_id] = {
                    "batch_id": result.batch.batch_id,
                    "status": "failed",
                    "selected": candidate.candidate_id in filled_ids,
                }
            for candidate, percentage in filled:
                finalist_pairs.append(
                    (
                        candidate,
                        {
                            "candidate_id": candidate.candidate_id,
                            "fit_score": percentage,
                            "positive_evidence": [],
                            "counter_evidence": None,
                            "advance": True,
                            "source": "safe_fill",
                        },
                    )
                )
    evidence_options_by_id: Dict[str, Dict[str, List[Dict[str, str]]]] = {}
    evidence_eligible_ids: Set[str] = set()
    for candidate in candidates:
        try:
            options = self._support_scorer.verified_evidence_options(
                candidate,
                policy_snapshot,
                confirmed_memory,
                profile_preferences,
                playback_snapshot,
            )
        except Exception as error:
            tournament_errors.append(
                f"final evidence {candidate.candidate_id}: "
                f"{_safe_agent_failure_reason(error)}"
            )
            continue
        evidence_options_by_id[candidate.candidate_id] = options
        if len(options.get("positive_evidence_options") or ()) >= 2:
            evidence_eligible_ids.add(candidate.candidate_id)

    eligible_finalist_pairs = [
        pair
        for pair in finalist_pairs
        if pair[0].candidate_id in evidence_eligible_ids
    ]
    selected_finalist_ids = {
        candidate.candidate_id for candidate, _ in eligible_finalist_pairs
    }
    evidence_fill_quota = max(0, len(evidence_eligible_ids) - len(eligible_finalist_pairs))
    evidence_fill = self._support_fill_candidates(
        [
            candidate
            for candidate in candidates
            if candidate.candidate_id in evidence_eligible_ids
            and candidate.candidate_id not in selected_finalist_ids
        ],
        evidence_fill_quota,
        policy_snapshot=policy_snapshot,
        confirmed_memory=confirmed_memory,
        profile_preferences=profile_preferences,
        playback_snapshot=playback_snapshot,
        errors=tournament_errors,
    )
    evidence_fill_pairs = [
        (
            candidate,
            {
                "candidate_id": candidate.candidate_id,
                "fit_score": percentage,
                "positive_evidence": [],
                "counter_evidence": None,
                "advance": True,
                "source": "evidence_fill",
            },
        )
        for candidate, percentage in evidence_fill
    ]
    previous_board_candidate_ids = [
        str(candidate_id or "").strip()
        for candidate_id in (previous_board_candidate_ids or ())
        if str(candidate_id or "").strip()
    ]
    previous_board_id_set = set(previous_board_candidate_ids)
    finalist_pool = [*eligible_finalist_pairs, *evidence_fill_pairs]
    if previous_board_id_set:
        # 上一榜候选是本轮强重复项，更早榜单只按权重衰减，不写负向记忆。
        finalist_pool = [
            *[
                pair
                for pair in finalist_pool
                if pair[0].candidate_id not in previous_board_id_set
            ],
            *[
                pair
                for pair in finalist_pool
                if pair[0].candidate_id in previous_board_id_set
            ],
        ]
    indexed_finalist_pool = list(enumerate(finalist_pool))
    indexed_finalist_pool.sort(
        key=lambda item: (
            -self._board_recency_factor(
                item[1][0].candidate_id,
                board_recency_weights,
            ),
            item[0],
        )
    )
    finalist_pool = [pair for _, pair in indexed_finalist_pool]
    selected_pairs: List[Tuple[Any, Dict[str, Any]]] = []
    selected_ids: Set[str] = set()
    for pair in finalist_pool:
        candidate_id = pair[0].candidate_id
        if candidate_id in selected_ids:
            continue
        selected_pairs.append(pair)
        selected_ids.add(candidate_id)
        if len(selected_pairs) >= 6:
            break
    if len(selected_pairs) < 6:
        for pair in finalist_pool:
            candidate_id = pair[0].candidate_id
            if candidate_id in selected_ids:
                continue
            selected_pairs.append(pair)
            selected_ids.add(candidate_id)
            if len(selected_pairs) >= 6:
                break
    metrics["evidence_eligible_candidate_count"] = len(evidence_eligible_ids)
    metrics["evidence_ineligible_candidate_count"] = (
        len(candidates) - len(evidence_eligible_ids)
    )
    finalist_pairs = selected_pairs[:6]
    finalists = [candidate for candidate, _ in finalist_pairs]
    judgment_cards = [card for _, card in finalist_pairs]
    agent_fit_scores = {
        candidate_id: int(card.get("fit_score"))
        for card in judgment_cards
        if (candidate_id := str(card.get("candidate_id") or "").strip())
        and str(card.get("source") or "").strip() not in {"safe_fill", "evidence_fill"}
        and not isinstance(card.get("fit_score"), bool)
        and isinstance(card.get("fit_score"), int)
        and 0 <= int(card.get("fit_score")) <= 100
    }
    metrics["agent_fit_score_count"] = len(agent_fit_scores)
    used_preliminary_ids = {
        candidate.candidate_id for candidate, _ in eligible_finalist_pairs
    }
    metrics["final_evidence_fill_count"] = sum(
        candidate.candidate_id not in used_preliminary_ids
        for candidate in finalists
    )
    finalist_new_count = sum(
        candidate.candidate_id not in previous_board_id_set
        for candidate in finalists
    )
    available_new_count = sum(
        candidate.candidate_id not in previous_board_id_set
        for candidate in candidates
    )
    minimum_new_items = (
        min(RECOMMENDATION_LIMIT, available_new_count)
        if previous_board_id_set
        else 0
    )
    maximum_previous_items = max(0, RECOMMENDATION_LIMIT - minimum_new_items)
    freshness_status = (
        "not_applicable"
        if not previous_board_id_set
        else "applied"
        if minimum_new_items >= RECOMMENDATION_LIMIT
        else "insufficient_candidates"
    )
    metrics["previous_board_candidate_count"] = len(previous_board_id_set)
    metrics["finalist_previous_candidate_count"] = (
        len(finalists) - finalist_new_count
    )
    metrics["finalist_new_candidate_count"] = finalist_new_count
    metrics["freshness_minimum_new_items"] = minimum_new_items
    metrics["freshness_maximum_previous_items"] = maximum_previous_items
    metrics["freshness_status"] = freshness_status
    metrics["freshness_shortfall_reason"] = (
        "eligible_new_candidates_insufficient"
        if freshness_status == "insufficient_candidates"
        else ""
    )
    expected_count = min(RECOMMENDATION_LIMIT, len(finalists))
    fallback_candidate_ids = [candidate.candidate_id for candidate in finalists]
    final_evidence_options = {
        candidate.candidate_id: evidence_options_by_id[candidate.candidate_id]
        for candidate in finalists
    }
    final_candidate_refs = {
        candidate.candidate_id: f"c{index}"
        for index, candidate in enumerate(finalists, start=1)
    }
    metrics["candidate_preliminary_status"] = processing
    metrics["preliminary_safe_fill_count"] = safe_fill_count
    metrics["finalist_count"] = len(finalists)
    metrics["final_input_fingerprint"] = hashlib.sha256(
        json.dumps(
            {
                "profile_fingerprint": profile_fingerprint,
                "retrieval_fingerprint": retrieval_plan_fingerprint,
                "weights_fingerprint": weights_fingerprint,
                "candidate_ids": [item.candidate_id for item in finalists],
                "judgment_cards": judgment_cards,
                "previous_board_candidate_ids": previous_board_candidate_ids,
                "minimum_new_items": minimum_new_items,
                "short_term_scores": {
                    candidate_id: round(float(short_term_scores[candidate_id]), 6)
                    for candidate_id in sorted(short_term_scores)
                    if candidate_id in {item.candidate_id for item in finalists}
                },
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    metrics["final_input_source"] = (
        "cached_judgments"
        if results
        and all(
            item.status in {"cache_hit", "cache_recovered"}
            for item in results
        )
        else "current_judgments"
    )
    if len(processing) != len(candidates):
        raise RuntimeError("preliminary processing coverage is incomplete")

    return TournamentFinalists(
        finalists=finalists,
        judgment_cards=judgment_cards,
        agent_fit_scores=agent_fit_scores,
        previous_board_candidate_ids=previous_board_candidate_ids,
        previous_board_id_set=previous_board_id_set,
        minimum_new_items=minimum_new_items,
        maximum_previous_items=maximum_previous_items,
        freshness_status=freshness_status,
        expected_count=expected_count,
        fallback_candidate_ids=fallback_candidate_ids,
        final_evidence_options=final_evidence_options,
        final_candidate_refs=final_candidate_refs,
        tournament_errors=tournament_errors,
    )


async def judge_finalists(self, request, prepared):
    """对冻结决赛候选做独立评审，并执行一次严格修正。"""
    run_id = request.run_id
    username = request.username
    candidates = request.candidates
    current_profile = request.current_profile
    retrieval_plan = request.retrieval_plan
    ranking_profile = request.ranking_profile
    trusted_weights = request.trusted_weights
    policy_snapshot = request.policy_snapshot
    confirmed_memory = request.confirmed_memory
    profile_preferences = request.profile_preferences
    playback_snapshot = request.playback_snapshot
    archived_ids = request.archived_ids
    disliked_ids = request.disliked_ids
    subscribed_ids = request.subscribed_ids
    config = request.config
    metrics = request.metrics
    previous_board_candidate_ids = request.previous_board_candidate_ids
    finalists = prepared.finalists
    judgment_cards = prepared.judgment_cards
    agent_fit_scores = prepared.agent_fit_scores
    previous_board_candidate_ids = prepared.previous_board_candidate_ids
    previous_board_id_set = prepared.previous_board_id_set
    minimum_new_items = prepared.minimum_new_items
    maximum_previous_items = prepared.maximum_previous_items
    freshness_status = prepared.freshness_status
    expected_count = prepared.expected_count
    fallback_candidate_ids = prepared.fallback_candidate_ids
    final_evidence_options = prepared.final_evidence_options
    final_candidate_refs = prepared.final_candidate_refs
    tournament_errors = prepared.tournament_errors
    final_context = build_trusted_context(
        username=username,
        run_id=f"{run_id}-final",
        candidates=[item.to_dict() for item in finalists],
        archive_feedback={"entries": []},
        weights=trusted_weights,
        profile=ranking_profile,
        judgment_cards=judgment_cards,
        agent_role=FINAL_AGENT_ROLE,
        submission_constraints={
            "top_n": expected_count,
            "allowed_candidate_ids": fallback_candidate_ids,
            "candidate_refs": final_candidate_refs,
            "evidence_options": final_evidence_options,
            "previous_board_candidate_ids": previous_board_candidate_ids,
            "minimum_new_items": minimum_new_items,
            "maximum_previous_items": maximum_previous_items,
            "freshness_status": freshness_status,
        },
    )
    base_prompt = build_final_prompt(
        copy_prompt=str(config.get("copy_prompt") or ""),
        ranking_prompt=str(config.get("ranking_prompt") or ""),
        persona_prompt=effective_persona_prompt(
            config.get("persona_preset"),
            config.get("persona_prompt"),
        ),
    )
    last_reason = "final_agent_failed"
    last_retry_code = "final_agent_failed"
    last_retry_field = "submission"
    last_drop_feedback: List[Dict[str, Any]] = []
    final_validation_drops: List[Dict[str, Any]] = []
    retry_allowed_candidate_ids = list(fallback_candidate_ids)
    final_stage_clock = time.monotonic()
    for attempt in range(2):
        prompt = base_prompt
        attempt_context = final_context
        if attempt:
            feedback = json.dumps(
                last_drop_feedback,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            retry_options = {
                candidate_id: final_evidence_options.get(candidate_id, {})
                for candidate_id in retry_allowed_candidate_ids
            }
            allowed_ids_text = json.dumps(
                retry_allowed_candidate_ids,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            options_text = json.dumps(
                retry_options,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            prompt += (
                f"\nAGENTRANK_FINAL_RETRY code={last_retry_code} "
                f"field={last_retry_field}. "
                "只修正上一次提交中列出的字段问题，并重新提交完整 Top 5。"
                f"上次校验反馈={feedback}。"
                f"allowed_candidate_ids={allowed_ids_text}。"
                f"allowed_candidate_refs={json.dumps([final_candidate_refs.get(item, '') for item in retry_allowed_candidate_ids], ensure_ascii=False, separators=(',', ':'))}。"
                f"candidate_ref_map={json.dumps({final_candidate_refs.get(item, ''): item for item in retry_allowed_candidate_ids}, ensure_ascii=False, separators=(',', ':'))}。"
                "必须原样保留这些候选短引用及其顺序，禁止新增、替换或重排。"
                f"合法证据选项={options_text}。"
            )
            allowed_id_set = set(retry_allowed_candidate_ids)
            attempt_context = build_trusted_context(
                username=username,
                run_id=f"{run_id}-final-retry",
                candidates=[
                    item.to_dict()
                    for item in finalists
                    if item.candidate_id in allowed_id_set
                ],
                archive_feedback={"entries": []},
                weights=trusted_weights,
                profile=ranking_profile,
                judgment_cards=[
                    card
                    for card in judgment_cards
                    if str(card.get("candidate_id") or "") in allowed_id_set
                ],
                agent_role=FINAL_AGENT_ROLE,
                submission_constraints={
                    "top_n": expected_count,
                    "allowed_candidate_ids": retry_allowed_candidate_ids,
                    "candidate_refs": final_candidate_refs,
                    "evidence_options": retry_options,
                    "previous_board_candidate_ids": previous_board_candidate_ids,
                    "minimum_new_items": minimum_new_items,
                    "maximum_previous_items": maximum_previous_items,
                    "freshness_status": freshness_status,
                },
            )
            metrics["final_retry_count"] = int(
                metrics.get("final_retry_count", 0) or 0
            ) + 1
        stage_clock = time.monotonic()
        metrics["agent_calls"] = int(metrics.get("agent_calls", 0) or 0) + 1
        metrics["final_agent_calls"] = int(
            metrics.get("final_agent_calls", 0) or 0
        ) + 1
        call_entry: Optional[Dict[str, Any]] = None
        try:
            raw = await self._run_agent_role(
                FINAL_AGENT_ROLE, prompt, attempt_context
            )
            duration_ms = max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )
            metrics["agent_ms"] = int(metrics.get("agent_ms", 0) or 0) + duration_ms
            call_entry = self._record_agent_provenance(
                metrics,
                FINAL_AGENT_ROLE,
                raw,
                stage="final",
                attempt=attempt + 1,
                duration_ms=duration_ms,
            )
            parsed = self._ranking_parser.parse(raw)
            validation = self._validator.validate(
                parsed,
                finalists,
                archived_ids,
                subscribed_ids,
                preference_evidence=[
                    *current_profile.tags,
                    *retrieval_plan.ranking_tags,
                ],
                playback_samples=playback_snapshot.samples,
                disliked_candidate_ids=disliked_ids,
                policy_snapshot=policy_snapshot,
                confirmed_memory=confirmed_memory,
                profile_preferences=profile_preferences,
                playback_snapshot=playback_snapshot,
                agent_fit_scores=agent_fit_scores,
            )
            metrics["final_fit_score_count"] = sum(
                item.fit_score is not None for item in validation.accepted
            )
            if len(validation.accepted) != expected_count:
                submitted_candidate_ids = [
                    item.candidate_id for item in parsed.recommendations
                ]
                if (
                    len(submitted_candidate_ids) == expected_count
                    and len(set(submitted_candidate_ids)) == expected_count
                    and set(submitted_candidate_ids).issubset(
                        set(fallback_candidate_ids)
                    )
                ):
                    retry_allowed_candidate_ids = submitted_candidate_ids
                last_drop_feedback = [
                    {
                        "candidate_id": drop.candidate_id,
                        "reason": drop.reason,
                    }
                    for drop in validation.dropped
                ]
                if not last_drop_feedback:
                    last_drop_feedback = [
                        {
                            "candidate_id": "",
                            "reason": "missing_recommendation",
                        }
                    ]
                final_validation_drops.extend(
                    {
                        "attempt": attempt + 1,
                        **item,
                    }
                    for item in last_drop_feedback
                )
                feedback_text = ", ".join(
                    f"{item['candidate_id'] or 'submission'}:{item['reason']}"
                    for item in last_drop_feedback
                )
                raise AgentOutputError(
                    "final board validation failed: " + feedback_text
                )
            accepted_new_count = sum(
                item.candidate_id not in previous_board_id_set
                for item in validation.accepted
            )
            if accepted_new_count < minimum_new_items:
                last_drop_feedback = [
                    {
                        "candidate_id": "",
                        "reason": "previous_board_overlap_exceeded",
                    }
                ]
                final_validation_drops.append(
                    {
                        "attempt": attempt + 1,
                        **last_drop_feedback[0],
                    }
                )
                raise AgentOutputError(
                    "final board validation failed: "
                    "submission:previous_board_overlap_exceeded"
                )
            self._finish_agent_provenance(call_entry, "completed")
            metrics["final_status"] = "success"
            metrics["final_ms"] = max(
                0, int((time.monotonic() - final_stage_clock) * 1000)
            )
            return TournamentOutcome(
                validation=validation,
                agent_order={
                    item.candidate_id: index
                    for index, item in enumerate(validation.accepted)
                },
                fallback_reason="",
                errors=tournament_errors,
                prompt_fingerprint_source=base_prompt,
                validation_drops=final_validation_drops,
                fallback_candidate_ids=fallback_candidate_ids,
            )
        except Exception as error:
            duration_ms = max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )
            error_code = str(getattr(error, "code", "") or "").strip()
            error_field = str(getattr(error, "field", "") or "").strip()
            failure_reason = _safe_agent_failure_reason(error)
            if error_code and error_code not in failure_reason:
                failure_reason = (
                    f"Agent submission failed: {error_code} "
                    f"({error_field or 'submission'})"
                )
            if call_entry is None:
                call_entry = self._record_agent_provenance(
                    metrics,
                    FINAL_AGENT_ROLE,
                    error,
                    stage="final",
                    attempt=attempt + 1,
                    duration_ms=duration_ms,
                )
                metrics["agent_ms"] = int(metrics.get("agent_ms", 0) or 0) + duration_ms
            self._finish_agent_provenance(call_entry, "failed", error)
            tournament_errors.append(
                f"final attempt {attempt + 1}: {failure_reason}"
            )
            if isinstance(error, AgentOutputError):
                last_retry_code = "final_validation_failed"
                last_retry_field = "recommendations"
            elif error_code:
                last_retry_code = error_code
                last_retry_field = error_field or "submission"
                if not last_drop_feedback:
                    last_drop_feedback = [
                        {
                            "candidate_id": "",
                            "reason": f"{last_retry_code} ({last_retry_field})",
                        }
                    ]
            else:
                last_retry_code = "final_agent_failed"
                last_retry_field = "submission"
            last_reason = (
                "final_validation_failed"
                if isinstance(error, AgentOutputError)
                else "final_agent_failed"
            )
    metrics["final_status"] = "failed"
    metrics["final_ms"] = max(
        0, int((time.monotonic() - final_stage_clock) * 1000)
    )
    return TournamentOutcome(
        validation=None,
        agent_order={},
        fallback_reason=last_reason,
        errors=tournament_errors,
        prompt_fingerprint_source=base_prompt,
        validation_drops=final_validation_drops,
        fallback_candidate_ids=fallback_candidate_ids,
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
    """按最终匹配分降序排列；同分保留 Agent 的决赛顺序。"""
    values = list(items or ())
    trusted_order = {
        str(candidate_id): int(index)
        for candidate_id, index in dict(agent_order or {}).items()
    }
    if not preserve_agent_order or not trusted_order:
        ranked = self._ranker.rank(
            values,
            candidates,
            agent_order=trusted_order,
            short_term_scores=None,
        )
    else:
        agent_items = [
            item for item in values if item.candidate_id in trusted_order
        ]
        agent_items.sort(key=lambda item: trusted_order[item.candidate_id])
        fallback_items = [
            item for item in values if item.candidate_id not in trusted_order
        ]
        if fallback_items:
            fallback_items = self._ranker.rank(
                fallback_items,
                candidates,
                short_term_scores=None,
            )
        ranked = [*agent_items, *fallback_items]

    stable_order = {
        id(item): index for index, item in enumerate(ranked)
    }
    ranked.sort(
        key=lambda item: (
            -(item.fit_score if item.fit_score is not None else -1),
            stable_order[id(item)],
        )
    )
    for index, item in enumerate(ranked, start=1):
        item.rank = index
    return ranked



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
    """运行一个初赛批次，成功即持久化，失败后只读同指纹检查点。"""
    cached = self._judgment_store.load(profile_id, batch.idempotency_key)
    if cached is not None:
        return PreliminaryBatchResult(
            batch=batch,
            status="cache_hit",
            judgments=list(cached.judgments),
        )
    context = build_trusted_context(
        username=username,
        run_id=f"{run_id}-{batch.batch_id}",
        candidates=[item.to_dict() for item in batch.candidates],
        archive_feedback={"entries": []},
        weights=trusted_weights,
        profile=ranking_profile,
        agent_role=PRELIMINARY_AGENT_ROLE,
        submission_constraints={"advance_quota": batch.advance_quota},
    )
    call_entry: Optional[Dict[str, Any]] = None
    stage_clock = time.monotonic()
    metrics["agent_calls"] = int(metrics.get("agent_calls", 0) or 0) + 1
    metrics["preliminary_agent_calls"] = int(
        metrics.get("preliminary_agent_calls", 0) or 0
    ) + 1
    try:
        raw = await self._run_agent_role(
            PRELIMINARY_AGENT_ROLE,
            build_preliminary_prompt(),
            context,
        )
        duration_ms = max(0, int((time.monotonic() - stage_clock) * 1000))
        metrics["agent_ms"] = int(metrics.get("agent_ms", 0) or 0) + duration_ms
        call_entry = self._record_agent_provenance(
            metrics,
            PRELIMINARY_AGENT_ROLE,
            raw,
            stage=batch.batch_id,
            attempt=1,
            duration_ms=duration_ms,
        )
        parsed = SubmitBatchResultInput.model_validate_json(str(raw))
        judgments = [
            PreliminaryJudgment.from_dict(item.model_dump(mode="json"))
            for item in parsed.judgments
        ]
        expected_ids = {
            str(item.candidate_id) for item in batch.candidates
        }
        actual_ids = [item.candidate_id for item in judgments]
        if len(actual_ids) != len(set(actual_ids)) or set(actual_ids) != expected_ids:
            raise AgentOutputError(
                "preliminary judgments must cover the exact batch candidate set"
            )
        if sum(item.advance for item in judgments) > batch.advance_quota:
            raise AgentOutputError("preliminary advance quota exceeded")
        checkpoint = JudgmentBatchCheckpoint(
            profile_id=profile_id,
            batch_id=batch.batch_id,
            idempotency_key=batch.idempotency_key,
            profile_fingerprint=profile_fingerprint,
            retrieval_fingerprint=retrieval_plan_fingerprint,
            weights_fingerprint=batch.weights_fingerprint,
            candidate_fingerprint=batch.candidate_fingerprint,
            judgments=judgments,
        )
        saved = self._judgment_store.save(checkpoint)
        self._finish_agent_provenance(call_entry, "completed")
        return PreliminaryBatchResult(
            batch=batch,
            status="agent",
            judgments=list(saved.judgments),
        )
    except Exception as error:
        duration_ms = max(0, int((time.monotonic() - stage_clock) * 1000))
        if call_entry is None:
            call_entry = self._record_agent_provenance(
                metrics,
                PRELIMINARY_AGENT_ROLE,
                error,
                stage=batch.batch_id,
                attempt=1,
                duration_ms=duration_ms,
            )
            metrics["agent_ms"] = int(metrics.get("agent_ms", 0) or 0) + duration_ms
        self._finish_agent_provenance(call_entry, "failed", error)
        cached = self._judgment_store.load(profile_id, batch.idempotency_key)
        if cached is not None:
            return PreliminaryBatchResult(
                batch=batch,
                status="cache_recovered",
                judgments=list(cached.judgments),
                error=_safe_agent_failure_reason(error),
            )
        return PreliminaryBatchResult(
            batch=batch,
            status="failed",
            error=_safe_agent_failure_reason(error),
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
    """只为失败批次补决赛席位，不决定最终 Top 5 顺序。"""
    scored: List[Tuple[int, int, Any, int]] = []
    for index, candidate in enumerate(candidates):
        try:
            result = self._support_scorer.score_candidate(
                candidate,
                policy_snapshot,
                (),
                (),
                confirmed_memory,
                profile_preferences,
                playback_snapshot,
            )
            net_units = int(result.score.net_units)
            percentage = int(result.score.percentage)
        except Exception as error:
            errors.append(
                f"preliminary safe fill {candidate.candidate_id}: "
                f"{_safe_agent_failure_reason(error)}"
            )
            net_units = -(10**18)
            percentage = 0
        scored.append((net_units, -index, candidate, percentage))
    scored.sort(key=lambda item: (-item[0], -item[1], item[2].candidate_id))
    return [
        (candidate, max(0, min(100, percentage)))
        for _, _, candidate, percentage in scored[: max(0, int(quota))]
    ]
