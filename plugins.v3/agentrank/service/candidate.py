"""分轮召回、识别与候选快照冻结。"""

from dataclasses import dataclass, field
import math
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional

from ..adapter.discovery import (
    DiscoveryAdapter,
    DiscoveryFetchResult,
    RawDiscoveredItem as RawDiscoveredItem,
)
from ..model.candidate import (
    Candidate,
    normalize_title_names as normalize_title_names,
    normalize_library_state as normalize_library_state,
    typed_tmdb_candidate_id as typed_tmdb_candidate_id,
)
from ..model.candidate_snapshot import CandidateSnapshot
from ..model.retrieval import RetrievalPlan
from ..storage.repository import AgentRankRepository
from .candidate_filter import CandidateFilter
from .candidate_normalization import CandidateNormalization


DEFAULT_FROZEN_CANDIDATE_TARGET = 15
DEFAULT_MINIMUM_FROZEN_CANDIDATES = 10
DEFAULT_CANDIDATE_SURVIVAL_RATE = 0.5
MIN_INITIAL_RECALL = 20
MAX_INITIAL_RECALL = 30
MIN_SUPPLEMENT_RECALL = 5
MAX_SUPPLEMENT_RECALL = 10
MAX_RAW_RECALL = 150
MAX_RECALL_ROUNDS = 25
MAX_STALLED_RECALL_ROUNDS = 3
RECOGNITION_BATCH_SIZE = 6


@dataclass
class CandidateCollectionResult:
    """表示候选采集结果及来源级错误。"""

    profile_id: str
    run_id: str
    status: str
    candidates: List[Candidate] = field(default_factory=list)
    source_errors: Dict[str, str] = field(default_factory=dict)
    rejected_sources: List[str] = field(default_factory=list)
    rejected_count: int = 0
    fetched_source_counts: Dict[str, int] = field(default_factory=dict)
    accepted_source_counts: Dict[str, int] = field(default_factory=dict)
    request_recipes: List[Dict[str, Any]] = field(default_factory=list)
    layer_counts: Dict[str, int] = field(default_factory=dict)
    exclusion_counts: Dict[str, int] = field(default_factory=dict)
    filter_errors: Dict[str, str] = field(default_factory=dict)
    snapshot: Optional[CandidateSnapshot] = None
    snapshot_error: str = ""
    minimum_frozen_candidates: int = DEFAULT_MINIMUM_FROZEN_CANDIDATES
    timings_ms: Dict[str, int] = field(default_factory=dict)
    processing_counts: Dict[str, int] = field(default_factory=dict)
    survival_rate_used: float = DEFAULT_CANDIDATE_SURVIVAL_RATE
    candidate_survival_rate: float = 0.0


