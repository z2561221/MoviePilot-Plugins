"""Executable red gates for AgentRank domain and restricted Agent contracts."""

import ast
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = REPO_ROOT / "plugins.v3" / "agentrank"
if not (PLUGIN_DIR / "__init__.py").is_file():
    mirrored_plugin_dir = (PLUGIN_DIR / "adapter").resolve().parent
    if (mirrored_plugin_dir / "__init__.py").is_file():
        PLUGIN_DIR = mirrored_plugin_dir
EXPECTED_RANKING_TOOL_NAMES = {
    "read_agentrank_candidates",
    "read_agentrank_archive_feedback",
    "read_agentrank_weights",
    "read_agentrank_playback",
}
EXPECTED_FEEDBACK_TOOL_NAMES = {
    "read_agentrank_feedback_event",
    "read_agentrank_analysis",
    "read_agentrank_confirmed_memory",
    "read_agentrank_pending_context",
}
FORBIDDEN_AGENT_CAPABILITIES = {
    "subscribe",
    "subscription_create",
    "write_file",
    "delete_file",
    "system_setting",
    "update_setting",
    "send_message",
    "post_message",
}
FORBIDDEN_V3_HOST_IMPORTS = {
    ("app.db.mediaserver_oper", "*"),
    ("app.db.subscribe_oper", "*"),
    ("app.db.user_oper", "*"),
    ("app.schemas", "MessageChannel"),
    ("app.schemas", "NotificationType"),
    ("app.schemas.types", "MessageChannel"),
    ("app.schemas.types", "NotificationType"),
    ("app.agent", "MoviePilotAgent"),
    ("app.agent", "ReplyMode"),
}
REVIEWED_INTERNAL_IMPORTS = {
    ("app.foundation.identity", "SYSTEM_INTERNAL_USER_ID"),
}


def _source(relative_path: str) -> str:
    path = PLUGIN_DIR / relative_path
    assert path.exists(), f"required contract module is not implemented: {relative_path}"
    return path.read_text(encoding="utf-8")


def _assigned_string_collection(source: str, variable_name: str) -> set[str]:
    tree = ast.parse(source)
    for statement in tree.body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
            continue
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        if not any(isinstance(target, ast.Name) and target.id == variable_name for target in targets):
            continue
        value = ast.literal_eval(statement.value)
        return set(value)
    raise AssertionError(f"{variable_name} must be a module-level literal collection")


