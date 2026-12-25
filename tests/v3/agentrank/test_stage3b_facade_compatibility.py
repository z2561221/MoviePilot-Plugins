"""保护阶段三B 拆解后的门面兼容、子模块无环导入与体积上限。"""

import importlib
from pathlib import Path

from app.plugins.agentrank.service import (
    conversation,
    recommendation,
    telegram_interaction,
    validation,
)
from app.plugins.agentrank.storage import repository

PLUGIN_DIR = Path(__file__).resolve().parents[3] / "plugins.v3" / "agentrank"

SPLIT_SUBMODULES = (
    "app.plugins.agentrank.storage.analysis_store",
    "app.plugins.agentrank.storage.board_store",
    "app.plugins.agentrank.storage.candidate_store",
    "app.plugins.agentrank.storage.conversation_store",
    "app.plugins.agentrank.storage.feedback_store",
    "app.plugins.agentrank.storage.memory_store",
    "app.plugins.agentrank.storage.profile_store",
    "app.plugins.agentrank.service.recommendation_retrieval",
    "app.plugins.agentrank.service.recommendation_tournament",
    "app.plugins.agentrank.service.recommendation_ranking",
    "app.plugins.agentrank.service.recommendation_finalize",
    "app.plugins.agentrank.service.recommendation_state",
    "app.plugins.agentrank.service.validation_common",
    "app.plugins.agentrank.service.validation_evidence",
    "app.plugins.agentrank.service.validation_profile",
    "app.plugins.agentrank.service.conversation_reply",
    "app.plugins.agentrank.service.conversation_context",
    "app.plugins.agentrank.service.conversation_actions",
    "app.plugins.agentrank.service.telegram_pending",
)


def test_split_submodules_import_cleanly():
    """全部拆出的存储与服务子模块均可独立导入，不存在循环依赖。"""
    for module_name in SPLIT_SUBMODULES:
        module = importlib.import_module(module_name)
        assert module.__name__ == module_name


def test_stage3b_facades_keep_compatible_entrypoints():
    """五大核心门面继续保留既有公开与测试依赖的入口与重导出。"""
    for name in (
        "load_board",
        "save_board",
        "load_board_history",
        "load_run_history",
        "load_candidate_snapshot",
        "load_feedback_events",
        "load_preference_memory",
        "load_conversation_records",
        "load_profile",
        "load_playback_snapshot",
        "load_telegram_session",
        "load_telegram_pending_session",
        "load_telegram_retry_session",
        "release_read_caches",
    ):
        assert callable(getattr(repository.AgentRankRepository, name))

    for name in (
        "run",
        "_run_retrieval_stage",
        "_run_candidate_stage",
        "_run_ranking_stage",
        "_run_refill_stage",
        "_validate_ranked_board",
        "_commit_ranked_board",
        "_run_tournament",
    ):
        assert callable(getattr(recommendation.RecommendationOrchestrator, name))

    for name in (
        "is_complete_recommendation_copy",
        "fallback_summary",
        "fallback_reason",
    ):
        assert callable(getattr(validation, name))
    for name in ("validate", "build_fallback_items"):
        assert callable(getattr(validation.RecommendationValidator, name))

    for name in (
        "ConversationError",
        "ConversationCommandDraft",
        "ConversationAgentReply",
        "ConversationReplyParser",
        "ConversationService",
    ):
        assert hasattr(conversation, name)
    for name in ("start", "stop", "snapshot", "status", "send", "retry", "respond_command"):
        assert callable(getattr(conversation.ConversationService, name))

    for name in (
        "start",
        "start_pending",
        "handle_callback",
        "resolve_pending_item",
        "reconcile_pending_sessions",
        "_single_page_payload",
        "_post",
        "_send_pending_card",
        "_edit_session_terminal",
        "_notification_sources",
    ):
        assert callable(getattr(telegram_interaction.TelegramSelectionService, name))


def test_stage3b_facade_line_budgets_prevent_rebloat():
    """拆解后的五大门面文件保持瘦身后的行数上限，防止再次膨胀回巨型单文件。"""
    budgets = {
        "storage/repository.py": 1700,
        "service/recommendation.py": 950,
        "service/validation.py": 700,
        "service/conversation.py": 1050,
        "service/telegram_interaction.py": 800,
    }
    for rel, limit in budgets.items():
        lines = len((PLUGIN_DIR / rel).read_text(encoding="utf-8").splitlines())
        assert lines <= limit, f"{rel} has {lines} lines (budget <= {limit})"