class CandidateCollectionService(CandidateNormalization, CandidateFilter):
    """选择可信字段、合并跨来源身份并先冻结候选池。"""

    def __init__(
        self,
        adapter: DiscoveryAdapter,
        repository: AgentRankRepository,
        media_adapter: Any = None,
        library_adapter: Any = None,
        subscription_adapter: Any = None,
    ):
        """绑定发现读取边界和持久化仓库。"""
        self._adapter = adapter
        self._repository = repository
        self._media_adapter = media_adapter
        self._library_adapter = library_adapter
        self._subscription_adapter = subscription_adapter

    def _recent_survival_rate(self, profile_id: str) -> float:
        """读取最近成功运行的候选存活率，没有历史时使用保守默认值。"""
        try:
            history = self._repository.load_run_history(profile_id)
        except Exception:
            return DEFAULT_CANDIDATE_SURVIVAL_RATE
        for run in history:
            if str(getattr(run, "status", "")) not in {
                "success",
                "recommendation_degraded",
                "recommendation_incomplete",
            }:
                continue
            metrics = dict(getattr(run, "metrics", {}) or {})
            try:
                rate = float(metrics.get("candidate_survival_rate") or 0.0)
            except (TypeError, ValueError):
                continue
            if rate > 0:
                return max(0.1, min(rate, 1.0))
        return DEFAULT_CANDIDATE_SURVIVAL_RATE

    @staticmethod
    def _initial_recall_budget(target: int, survival_rate: float) -> int:
        """按最近存活率计算 20-30 条首批原始召回预算。"""
        estimated = math.ceil(max(1, int(target)) / max(0.1, survival_rate))
        return max(MIN_INITIAL_RECALL, min(estimated, MAX_INITIAL_RECALL))

    @staticmethod
    def _supplement_recall_budget(remaining: int, survival_rate: float) -> int:
        """按剩余缺口计算 5-10 条补充召回预算。"""
        estimated = math.ceil(max(1, int(remaining)) / max(0.1, survival_rate))
        return max(MIN_SUPPLEMENT_RECALL, min(estimated, MAX_SUPPLEMENT_RECALL))

    @staticmethod
    def _merge_fetch_result(
        target: DiscoveryFetchResult,
        incoming: DiscoveryFetchResult,
        recall_round: int,
    ) -> None:
        """汇总多轮召回证据并保留每轮编号。"""
        target.items.extend(incoming.items)
        target.source_errors.update(incoming.source_errors)
        target.rejected_sources.extend(
            source
            for source in incoming.rejected_sources
            if source not in target.rejected_sources
        )
        for source, count in incoming.source_counts.items():
            target.source_counts[source] = target.source_counts.get(source, 0) + count
        for layer, count in incoming.layer_counts.items():
            target.layer_counts[layer] = target.layer_counts.get(layer, 0) + count
        for recipe in incoming.request_recipes:
            marked = dict(recipe)
            marked["recall_round"] = recall_round
            target.request_recipes.append(marked)

    def _recognize_batch(
        self, candidates: Iterable[Candidate]
    ) -> List[Optional[Candidate]]:
        """通过批量适配器识别一批候选并隔离单条预期失败。"""
        items = list(candidates or ())
        if self._media_adapter is None:
            return list(items)
        recognize_many = getattr(self._media_adapter, "recognize_many", None)
        if callable(recognize_many):
            return list(recognize_many(items))
        result: List[Optional[Candidate]] = []
        for candidate in items:
            try:
                result.append(self._media_adapter.recognize(candidate))
            except (TypeError, ValueError, KeyError):
                result.append(None)
        return result

    def enrich_recommendation_sources(self, recommendations: Iterable[Any]) -> None:
        """仅为最终榜单条目按需补齐跨来源按钮所需的媒体 ID。"""
        enrich = getattr(self._media_adapter, "enrich_cross_source_ids", None)
        if not callable(enrich):
            return
        for recommendation in recommendations or ():
            try:
                enrich(recommendation)
            except Exception:
                # 跨来源补全失败不应撤销已经通过校验的推荐。
                continue

    def collect_and_freeze(
        self,
        profile_id: str,
        run_id: str,
        enabled_sources: Mapping[str, Any],
        candidate_limit: int,
        retrieval_plan: Optional[RetrievalPlan] = None,
        raw_limit: Optional[int] = None,
        playback_samples: Optional[Iterable[Any]] = None,
        archived_candidate_ids: Optional[Iterable[str]] = None,
        negative_keywords: Optional[Iterable[str]] = None,
        profile_version: Optional[Mapping[str, Any]] = None,
        disliked_candidate_ids: Optional[Iterable[str]] = None,
        previous_board_candidate_ids: Optional[Iterable[str]] = None,
        exclude_library_candidates: bool = True,
    ) -> CandidateCollectionResult:
        """动态召回并冻结 10-15 条候选；上一榜重复由最终时近权重处理。"""
        playback_samples = list(playback_samples or ())
        target = max(
            DEFAULT_MINIMUM_FROZEN_CANDIDATES,
            min(int(candidate_limit or DEFAULT_FROZEN_CANDIDATE_TARGET), DEFAULT_FROZEN_CANDIDATE_TARGET),
        )
        maximum_raw = min(MAX_RAW_RECALL, max(1, int(raw_limit or MAX_RAW_RECALL)))
        survival_rate = self._recent_survival_rate(profile_id)
        initial_budget = min(
            maximum_raw, self._initial_recall_budget(target, survival_rate)
        )
        timings_ms: Dict[str, int] = {
            "recall": 0,
            "normalize": 0,
            "recognition": 0,
            "filter": 0,
        }
        processing_counts: Dict[str, int] = {
            "raw": 0,
            "normalized": 0,
            "pre_recognition_deduplicated": 0,
            "recognition_input": 0,
            "recognized": 0,
            "post_recognition_deduplicated": 0,
            "candidate_recognition_cache_hit_count": 0,
            "candidate_recognition_cache_miss_count": 0,
            "initial_recall_budget": initial_budget,
            "supplement_recall_count": 0,
            "recognition_batch_count": 0,
            "previous_board_exclusion_count": 0,
        }
        exclusion_counts = {
            "invalid_or_unrecognized": 0,
            "cheap_media_type": 0,
            "cheap_year": 0,
            "watched_completed": 0,
            "library": 0,
            "subscribed": 0,
            "disliked": 0,
            "archived": 0,
            "previous_board": 0,
            "negative_keyword": 0,
        }
        filter_errors: Dict[str, str] = {}
        status_errors: Dict[str, str] = {}
        watched_ids = self._completed_candidate_ids(playback_samples)
        playback_statuses = self._playback_candidate_statuses(playback_samples)
        archived_ids = {
            str(candidate_id or "").strip()
            for candidate_id in archived_candidate_ids or ()
            if str(candidate_id or "").strip()
        }
        disliked_ids = {
            str(candidate_id or "").strip()
            for candidate_id in disliked_candidate_ids or ()
            if str(candidate_id or "").strip()
        }

        try:
            subscribed_ids = self._subscribed_candidate_ids()
        except Exception as error:
            status_errors["subscriptions"] = str(error)
            subscribed_ids = set()

        fetched = DiscoveryFetchResult(raw_limit=maximum_raw)
        pre_recognition_by_id: Dict[str, Candidate] = {}
        recognized_by_id: Dict[str, Candidate] = {}
        candidates: List[Candidate] = []
        rejected_count = 0
        recall_round = 0
        no_new_identity_rounds = 0
        no_new_candidate_rounds = 0
        next_budget = initial_budget
        while (
            not filter_errors
            and len(candidates) < target
            and processing_counts["raw"] < maximum_raw
            and recall_round < MAX_RECALL_ROUNDS
        ):
            recall_round += 1
            accepted_before_round = len(candidates)
            budget = min(next_budget, maximum_raw - processing_counts["raw"])
            stage_clock = time.monotonic()
            if hasattr(self._adapter, "fetch_layered") and (
                retrieval_plan is not None or playback_samples
            ):
                incoming = self._adapter.fetch_layered(
                    enabled_sources,
                    budget,
                    retrieval_plan=retrieval_plan,
                    playback_samples=playback_samples,
                    raw_limit=budget,
                    page=recall_round,
                )
            else:
                incoming = self._adapter.fetch(
                    enabled_sources,
                    budget,
                    retrieval_plan=retrieval_plan,
                    raw_limit=budget,
                )
            timings_ms["recall"] += max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )
            rows = list(incoming.items)[:budget]
            incoming.items = rows
            self._merge_fetch_result(fetched, incoming, recall_round)
            processing_counts["raw"] += len(rows)
            if recall_round > 1:
                processing_counts["supplement_recall_count"] += len(rows)
            if not rows:
                break

            stage_clock = time.monotonic()
            pending: List[Candidate] = []
            new_identity_count = 0
            for raw in self._round_robin(rows):
                try:
                    candidate = self._normalize(raw)
                except (TypeError, ValueError, KeyError):
                    rejected_count += 1
                    exclusion_counts["invalid_or_unrecognized"] += 1
                    continue
                existing = pre_recognition_by_id.get(candidate.candidate_id)
                if existing:
                    self._merge(existing, candidate)
                    processing_counts["pre_recognition_deduplicated"] += 1
                    continue
                pre_recognition_by_id[candidate.candidate_id] = candidate
                new_identity_count += 1
                reason = self._cheap_filter_reason(
                    candidate, retrieval_plan, negative_keywords or ()
                )
                if reason:
                    exclusion_counts[
                        "negative_keyword" if reason == "negative_keyword" else f"cheap_{reason}"
                    ] += 1
                    continue
                pending.append(candidate)
            processing_counts["normalized"] = len(pre_recognition_by_id)
            pending.sort(
                key=lambda item: self._recognition_priority(item, retrieval_plan),
                reverse=True,
            )
            timings_ms["normalize"] += max(
                0, int((time.monotonic() - stage_clock) * 1000)
            )

            while pending and len(candidates) < target and not filter_errors:
                batch = pending[:RECOGNITION_BATCH_SIZE]
                del pending[:RECOGNITION_BATCH_SIZE]
                processing_counts["recognition_batch_count"] += 1
                processing_counts["recognition_input"] += len(batch)
                stage_clock = time.monotonic()
                recognized_items = self._recognize_batch(batch)
                timings_ms["recognition"] += max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                )
                valid_batch: List[Candidate] = []
                for index, source in enumerate(batch):
                    recognized = (
                        recognized_items[index]
                        if index < len(recognized_items)
                        else None
                    )
                    cache_hit = False
                    for value in (source, recognized):
                        metadata = getattr(value, "metadata", None)
                        if isinstance(metadata, dict):
                            cache_hit = (
                                metadata.pop("_recognize_cache_hit", None) is True
                                or cache_hit
                            )
                    count_key = (
                        "candidate_recognition_cache_hit_count"
                        if cache_hit
                        else "candidate_recognition_cache_miss_count"
                    )
                    processing_counts[count_key] += 1
                    try:
                        if recognized is None:
                            raise ValueError("candidate could not be recognized")
                        recognized.candidate_id = self._typed_identity(recognized)
                    except (TypeError, ValueError, KeyError):
                        rejected_count += 1
                        exclusion_counts["invalid_or_unrecognized"] += 1
                        continue
                    existing = recognized_by_id.get(recognized.candidate_id)
                    if existing:
                        self._merge(existing, recognized)
                        processing_counts["post_recognition_deduplicated"] += 1
                        continue
                    recognized_by_id[recognized.candidate_id] = recognized
                    valid_batch.append(recognized)
                processing_counts["recognized"] = len(recognized_by_id)

                stage_clock = time.monotonic()
                try:
                    library_states = self._library_candidate_states(valid_batch)
                except Exception as error:
                    status_errors["library"] = str(error)
                    library_states = {item.candidate_id: None for item in valid_batch}
                if self._library_adapter is not None and any(
                    state is None for state in library_states.values()
                ):
                    status_errors.setdefault("library", "部分候选媒体库状态未知")
                filters = (
                    retrieval_plan.filters
                    if retrieval_plan is not None
                    else None
                )
                for candidate in valid_batch:
                    candidate_id = candidate.candidate_id
                    candidate.metadata.pop("requested_media_type", None)
                    candidate.metadata["in_library"] = library_states.get(candidate_id)
                    candidate.metadata["subscribed"] = candidate_id in subscribed_ids
                    candidate.metadata["watch_status"] = playback_statuses.get(
                        candidate_id, "unwatched"
                    )
                    if (
                        filters
                        and filters.media_types
                        and not self._media_type_matches_filter(
                            candidate,
                            set(filters.media_types),
                            allow_animation_hints=False,
                        )
                    ):
                        exclusion_counts["cheap_media_type"] += 1
                    elif candidate_id in watched_ids:
                        exclusion_counts["watched_completed"] += 1
                    elif (
                        exclude_library_candidates
                        and self._library_adapter is not None
                        and library_states.get(candidate_id) is None
                    ):
                        exclusion_counts["library_unknown"] = exclusion_counts.get("library_unknown", 0) + 1
                    elif exclude_library_candidates and library_states.get(candidate_id) is True:
                        exclusion_counts["library"] += 1
                    elif candidate_id in disliked_ids:
                        exclusion_counts["disliked"] += 1
                    elif candidate_id in archived_ids:
                        exclusion_counts["archived"] += 1
                    elif self._negative_match(candidate, negative_keywords or ()):
                        exclusion_counts["negative_keyword"] += 1
                    else:
                        candidates.append(candidate)
                        if len(candidates) >= target:
                            break
                timings_ms["filter"] += max(
                    0, int((time.monotonic() - stage_clock) * 1000)
                )

            if len(candidates) >= target or processing_counts["raw"] >= maximum_raw:
                break
            legacy_exhausted = (
                getattr(self._adapter, "_source_fetchers", None) is not None
                and len(rows) < budget
            )
            if legacy_exhausted:
                break
            no_new_identity_rounds = (
                no_new_identity_rounds + 1 if new_identity_count == 0 else 0
            )
            no_new_candidate_rounds = (
                no_new_candidate_rounds + 1
                if len(candidates) == accepted_before_round
                else 0
            )
            if (
                no_new_identity_rounds >= MAX_STALLED_RECALL_ROUNDS
                or no_new_candidate_rounds >= MAX_STALLED_RECALL_ROUNDS
            ):
                break
            next_budget = self._supplement_recall_budget(
                target - len(candidates), survival_rate
            )

        for candidate in candidates:
            candidate.metadata.pop("requested_media_type", None)
        processing_counts["recall_round_count"] = recall_round
        processing_counts["no_new_identity_rounds"] = no_new_identity_rounds
        processing_counts["no_new_candidate_rounds"] = no_new_candidate_rounds
        processing_counts["accepted"] = len(candidates)
        processing_counts["previous_board_exclusion_count"] = exclusion_counts[
            "previous_board"
        ]
        processing_counts["early_stop"] = int(len(candidates) >= target)
        current_survival_rate = (
            len(candidates) / processing_counts["raw"]
            if processing_counts["raw"]
            else 0.0
        )

        if status_errors:
            fetched.source_errors.update(status_errors)
        if filter_errors:
            status = "candidate_filter_failed"
        else:
            status = (
                "ready"
                if len(candidates) >= DEFAULT_MINIMUM_FROZEN_CANDIDATES
                else "candidate_insufficient"
            )
        snapshot = None
        snapshot_error = ""
        stage_clock = time.monotonic()
        if not filter_errors:
            source_stats = {
                "fetched_source_counts": dict(fetched.source_counts),
                "accepted_source_counts": self._source_counts(candidates),
                "layer_counts": dict(getattr(fetched, "layer_counts", {}) or {}),
                "source_error_count": len(fetched.source_errors),
            }
            try:
                pending_snapshot = CandidateSnapshot.create(
                    profile_id=profile_id,
                    run_id=run_id,
                    profile_version=(
                        profile_version
                        or {"run_id": run_id, "schema_version": 1}
                    ),
                    retrieval_plan=(
                        retrieval_plan.to_dict() if retrieval_plan is not None else {}
                    ),
                    candidates=candidates,
                    source_stats=source_stats,
                    exclusion_counts=exclusion_counts,
                )
                self._repository.save_candidate_snapshot(pending_snapshot)
                snapshot = self._repository.load_candidate_snapshot_record(
                    run_id, profile_id
                )
                if snapshot is None:
                    raise ValueError("candidate snapshot readback failed")
                candidates = list(snapshot.candidates)
            except Exception as error:
                snapshot_error = str(error)
                status = "candidate_snapshot_failed"
                candidates = []
        timings_ms["snapshot"] = max(
            0, int((time.monotonic() - stage_clock) * 1000)
        )
        return CandidateCollectionResult(
            profile_id=profile_id,
            run_id=run_id,
            status=status,
            candidates=candidates,
            source_errors=fetched.source_errors,
            rejected_sources=fetched.rejected_sources,
            rejected_count=rejected_count,
            fetched_source_counts=dict(fetched.source_counts),
            accepted_source_counts=self._source_counts(candidates),
            request_recipes=list(getattr(fetched, "request_recipes", []) or []),
            layer_counts=dict(getattr(fetched, "layer_counts", {}) or {}),
            exclusion_counts=exclusion_counts,
            filter_errors=filter_errors,
            snapshot=snapshot,
            snapshot_error=snapshot_error,
            minimum_frozen_candidates=min(DEFAULT_MINIMUM_FROZEN_CANDIDATES, target),
            timings_ms=timings_ms,
            processing_counts=processing_counts,
            survival_rate_used=survival_rate,
            candidate_survival_rate=current_survival_rate,
        )