def test_v3_host_imports_do_not_use_registered_compatibility_aliases():
    """生产代码不得重新引入宿主已登记的 V3 兼容导入别名。"""
    violations = []
    for path in sorted(PLUGIN_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = str(node.module or "")
                for alias in node.names:
                    if (module, "*") in FORBIDDEN_V3_HOST_IMPORTS or (
                        module,
                        alias.name,
                    ) in FORBIDDEN_V3_HOST_IMPORTS:
                        violations.append(f"{path.relative_to(PLUGIN_DIR)}:{node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if (alias.name, "*") in FORBIDDEN_V3_HOST_IMPORTS:
                        violations.append(f"{path.relative_to(PLUGIN_DIR)}:{node.lineno}")
    assert violations == []


def test_v3_internal_imports_match_symbol_allowlist_and_avoid_host_models():
    """内部宿主导入只能保留有移除条件的系统 Agent 身份常量。"""
    internal_prefixes = (
        "app.application.",
        "app.domain.",
        "app.foundation.",
        "app.adapters.",
        "app.runtime.",
        "app.infrastructure.",
        "app.services.",
    )
    actual = set()
    forbidden = []
    for path in sorted(PLUGIN_DIR.rglob("*.py")):
        relative = path.relative_to(PLUGIN_DIR)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith(internal_prefixes):
                    actual.update((node.module, alias.name) for alias in node.names)
                if node.module.startswith("app.db.models"):
                    forbidden.append(f"{relative}:{node.lineno}")
                if node.module == "app.db" and any(
                    alias.name in {"ScopedSession", "SessionFactory", "AsyncSessionFactory"}
                    for alias in node.names
                ):
                    forbidden.append(f"{relative}:{node.lineno}")
    assert actual == REVIEWED_INTERNAL_IMPORTS
    assert forbidden == []
    compat = _source("host_compat.py")
    assert "338687bee8ed288644e775e408536a5e556a6252" in compat
    assert "稳定 SDK 导出后" in compat
    assert "def get_internal_user_id" in compat
    assert "from ..host_compat import get_internal_user_id" in _source(
        "adapter/agent.py"
    )


def test_api_controller_is_split_by_business_responsibility():
    """控制器门面、HTTP 端点、路由和各业务域必须保持独立模块。"""
    expected = {
        "controller/api.py": "AgentRankApiController",
        "controller/endpoints.py": "AgentRankApiEndpointMixin",
        "controller/routes.py": "build_api_routes",
        "controller/read_api.py": "ReadApiMixin",
        "controller/feedback_api.py": "FeedbackApiMixin",
        "controller/conversation_api.py": "ConversationApiMixin",
        "controller/data_api.py": "DataApiMixin",
        "controller/attribution_api.py": "AttributionApiMixin",
    }
    for relative, symbol in expected.items():
        source = _source(relative)
        assert symbol in source
        assert len(source.splitlines()) <= 600


def test_v3_metadata_version_and_history_are_consistent():
    """V3 入口、插件清单与仓库索引必须共用中文名称和当前版本历史。"""
    from app.plugins.agentrank import AgentRank

    manifest = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    package = json.loads((REPO_ROOT / "package.v3.json").read_text(encoding="utf-8"))[
        "AgentRank"
    ]
    assert package["name"] == manifest["name"] == AgentRank.plugin_name == "榜单中心"
    match = re.search(r'plugin_version\s*=\s*"([^"]+)"', _source("__init__.py"))
    assert match is not None
    version = match.group(1)
    history_key = f"v{version}"
    assert package["version"] == manifest["version"] == version
    assert package["history"][history_key] == manifest["history"][history_key]
    assert package["history"][history_key].startswith("[1]")


def test_v3_market_label_matches_entrypoint_label():
    """市场 labels 与入口 plugin_label 必须一致，避免本地与在线安装标签不同。"""
    package = json.loads((REPO_ROOT / "package.v3.json").read_text(encoding="utf-8"))[
        "AgentRank"
    ]
    match = re.search(r'plugin_label\s*=\s*"([^"]+)"', _source("__init__.py"))
    assert match is not None
    assert package["labels"] == match.group(1)


def test_v3_readme_documents_enablement_gate_and_boundaries():
    """README 必须说明启用硬门禁、配置要点与排障状态。"""
    readme = PLUGIN_DIR / "README.md"
    assert readme.is_file()
    text = readme.read_text(encoding="utf-8")
    for phrase in (
        "Playback Reporting",
        "configuration_error",
        "not_installed",
        "permission_error",
        "emby_unavailable",
        "transient_error",
        "recommendation_incomplete",
        "candidate_pool_size",
        ">= 3.0.0",
    ):
        assert phrase in text


def test_per_user_domain_and_storage_contract_exists():
    """User/run scoped domain records and the storage boundary must be explicit."""
    required_modules = {
        "model/candidate.py": {"Candidate"},
        "model/profile.py": {"UserProfile"},
        "model/retrieval.py": {"RetrievalFilters", "RetrievalPlan"},
        "model/board.py": {"RecommendationBoard"},
        "model/archive.py": {"ArchiveFeedback"},
        "model/run.py": {"RecommendationRun"},
        "storage/repository.py": {"AgentRankRepository"},
    }
    for relative_path, expected_classes in required_modules.items():
        tree = ast.parse(_source(relative_path))
        classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        assert expected_classes <= classes


def test_agent_tool_registry_is_an_exact_read_only_whitelist():
    """榜单与反馈角色分别拥有精确且互不越权的四个只读工具。"""
    source = _source("agent_tools/registry.py")
    ranking_names = _assigned_string_collection(source, "ALLOWED_AGENT_TOOL_NAMES")
    feedback_names = _assigned_string_collection(source, "FEEDBACK_AGENT_TOOL_NAMES")
    assert ranking_names == EXPECTED_RANKING_TOOL_NAMES
    assert feedback_names == EXPECTED_FEEDBACK_TOOL_NAMES
    assert ranking_names.isdisjoint(feedback_names)
    assert "AGENT_TOOL_CLASSES" in source
    assert "FEEDBACK_AGENT_TOOL_CLASSES" in source
    assert "tool_classes_for_role" in source
    assert "tool_names_for_role" in source


def test_subscription_profile_input_chain_is_removed():
    """订阅样本画像服务、模型和编排依赖不得回到生产链。"""
    assert not (PLUGIN_DIR / "service" / "profile_input.py").exists()
    assert not (PLUGIN_DIR / "model" / "subscription.py").exists()
    for relative_path in (
        "service/recommendation.py",
        "service/runtime.py",
        "agent_tools/tools.py",
        "agent_tools/registry.py",
    ):
        source = _source(relative_path)
        for forbidden in (
            "ProfileInputService",
            "ProfileInputResult",
            "SubscriptionSample",
            "read_agentrank_subscriptions",
        ):
            assert forbidden not in source


def test_agent_adapter_is_capture_only_and_never_loads_general_tools():
    """每个角色使用捕获模式并只加载对应的精确工具白名单。"""
    source = _source("adapter/agent.py")
    assert "MoviePilotAgent" in source
    assert "ReplyMode.CAPTURE_ONLY" in source
    assert "ALL_AGENT_TOOL_NAMES" in source
    assert "tool_classes_for_role" in source
    assert "tool_names_for_role" in source
    assert "ToolFactory.get_tools()" not in source
    assert "load_all_tools" not in source
    for forbidden in FORBIDDEN_AGENT_CAPABILITIES:
        assert forbidden not in source.lower()

    assert "async def _create_agent" in source
    assert "async def _initialize_llm" not in source
    assert "LLMHelper.get_llm" not in source
    assert "settings.LLM_PROVIDER" not in source
    assert "_send_agent_tokens_usage_event" not in source
    assert "_json_object_fence.fullmatch" in source
    assert "JSONDecoder().raw_decode" in source
    assert "UsageMiddleware(on_usage=self._record_usage)" in source
    assert "tools=self._initialize_tools()" in source
    for forbidden_graph_extension in (
        "_initialize_mcp_tools",
        "_initialize_subagent_tools",
        "SkillsMiddleware",
        "create_subagent_middlewares",
        "JobsMiddleware",
        "MemoryMiddleware",
    ):
        assert forbidden_graph_extension not in source


def test_agent_tools_take_username_and_run_id_only_from_trusted_context():
    """Tool call schemas must not let the model choose another user or run."""
    source = _source("agent_tools/context.py")
    assert "username" in source
    assert "run_id" in source
    assert "trusted_context" in source
    tools_source = _source("agent_tools/tools.py")
    assert "args_schema" in tools_source
    assert "save_data" not in tools_source
    assert "SubscribeChain" not in tools_source
    assert "post_message" not in tools_source


def test_feedback_decisions_require_confirmation_and_cannot_project_memory():
    """反馈理解只能生成提案或问询，不能直接调用长期记忆投影。"""
    model_source = _source("model/feedback_decision.py")
    proposal_source = _source("service/feedback_proposal.py")
    understanding_source = _source("service/feedback_understanding.py")
    for contract in (
        "class MemoryProposalChange",
        "class MemoryProposal",
        "class PendingQuestionOption",
        "class PendingQuestion",
        "expected_memory_revision",
        "pending_confirmation",
        "allow_custom_answer",
    ):
        assert contract in model_source
    assert "FeedbackProposalService" in understanding_source
    assert ".materialize(" in understanding_source
    assert "propose_memory_change" in proposal_source
    assert "question_draft" in proposal_source
    assert "ask_clarification" not in proposal_source
    assert "Agent 动态问询在一次修复后仍不符合协议" in understanding_source
    for forbidden_write in (
        "project_preference_memory",
        "save_preference_memory",
        "update_config",
        "save_profile",
    ):
        assert forbidden_write not in proposal_source


def test_feedback_response_is_profile_serialized_and_cannot_project_memory():
    """回答与提醒状态机按 profile 串行，且没有长期记忆写能力。"""
    source = _source("service/feedback_response.py")
    runtime_source = _source("service/runtime.py")
    for contract in (
        "class FeedbackResponseService",
        "profile_data_guard",
        "answer_question",
        "supersedes = question.answer_event_id or original.event_id",
        "supersedes=supersedes",
    ):
        assert contract in source
    assert "FeedbackResponseService" in runtime_source
    for removed in (
        "REMINDER_DELAYS",
        "set_reminder",
        "claim_due_reminders",
        "AgentRank.PendingReminders",
        "send_pending_reminders",
    ):
        assert removed not in source
        assert removed not in runtime_source
    for forbidden_write in (
        "project_preference_memory",
        "save_preference_memory",
        "update_config",
        "save_profile",
    ):
        assert forbidden_write not in source


def test_memory_projection_uses_repository_cas_without_agent_side_effects():
    """确认服务只消费已确认提案，并通过仓储事务执行 CAS 投影。"""
    source = _source("service/memory_projection.py")
    repository_source = _source("storage/repository.py")
    memory_store_source = _source("storage/memory_store.py")
    profile_store_source = _source("storage/profile_store.py")
    runtime_source = _source("service/runtime.py")
    for contract in (
        "class MemoryProjectionService",
        "class MemoryConfirmationResult",
        "profile_data_guard",
        "project_memory_proposal",
        "expected_memory_revision",
        "source_event_sequence",
        "projected_memory_item_ids",
        "already_confirmed",
    ):
        assert any(
            contract in module_source
            for module_source in (
                source,
                repository_source,
                memory_store_source,
                profile_store_source,
            )
        )
    assert "expected_revision=current.expected_memory_revision" in memory_store_source
    assert "expected_memory_revision: int" in profile_store_source
    assert "MemoryProjectionService" in runtime_source
    assert "_atomic_raw_update" in repository_source
    for forbidden_capability in (
        "AgentRankAgentAdapter",
        "run_feedback",
        "post_message",
        "SubscribeChain",
        "update_config",
        "save_profile",
        "requests",
    ):
        assert forbidden_capability not in source


def test_runtime_injects_controlled_tmdb_keyword_resolution():
    """运行时通过宿主适配器注入唯一关键词解析，不在 service 直接发 HTTP。"""
    runtime_source = _source("service/runtime.py")
    resolver_source = _source("service/keyword_resolution.py")
    adapter_source = _source("adapter/tmdb_keyword.py")
    assert "ControlledRetrievalPlanResolver" in runtime_source
    assert "TmdbKeywordAdapter().search" in runtime_source
    assert "TmdbApi" not in resolver_source
    assert "TmdbApi" in adapter_source
    assert "requests" not in adapter_source


def test_discovery_provider_contract_has_global_raw_cap_and_recipe_boundary():
    """发现 Provider 必须保留 45 原始上限与 recipe 观测边界。"""
    source = _source("adapter/discovery.py")
    request = _source("adapter/discovery_request.py")
    providers = _source("adapter/discovery_providers.py")
    assert "DEFAULT_RAW_FETCH_LIMIT = 45" in request
    assert "class ProviderRequest" in request
    assert "class MoviePilotProvider" in providers
    assert "request_recipes" in source
    assert "fetch_recommendations" in source
    assert "BeautifulSoup" not in source
    assert "requests.get" not in source


def test_layered_recall_contract_has_fixed_default_quotas_and_minimum_gate():
    """分层召回保留层权重并在排序前执行 10 条门槛。"""
    discovery = _source("adapter/discovery.py")
    candidate = _source("service/candidate.py")
    retrieval = _source("service/recommendation_retrieval.py")
    for layer, quota in {
        '"exact": 25': 25,
        '"relaxed": 10': 10,
        '"adjacent": 5': 5,
        '"public_recommend": 10': 10,
    }.items():
        assert layer in discovery
        assert quota > 0
    assert "def fetch_layered(" in discovery
    assert 'marked["recall_pass"] = recall_pass' in discovery
    assert "DEFAULT_MINIMUM_FROZEN_CANDIDATES = 10" in candidate
    assert "len(candidates) < minimum_frozen_candidates" in retrieval


def test_sidebar_entry_respects_discovery_page_switch():
    """侧栏发现入口必须同时受插件状态和独立开关控制。"""
    source = _source("__init__.py")
    assert 'self._config.get("discovery_page_enabled", True)' in source
