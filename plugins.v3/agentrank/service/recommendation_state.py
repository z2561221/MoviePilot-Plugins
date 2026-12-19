"""推荐阶段的显式交接对象；每轮独立创建，共享原始快照和诊断引用。"""

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class RetrievalArtifacts:
    """检索计划及旧榜单事实。"""

    archive: Any
    archived_ids: Any
    previous_board: Any
    previous_board_candidate_ids: Any
    board_recency_weights: Any
    candidate_plan: Any


@dataclass
class CandidateArtifacts:
    """冻结候选及同一时刻的偏好投影。"""

    candidates: Any
    disliked_ids: Any
    latest_feedback_polarities: Any
    short_term_scores: Any
    short_term_summary: Any
    short_term_signal_keys: Any


@dataclass
class RankingArtifacts:
    """评审输出、补位诊断及提交所需状态。"""

    validation: Any
    agent_order: Any
    tournament_protocol: Any
    subscribed_ids: Any
    analysis_prompt_fingerprint: Any
    ranking_fallback_reason: Any
    ranking_fallback_errors: Any
    accepted: Any
    base_ranking_prompt: Any
    ranking_context: Any
    copy_rewrite_candidate_ids: Any
    tournament_fallback_candidate_ids: Any
    fallback_candidate_ids: set[str] = field(default_factory=set)


@dataclass
class TournamentOutcome:
    """汇总初赛、决赛及安全补位边界。"""

    validation: Any = None
    agent_order: Dict[str, int] = None
    fallback_reason: str = ""
    errors: List[str] = None
    prompt_fingerprint_source: str = ""
    validation_drops: List[Dict[str, Any]] = None
    fallback_candidate_ids: List[str] = None


@dataclass
class TournamentRequest:
    """保留初决赛全部原调用参数，不把运行状态挂到共享编排器。"""

    profile_id: Any
    run_id: Any
    username: Any
    candidates: Any
    current_profile: Any
    retrieval_plan: Any
    ranking_profile: Any
    trusted_weights: Any
    policy_snapshot: Any
    confirmed_memory: Any
    profile_preferences: Any
    playback_snapshot: Any
    archived_ids: Any
    disliked_ids: Any
    subscribed_ids: Any
    config: Any
    metrics: Any
    previous_board_candidate_ids: Any = None
    board_recency_weights: Any = None
    short_term_scores: Any = None


@dataclass
class TournamentFinalists:
    """初赛产出的冻结决赛席位、合法证据与新鲜度约束。"""

    finalists: Any
    judgment_cards: Any
    agent_fit_scores: Any
    previous_board_candidate_ids: Any
    previous_board_id_set: Any
    minimum_new_items: Any
    maximum_previous_items: Any
    freshness_status: Any
    expected_count: Any
    fallback_candidate_ids: Any
    final_evidence_options: Any
    final_candidate_refs: Any
    tournament_errors: Any
