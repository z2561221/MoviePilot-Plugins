"""Restricted MoviePilotAgent adapter lifecycle and isolation tests."""

import asyncio
import importlib
import json
import sys
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from langchain.agents.middleware.types import ModelRequest


PLUGIN_DIR = Path(__file__).resolve().parents[3] / "plugins.v3" / "agentrank"
PACKAGE_NAME = "agentrank_agent_adapter_test"


class ReplyMode(str, Enum):
    """Minimal host reply-mode stand-in."""

    DISPATCH = "dispatch"
    CAPTURE_ONLY = "capture_only"


class FakeStreamHandler:
    """Capture the stream handler assigned to tools."""


class MoviePilotAgent:
    """Minimal host agent exposing the hooks overridden by AgentRank."""

    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.reply_mode = kwargs.get("replay_mode")
        self._tool_context = {}
        self.stream_handler = FakeStreamHandler()
        self.provider_resolution_calls = 0
        self.recorded_usage = []
        self.usage_events = []

    async def _build_tool_context(self, should_dispatch_reply):
        return {"should_dispatch_reply": should_dispatch_reply, "is_admin": False}

    async def process(self, message):
        self._tool_context.update(await self._build_tool_context(False))
        self.created_tools = self._initialize_tools()
        return "agent-output"

    async def cleanup(self):
        self.cleaned = True

    async def _resolve_llm_runtime_config(self):
        self.provider_resolution_calls += 1
        self._llm_provider_selection = {
            "selected_provider_id": "agenttokens-provider-id",
            "selected_provider_name": "Agent Tokens Provider",
            "provider": "agenttokens-provider",
            "model": "agenttokens-model-id",
            "source": "agenttokens",
        }
        return {
            "provider": "agenttokens-provider",
            "model": "agenttokens-model-id",
            "api_key": "agenttokens-key",
            "base_url": "https://agenttokens.invalid/v1",
            "base_url_preset": "agenttokens-preset",
            "user_agent": "MoviePilot-test",
            "use_proxy": False,
            "thinking_level": "medium",
        }

    async def _initialize_llm(self, streaming=False):
        runtime_config = await self._resolve_llm_runtime_config()
        return await LLMHelper.get_llm(streaming=streaming, **runtime_config)

    def _record_usage(self, usage):
        self.recorded_usage.append(usage)

    def _send_agent_tokens_usage_event(self, *, success, error=None):
        self.usage_events.append({"success": success, "error": error})

    def _sync_model_profile(self, model):
        self.synced_model = model


class LLMHelper:
    """Record the provider configuration resolved by the host Agent."""

    calls = []

    @classmethod
    async def get_llm(cls, **kwargs):
        """Return a deterministic model while preserving call arguments."""
        cls.calls.append(kwargs)
        return "builtin-model"


class MoviePilotTool:
    """Minimal host tool with context setter hooks."""

    def __init__(self, session_id, user_id, **kwargs):
        self._session_id = session_id
        self._user_id = user_id

    def set_message_attr(self, channel=None, source=None, username=None):
        self.message_attr = (channel, source, username)

    def set_stream_handler(self, stream_handler=None):
        self.stream_handler = stream_handler

    def set_agent_context(self, agent_context=None):
        self._agent_context = agent_context


class UsageMiddleware:
    """Minimal host usage middleware retaining the callback contract."""

    def __init__(self, *, on_usage=None):
        self.on_usage = on_usage


created_agent_calls = []


def create_agent(**kwargs):
    """Record the exact graph construction arguments."""
    created_agent_calls.append(kwargs)
    return kwargs


class InMemorySaver:
    """Minimal LangGraph checkpointer stand-in."""


def _install_host_stubs(patch):
    """仅在导入或本文件用例执行期间替换宿主符号，退出后恢复。"""
    replacements = {
        "app.agent.orchestrator": {"MoviePilotAgent": MoviePilotAgent},
        "app.agent.contracts": {"ReplyMode": ReplyMode},
        "app.agent.llm": {"LLMHelper": LLMHelper},
        "app.agent.tools.base": {"MoviePilotTool": MoviePilotTool},
        "app.agent.middleware.usage": {"UsageMiddleware": UsageMiddleware},
        "app.foundation.identity": {"SYSTEM_INTERNAL_USER_ID": "system"},
        "langchain.agents": {"create_agent": create_agent},
        "langgraph.checkpoint.memory": {"InMemorySaver": InMemorySaver},
    }
    for name, attributes in replacements.items():
        module = importlib.import_module(name)
        for attribute, value in attributes.items():
            patch.setattr(module, attribute, value)


@pytest.fixture(autouse=True)
def isolated_host_stubs(monkeypatch):
    """为适配器的延迟导入安装替身，测试结束自动恢复。"""
    _install_host_stubs(monkeypatch)


package = sys.modules.setdefault(PACKAGE_NAME, ModuleType(PACKAGE_NAME))
package.__path__ = [str(PLUGIN_DIR)]

with pytest.MonkeyPatch.context() as import_patch:
    _install_host_stubs(import_patch)
    context_module = importlib.import_module(f"{PACKAGE_NAME}.agent_tools.context")
    registry_module = importlib.import_module(f"{PACKAGE_NAME}.agent_tools.registry")
    adapter_module = importlib.import_module(f"{PACKAGE_NAME}.adapter.agent")

TRUSTED_CONTEXT_KEY = context_module.TRUSTED_CONTEXT_KEY
build_trusted_context = context_module.build_trusted_context
AGENT_TOOL_CLASSES = registry_module.AGENT_TOOL_CLASSES
FEEDBACK_AGENT_TOOL_CLASSES = registry_module.FEEDBACK_AGENT_TOOL_CLASSES
CONVERSATION_AGENT_TOOL_CLASSES = registry_module.CONVERSATION_AGENT_TOOL_CLASSES
PROFILE_AGENT_TOOL_CLASSES = registry_module.PROFILE_AGENT_TOOL_CLASSES
PRELIMINARY_AGENT_TOOL_CLASSES = registry_module.PRELIMINARY_AGENT_TOOL_CLASSES
FINAL_AGENT_TOOL_CLASSES = registry_module.FINAL_AGENT_TOOL_CLASSES
AgentRankAgentAdapter = adapter_module.AgentRankAgentAdapter
RestrictedAgentRankAgent = adapter_module.RestrictedAgentRankAgent


class FakeRunner:
    """Record adapter constructor arguments and optional process failure."""

    instances = []
    fail = False

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.cleaned = False
        self.__class__.instances.append(self)

    async def process(self, prompt):
        self.prompt = prompt
        if self.__class__.fail:
            raise RuntimeError("agent failed")
        return '{"recommendations": []}'

    async def cleanup(self):
        self.cleaned = True


class FakeProfileSubmissionRunner(FakeRunner):
    """模拟模型调用终结工具提交画像，不返回自由文本 JSON。"""

    async def process(self, prompt):
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        collector = self.kwargs["result_collector"]
        if not collector.submitted:
            collector.submit(
                "submit_agentrank_profile_result",
                _profile_submission(),
            )
        return "提交完成"


class FakeMissingSubmissionRunner(FakeRunner):
    """模拟两轮都没有调用终结提交工具。"""

    async def process(self, prompt):
        assert not self.cleaned, "已关闭的宿主 Agent 不得再次执行"
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        return "没有提交"


class FakeJsonSubmissionRunner(FakeRunner):
    """模拟模型返回严格 JSON、但宿主没有执行终结工具。"""

    async def process(self, prompt):
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        return json.dumps(_profile_submission(), ensure_ascii=False)


class FakeRepairSubmissionRunner(FakeRunner):
    """首次提交失败，新 Agent 接续同一会话修正。"""

    async def process(self, prompt):
        assert not self.cleaned, "已关闭的宿主 Agent 不得再次执行"
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        collector = self.kwargs["result_collector"]
        if not self.kwargs.get("submission_only"):
            collector.reject("schema_validation_failed", "profile.summary")
        else:
            collector.submit(
                "submit_agentrank_profile_result",
                _profile_submission(),
            )
        return "工具回合结束"

    def get_session_status(self):
        """返回每个 Agent 对象独立记录的模型调用次数。"""
        return {"model_call_count": 1 if self.kwargs.get("submission_only") else 2}


class FakeFinalRepairSessionRunner(FakeRunner):
    """模拟决赛首次提交池外候选、隔离 repair 会话提交合法候选。"""

    async def process(self, prompt):
        """首次返回池外错误，repair-only 新会话提交当前候选池。"""
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        collector = self.kwargs["result_collector"]
        if not self.kwargs.get("submission_only"):
            collector.reject("candidate_out_of_pool", "candidate_id")
            return "首次提交失败"
        candidate_ids = [
            str(item.get("candidate_id") or "")
            for item in self.kwargs["trusted_context"].candidates
            if isinstance(item, Mapping)
        ][:5]
        collector.submit(
            "submit_agentrank_final_board",
            {
                "recommendations": [
                    {
                        "candidate_id": candidate_id,
                        "reason": "候选事实与用户证据相符。",
                        "summary": "候选事实与用户证据相符。",
                        "match_tags": ["事实"],
                        "positive_evidence": [],
                        "counter_evidence": [],
                    }
                    for candidate_id in candidate_ids
                ]
            },
        )
        return "repair 已提交"


class FakeSchemaErrorResultRunner(FakeRunner):
    """模拟 LangChain 在调用 run 前返回字段化 args_schema 错误。"""

    async def process(self, prompt):
        assert not self.cleaned, "已关闭的宿主 Agent 不得再次执行"
        self.prompt = prompt
        self.prompts = [*getattr(self, "prompts", []), prompt]
        if not self.kwargs.get("submission_only"):
            return {
                "content": (
                    '{"status":"rejected","code":"schema_validation_failed",'
                    '"field":"profile.summary"}'
                )
            }
        self.kwargs["result_collector"].submit(
            "submit_agentrank_profile_result", _profile_submission()
        )
        return "submitted"


class FakeTournamentSubmissionRunner(FakeRunner):
    """按初赛或决赛角色提交对应的临时结构化结果。"""

    async def process(self, prompt):
        self.prompt = prompt
        collector = self.kwargs["result_collector"]
        role = self.kwargs["trusted_context"].agent_role
        candidate_ids = [
            item["candidate_id"]
            for item in self.kwargs["trusted_context"].candidates
        ]
        if role == "preliminary":
            collector.submit(
                "submit_agentrank_batch_result",
                {
                    "judgments": [
                        {
                            "candidate_id": candidate_id,
                            "fit_score": 80,
                            "positive_evidence": [],
                            "counter_evidence": None,
                            "advance": True,
                        }
                        for candidate_id in candidate_ids
                    ]
                },
            )
        else:
            collector.submit(
                "submit_agentrank_final_board",
                {
                    "recommendations": [
                        {
                            "candidate_id": candidate_id,
                            "reason": "候选事实与用户证据相符。",
                            "summary": "密室旧案牵出尘封真相。",
                            "match_tags": ["悬疑"],
                            "positive_evidence": [],
                            "counter_evidence": [],
                        }
                        for candidate_id in candidate_ids[:5]
                    ]
                },
            )
        return "submitted"


class FakeCallbackRunner(FakeRunner):
    """模拟当前宿主仅通过 output_callback 返回捕获文本。"""

    async def process(self, prompt):
        self.prompt = prompt
        self.kwargs["output_callback"]("partial")
        self.kwargs["output_callback"]('{"recommendations": []}')
        return None


class FakeEmptyRunner(FakeRunner):
    """Return only blank process and callback output."""

    async def process(self, prompt):
        """Simulate a completed Agent call without usable text."""
        self.prompt = prompt
        self.kwargs["output_callback"]("   ")
        return "\n\t"


class FakeFencedRunner(FakeRunner):
    """Return one JSON object wrapped by a model-generated code fence."""

    async def process(self, prompt):
        """Simulate a strict payload with only presentation wrapping."""
        self.prompt = prompt
        self.kwargs["output_callback"](
            "```json\n{\"recommendations\": []}\n```"
        )
        return None


class FakeHostErrorRunner(FakeRunner):
    """模拟宿主把执行异常包装成普通文本返回。"""

    async def process(self, prompt):
        """返回 MoviePilot 当前使用的 Agent 失败文案。"""
        self.prompt = prompt
        return "智能助手执行失败: upstream unavailable"


class FakeProseRunner(FakeRunner):
    """模拟模型返回解释性自然语言而不是 JSON。"""

    async def process(self, prompt):
        """返回一段不应进入领域 parser 的自然语言。"""
        self.prompt = prompt
        return "我会先分析这些候选，然后给出推荐。"


class FakeErrorResultWithJsonCallbackRunner(FakeRunner):
    """模拟返回值失败但最终回调已经包含合法 JSON。"""

    async def process(self, prompt):
        """同时提供宿主错误返回值与合法 JSON 回调。"""
        self.prompt = prompt
        self.kwargs["output_callback"]('{"recommendations": []}')
        return "处理消息时发生错误: stale host result"


class FakeStreamBufferRunner(FakeRunner):
    """模拟新版宿主只在 Agent 流式缓冲区保留最终文本。"""

    async def process(self, prompt):
        """写入 `_streamed_output`，但不触发回调且返回空值。"""
        self.prompt = prompt
        self._streamed_output = '{"recommendations": []}'
        return None


class FakeStructuredResultRunner(FakeRunner):
    """模拟宿主把最终文本包装在结构化返回值中。"""

    async def process(self, prompt):
        """返回包含 content 文本槽位的结构化结果。"""
        self.prompt = prompt
        return {"content": '{"recommendations": []}', "metadata": {"ok": True}}


class FakeAgentTokensProvenanceRunner(FakeRunner):
    """模拟 Agent Tokens 接管并夹带不允许持久化的运行字段。"""

    def __init__(self, **kwargs):
        """注入宿主实际选择结果。"""
        super().__init__(**kwargs)
        self._llm_provider_selection = {
            "selected_provider_id": "provider-7",
            "selected_provider_name": "家庭配额",
            "provider": "openai",
            "model": "selection-model",
            "source": "agenttokens",
            "base_url": "https://secret.invalid/v1",
            "api_key": "must-not-persist",
        }

    def get_session_status(self):
        """返回宿主会话实际模型和模型调用次数。"""
        return {
            "model": "gpt-5.1",
            "model_call_count": 3,
            "total_tokens": 900,
            "authorization": "must-not-persist",
        }


class FakeSystemProvenanceRunner(FakeRunner):
    """模拟未被 Agent Tokens 接管的 MoviePilot 系统 LLM。"""

    def __init__(self, **kwargs):
        """注入无 Agent Tokens 身份的系统供应商选择。"""
        super().__init__(**kwargs)
        self._llm_provider_selection = {
            "provider": "openai",
            "model": "configured-model",
            "source": "agent",
            "base_url": "https://system-secret.invalid/v1",
        }

    def get_session_status(self):
        """返回系统会话实际模型。"""
        return {"model": "system-gpt", "model_call_count": 1}


class FakeUnknownProvenanceRunner(FakeRunner):
    """模拟旧宿主无法报告模型和有效调用次数。"""

    def get_session_status(self):
        """返回不完整且类型错误的旧宿主状态。"""
        return {"model_call_count": "not-a-number", "api_key": "hidden"}


def _trusted_context(run_id="run-1", username="alice", agent_role="ranking"):
    return build_trusted_context(
        username,
        run_id,
        [],
        {"entries": []},
        {"weights": {}},
        playback={"source": "playback_reporting", "samples": []},
        agent_role=agent_role,
    )


def _profile_submission():
    """构造适配器 collector 可直接返回的稳定画像结果。"""
    return {
        "profile": {
            "summary": "偏好悬疑电影",
            "tags": ["悬疑"],
            "negative_tags": [],
            "playback_count": 0,
        },
    }


def test_adapter_uses_exact_capture_only_session_and_cleans_success():
    """A successful call uses one private session and always clears resources."""
    FakeRunner.instances.clear()
    FakeRunner.fail = False
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeRunner,
        memory_clearer=lambda session_id, user_id: cleared.append((session_id, user_id)),
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    runner = FakeRunner.instances[-1]
    assert output == '{"recommendations": []}'
    assert runner.kwargs["session_id"] == "__agentrank_ranking_run-1_alice__"
    assert runner.kwargs["replay_mode"] == ReplyMode.CAPTURE_ONLY
    assert runner.kwargs["allow_message_tools"] is False
    assert runner.kwargs["channel"] is None
    assert runner.kwargs["source"] is None
    assert runner.cleaned is True
    assert cleared == [("__agentrank_ranking_run-1_alice__", "system")]


def test_adapter_cleans_agent_and_memory_when_process_fails():
    """Agent exceptions cannot leave a live graph or conversation memory."""
    FakeRunner.instances.clear()
    FakeRunner.fail = True
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeRunner,
        memory_clearer=lambda session_id, user_id: cleared.append((session_id, user_id)),
    )

    try:
        asyncio.run(adapter.run("rank now", _trusted_context("run-2")))
    except RuntimeError as error:
        assert str(error) == "agent failed"
    else:
        raise AssertionError("agent failure was swallowed")

    assert FakeRunner.instances[-1].cleaned is True
    assert cleared == [("__agentrank_ranking_run-2_alice__", "system")]


def test_adapter_uses_capture_callback_when_host_process_returns_none():
    """当前宿主成功路径返回 None 时仍应取得回调中的最终文本。"""
    FakeCallbackRunner.instances.clear()
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeCallbackRunner,
        memory_clearer=lambda session_id, user_id: cleared.append((session_id, user_id)),
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    runner = FakeCallbackRunner.instances[-1]
    assert output == '{"recommendations": []}'
    assert callable(runner.kwargs["output_callback"])
    assert runner.cleaned is True
    assert cleared == [("__agentrank_ranking_run-1_alice__", "system")]


def test_adapter_rejects_blank_process_and_callback_output():
    """Blank host output is a retryable Agent failure, not invalid JSON."""
    FakeEmptyRunner.instances.clear()
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeEmptyRunner,
        memory_clearer=lambda session_id, user_id: cleared.append((session_id, user_id)),
    )

    try:
        asyncio.run(adapter.run("rank now", _trusted_context()))
    except adapter_module.AgentTextUnavailableError as error:
        assert error.retryable is True
    else:
        raise AssertionError("blank Agent output was accepted")

    assert FakeEmptyRunner.instances[-1].cleaned is True
    assert cleared == [("__agentrank_ranking_run-1_alice__", "system")]


def test_adapter_unwraps_only_a_complete_json_object_fence():
    """One full JSON fence is normalized without accepting prose wrappers."""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeFencedRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output == '{"recommendations": []}'


def test_adapter_classifies_host_failure_text_as_retryable_agent_error():
    """宿主失败文案不得伪装成 JSON 校验错误。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeHostErrorRunner,
        memory_clearer=lambda *_: None,
    )

    try:
        asyncio.run(adapter.run("rank now", _trusted_context()))
    except adapter_module.AgentTextUnavailableError as error:
        assert error.retryable is True
        assert "智能助手执行失败" in str(error)
        assert "upstream unavailable" not in str(error)
    else:
        raise AssertionError("host Agent failure text was accepted")


def test_adapter_rejects_prose_as_retryable_agent_error():
    """自然语言不能再落入 JSON parser 形成误导性的校验失败。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeProseRunner,
        memory_clearer=lambda *_: None,
    )

    try:
        asyncio.run(adapter.run("rank now", _trusted_context()))
    except adapter_module.AgentTextUnavailableError as error:
        assert error.retryable is True
        assert str(error) == "Agent did not produce a JSON object"
    else:
        raise AssertionError("prose Agent output was accepted")


def test_adapter_prefers_valid_callback_json_over_host_error_result():
    """返回值与回调冲突时优先采用完整 JSON 对象。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeErrorResultWithJsonCallbackRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output == '{"recommendations": []}'
    assert (
        adapter._normalize_captured_text(
            "结果如下：\n```json\n{\"recommendations\": []}\n```"
        )
        == '{"recommendations": []}'
    )
    assert (
        adapter._normalize_captured_text(
            "```json\n{\"recommendations\": []}\n```\n额外说明"
        )
        == "```json\n{\"recommendations\": []}\n```\n额外说明"
    )
    assert (
        adapter._normalize_captured_text(
            "结果如下：\n{\"recommendations\": []}\n```"
        )
        == '{"recommendations": []}'
    )
    assert (
        adapter._normalize_captured_text(
            '{"recommendations": []}\n{"recommendations": []}'
        )
        == '{"recommendations": []}\n{"recommendations": []}'
    )


def test_adapter_reads_host_streamed_output_when_callback_and_process_are_empty():
    """宿主只保留 `_streamed_output` 时仍应取得最终 JSON。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeStreamBufferRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output == '{"recommendations": []}'


def test_adapter_reads_structured_process_result_text_slot():
    """宿主返回 tuple/dict 等结构化结果时读取明确的文本槽位。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeStructuredResultRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output == '{"recommendations": []}'


def test_adapter_captures_agent_tokens_provenance_without_secrets():
    """Agent Tokens 接管时记录实际模型并严格丢弃秘密字段。"""
    FakeRunner.fail = False
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeAgentTokensProvenanceRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert isinstance(output, adapter_module.AgentExecutionResult)
    assert output == '{"recommendations": []}'
    assert output.provenance == {
        "provider_id": "provider-7",
        "selected_provider_name": "家庭配额",
        "provider": "openai",
        "model": "gpt-5.1",
            "source": "agent_tokens",
            "model_call_count": 3,
            "repair_count": 0,
    }
    serialized = json.dumps(output.provenance, ensure_ascii=False)
    for forbidden in ("base_url", "api_key", "authorization", "must-not-persist"):
        assert forbidden not in serialized


def test_adapter_marks_unmanaged_provider_as_moviepilot_system():
    """没有 Agent Tokens 供应商身份时明确标记 MoviePilot 系统回退。"""
    FakeRunner.fail = False
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeSystemProvenanceRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output.provenance == {
        "provider_id": "",
        "selected_provider_name": "",
        "provider": "openai",
        "model": "system-gpt",
            "source": "moviepilot_system",
            "model_call_count": 1,
            "repair_count": 0,
    }


def test_adapter_uses_safe_unknown_model_for_incomplete_host_status():
    """旧宿主缺少模型元数据时给出安全未知值而不泄漏额外字段。"""
    FakeRunner.fail = False
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeUnknownProvenanceRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(adapter.run("rank now", _trusted_context()))

    assert output.provenance["model"] == "unknown"
    assert output.provenance["model_call_count"] == 0
    assert output.provenance["source"] == "unknown"
    assert set(output.provenance) == {
        "provider_id",
        "selected_provider_name",
        "provider",
        "model",
            "source",
            "model_call_count",
            "repair_count",
        }


def test_profile_role_uses_separate_session_and_terminal_submission():
    """画像角色使用独立 session，并从 collector 取得结构化提交。"""
    FakeProfileSubmissionRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeProfileSubmissionRunner, memory_clearer=lambda *_: None
    )
    trusted = _trusted_context(agent_role="profile")

    output = asyncio.run(adapter.run_profile("profile", trusted))

    assert json.loads(output) == _profile_submission()
    runner = FakeProfileSubmissionRunner.instances[-1]
    assert runner.kwargs["session_id"] == "__agentrank_profile_run-1_alice__"
    assert runner.kwargs["trusted_context"].agent_role == "profile"
    assert len(runner.prompts) == 1


def test_terminal_role_missing_submission_gets_one_short_repair_only():
    """未调用提交工具只在同一会话收到一次短错误，随后明确失败。"""
    FakeMissingSubmissionRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeMissingSubmissionRunner,
        memory_clearer=lambda *_: None,
    )

    try:
        asyncio.run(
            adapter.run_profile("完整画像协议和上下文", _trusted_context(agent_role="profile"))
        )
    except adapter_module.AgentSubmissionUnavailableError as error:
        assert error.code == "submission_required"
        assert error.field == "submission"
        assert error.retryable is False
    else:
        raise AssertionError("missing terminal submission was accepted")

    first, repair = FakeMissingSubmissionRunner.instances
    assert len(first.prompts) == len(repair.prompts) == 1
    assert repair.prompts[0].startswith(
        "AGENTRANK_REPAIR code=submission_required field=submission."
    )
    assert "完整画像协议和上下文" not in repair.prompts[0]
    assert "read_agentrank" not in repair.prompts[0]


def test_terminal_role_recovers_agent_json_through_schema_and_collector():
    """工具调用未落地时，只接收 Agent 自己返回且通过原校验链的 JSON。"""
    FakeJsonSubmissionRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeJsonSubmissionRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(
        adapter.run_profile("profile", _trusted_context(agent_role="profile"))
    )

    assert json.loads(output) == _profile_submission()
    assert output.provenance["repair_count"] == 0
    assert len(FakeJsonSubmissionRunner.instances[-1].prompts) == 1


@pytest.mark.parametrize("valid_payload", [True, False])
def test_terminal_repair_reads_stream_buffer_and_preserves_schema(valid_payload):
    """修正仅有缓冲输出时恢复合法提交，非法 JSON 对象仍然拒绝。"""
    class BufferedRepairRunner(FakeRunner):
        """模拟修正回合返回空值且未发送输出回调的宿主。"""

        instances = []

        async def process(self, prompt):
            """首轮无提交；修正结果只写入当前 Agent 的缓冲区。"""
            self.prompt = prompt
            if self.kwargs.get("submission_only"):
                payload = _profile_submission() if valid_payload else {"profile": None}
                self._streamed_output = json.dumps(payload, ensure_ascii=False)
            return None

    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=BufferedRepairRunner,
        memory_clearer=lambda *args: cleared.append(args),
    )
    trusted = _trusted_context(agent_role="profile")
    if valid_payload:
        output = asyncio.run(adapter.run_profile("profile", trusted))
        assert json.loads(output) == _profile_submission()
        assert output.provenance["repair_count"] == 1
        assert output.provenance["repair_recovered"] is True
    else:
        with pytest.raises(adapter_module.AgentSubmissionUnavailableError):
            asyncio.run(adapter.run_profile("profile", trusted))

    first, repair = BufferedRepairRunner.instances
    assert first is not repair
    assert first.cleaned and repair.cleaned
    assert repair.kwargs["submission_only"] is True
    assert first.kwargs["result_collector"] is repair.kwargs["result_collector"]
    assert cleared == [(first.kwargs["session_id"], "system")]


def test_terminal_role_repairs_one_named_field_with_fresh_agent():
    """新 Agent 接续原会话与收集器，修正成功后清理一次会话记忆。"""
    FakeRepairSubmissionRunner.instances.clear()
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeRepairSubmissionRunner,
        memory_clearer=lambda *args: cleared.append(args),
    )

    output = asyncio.run(
        adapter.run_profile("profile", _trusted_context(agent_role="profile"))
    )

    assert json.loads(output) == _profile_submission()
    assert output.provenance["repair_count"] == 1
    assert output.provenance["repair_recovered"] is True
    assert output.provenance["repair_kind"] == "schema"
    assert output.provenance["model_call_count"] == 3
    first, repair = FakeRepairSubmissionRunner.instances
    assert first is not repair
    assert first.kwargs["session_id"] == repair.kwargs["session_id"]
    assert first.kwargs["trusted_context"] is repair.kwargs["trusted_context"]
    assert first.kwargs["result_collector"] is repair.kwargs["result_collector"]
    assert repair.kwargs["submission_only"] is True
    assert first.cleaned and repair.cleaned
    assert len(first.prompts) == len(repair.prompts) == 1
    assert "code=schema_validation_failed field=profile.summary" in repair.prompts[0]
    assert cleared == [(first.kwargs["session_id"], "system")]


@pytest.mark.parametrize("role", ["profile", "retrieval", "preliminary"])
def test_repair_uses_fresh_agent_for_each_nonfinal_terminal_role(role):
    """各非决赛角色均用新对象执行唯一修正回合，结束后清理共享记忆。"""
    FakeMissingSubmissionRunner.instances.clear()
    cleared = []
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeMissingSubmissionRunner,
        memory_clearer=lambda *args: cleared.append(args),
    )
    trusted = _trusted_context(agent_role=role)
    with pytest.raises(adapter_module.AgentSubmissionUnavailableError):
        asyncio.run(adapter.run("first turn", trusted))

    first, repair = FakeMissingSubmissionRunner.instances
    assert first is not repair
    assert first.cleaned and repair.cleaned
    assert first.kwargs["session_id"] == repair.kwargs["session_id"]
    assert repair.kwargs["trusted_context"] is trusted
    assert first.kwargs["result_collector"] is repair.kwargs["result_collector"]
    assert repair.kwargs["submission_only"] is True
    assert len(first.prompts) == len(repair.prompts) == 1
    assert cleared == [(first.kwargs["session_id"], "system")]


def test_incomplete_cleanup_does_not_start_repair_agent():
    """宿主未完成资源回收时停止修正，避免新旧执行器重叠。"""
    class PendingCleanupRunner(FakeMissingSubmissionRunner):
        """模拟宿主资源尚未收敛的关闭结果。"""

        async def cleanup(self):
            """标记对象已关闭，但报告资源仍待回收。"""
            self.cleaned = True
            return False

    PendingCleanupRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=PendingCleanupRunner, memory_clearer=lambda *_: None
    )
    with pytest.raises(RuntimeError, match="repair cleanup did not complete"):
        asyncio.run(adapter.run_profile("profile", _trusted_context(agent_role="profile")))
    assert len(PendingCleanupRunner.instances) == 1


def test_profile_repair_contains_frozen_evidence_without_session_memory():
    """无渠道会话没有历史时，修正仍携带播放事实、旧画像及提交 schema。"""
    trusted = build_trusted_context(
        "alice", "repair-evidence", [], {}, {}, agent_role="profile",
        playback={"sample_count": 15, "samples": [{"title": "唯一事实"}]},
        previous_profile={"summary": "旧画像"},
        profile_preferences={"custom_tags": ["悬疑"]},
    )
    adapter = AgentRankAgentAdapter(memory_clearer=lambda *_: None)
    encoded = asyncio.run(adapter._repair_evidence(trusted, "session", ["x" * 15000]))
    payload = json.loads(encoded.split("REPAIR_DATA=", 1)[1])
    assert payload["role"] == "profile"
    assert payload["snapshot"]["playback"]["sample_count"] == 15
    assert payload["snapshot"]["playback"]["samples"][0]["title"] == "唯一事实"
    assert payload["snapshot"]["previous_profile"]["summary"] == "旧画像"
    assert payload["snapshot"]["confirmed_preferences"]["custom_tags"] == ["悬疑"]
    assert "profile" in payload["submission_schema"]["properties"]
    assert len(payload["previous_output"]) == 12000
    assert "candidates" not in payload["snapshot"]


def test_terminal_graph_adds_stage_protocol_with_shared_collector():
    """画像图的工具阶段由当前收集器控制，首轮与修正都受约束。"""
    from agentrank_agent_adapter_test.adapter.protocol import AgentRankProtocolMiddleware

    for submission_only in (False, True):
        agent = RestrictedAgentRankAgent(
            trusted_context=_trusted_context(agent_role="profile"),
            session_id="protocol", user_id="system", submission_only=submission_only,
        )
        agent._tool_context.update(asyncio.run(agent._build_tool_context(False)))
        graph = asyncio.run(agent._create_agent())
        protocol = graph["middleware"][1]
        assert isinstance(protocol, AgentRankProtocolMiddleware)
        assert protocol.collector is agent._agentrank_result_collector
        assert protocol.submission_only is submission_only


def test_protocol_switches_from_read_to_submit_and_supports_sync_calls():
    """阶段切换实际改变绑定工具与指定工具名，修正禁止重新读取。"""
    protocol_class = importlib.import_module(f"{PACKAGE_NAME}.adapter.protocol").AgentRankProtocolMiddleware
    collector = SimpleNamespace(expected_tool="submit", context_read=False)
    protocol = protocol_class(collector)
    request = ModelRequest(model="unused", messages=[], tools=[
        SimpleNamespace(name="read"), SimpleNamespace(name="submit")
    ], state={}, runtime=None)
    seen = []

    def record(value):
        """记录同步请求实际暴露的工具。"""
        seen.append(value)
        return "ok"

    assert protocol.wrap_model_call(request, record) == "ok"
    collector.context_read = True
    protocol.wrap_model_call(request, record)
    assert [x.tools[0].name for x in seen] == ["read", "submit"]
    assert seen[1].tool_choice["function"]["name"] == "submit"
    collector.context_read = False
    repair = protocol_class(collector, submission_only=True)
    repair.wrap_model_call(request, record)
    assert seen[-1].tools[0].name == "submit"


def test_protocol_only_falls_back_for_explicit_unsupported_tool_choice():
    """只对未执行的参数拒绝降级一次，网络或其它错误必须向上传播。"""
    protocol_class = importlib.import_module(f"{PACKAGE_NAME}.adapter.protocol").AgentRankProtocolMiddleware
    collector = SimpleNamespace(expected_tool="submit", context_read=True)
    protocol = protocol_class(collector)
    request = ModelRequest(model="unused", messages=[], tools=[SimpleNamespace(name="submit")], state={}, runtime=None)
    seen = []

    class UnsupportedChoice(RuntimeError):
        """模拟供应商明确拒绝 tool_choice 参数。"""
        status_code = 400

    async def handler(value):
        """首次明确拒绝，后续检查工具白名单仍被保留。"""
        seen.append(value)
        if value.tool_choice is not None:
            raise UnsupportedChoice("tool_choice is not supported")
        return "ok"

    assert asyncio.run(protocol.awrap_model_call(request, handler)) == "ok"
    assert len(seen) == 2 and protocol.tool_choice_supported is False
    assert all([tool.name for tool in value.tools] == ["submit"] for value in seen)

    async def network_failure(value):
        """不允许把其它失败冒充能力协商失败。"""
        raise RuntimeError("connection lost")

    with pytest.raises(RuntimeError, match="connection lost"):
        asyncio.run(protocol.awrap_model_call(request, network_failure))


def test_final_candidate_error_rebuilds_submission_only_repair_session():
    """决赛池外候选失败后必须重建只提交工具的新会话。"""
    FakeFinalRepairSessionRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeFinalRepairSessionRunner,
        memory_clearer=lambda *_: None,
    )
    trusted = build_trusted_context(
        "alice",
        "run-final-repair-session",
        [{"candidate_id": f"tmdb:movie:{index}"} for index in range(1, 7)],
        {"entries": []},
        {},
        agent_role="final",
        submission_constraints={
            "allowed_candidate_ids": [f"tmdb:movie:{index}" for index in range(1, 7)],
            "candidate_refs": {
                f"tmdb:movie:{index}": f"c{index}" for index in range(1, 7)
            },
        },
    )

    output = asyncio.run(adapter.run_final("final", trusted))

    assert len(FakeFinalRepairSessionRunner.instances) == 2
    first, repair = FakeFinalRepairSessionRunner.instances
    assert first.kwargs["submission_only"] is False
    assert repair.kwargs["submission_only"] is True
    assert repair.kwargs["session_id"].endswith("_repair")
    assert "placeholder" in repair.prompts[0]
    assert json.loads(output)["recommendations"][0]["candidate_id"] == "tmdb:movie:1"


def test_memory_clear_failure_does_not_skip_later_repair_session_cleanup():
    FakeFinalRepairSessionRunner.instances.clear()
    cleared = []

    def clear_memory(session_id, user_id):
        cleared.append(session_id)
        if not session_id.endswith("_repair"):
            raise RuntimeError("first memory cleanup failed")

    adapter = AgentRankAgentAdapter(
        agent_factory=FakeFinalRepairSessionRunner,
        memory_clearer=clear_memory,
    )
    trusted = build_trusted_context(
        "alice",
        "run-final-repair-cleanup",
        [{"candidate_id": f"tmdb:movie:{index}"} for index in range(1, 7)],
        {"entries": []},
        {},
        agent_role="final",
        submission_constraints={
            "allowed_candidate_ids": [f"tmdb:movie:{index}" for index in range(1, 7)],
            "candidate_refs": {f"tmdb:movie:{index}": f"c{index}" for index in range(1, 7)},
        },
    )

    output = asyncio.run(adapter.run_final("final", trusted))

    assert json.loads(output)["recommendations"][0]["candidate_id"] == "tmdb:movie:1"
    first, repair = FakeFinalRepairSessionRunner.instances
    assert cleared == [first.kwargs["session_id"], repair.kwargs["session_id"]]


def test_adapter_preserves_field_from_host_schema_validation_error():
    """宿主参数预校验错误也只反馈明确字段，不退化为泛化未提交。"""
    FakeSchemaErrorResultRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeSchemaErrorResultRunner,
        memory_clearer=lambda *_: None,
    )

    output = asyncio.run(
        adapter.run_profile("profile", _trusted_context(agent_role="profile"))
    )

    assert json.loads(output) == _profile_submission()
    first, repair = FakeSchemaErrorResultRunner.instances
    assert len(first.prompts) == len(repair.prompts) == 1
    assert "code=schema_validation_failed field=profile.summary" in repair.prompts[0]


def test_preliminary_and_final_adapter_methods_use_terminal_collectors():
    """初赛和决赛方法各自返回 collector 结果并保持角色隔离。"""
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeTournamentSubmissionRunner,
        memory_clearer=lambda *_: None,
    )
    candidates = [
        {"candidate_id": f"tmdb:movie:{index}"}
        for index in range(1, 7)
    ]
    preliminary = build_trusted_context(
        "alice",
        "run-preliminary",
        candidates[:5],
        {"entries": []},
        {},
        agent_role="preliminary",
    )
    final = build_trusted_context(
        "alice",
        "run-final",
        candidates,
        {"entries": []},
        {},
        agent_role="final",
    )

    batch = json.loads(asyncio.run(adapter.run_preliminary("batch", preliminary)))
    board = json.loads(asyncio.run(adapter.run_final("final", final)))

    assert len(batch["judgments"]) == 5
    assert len(board["recommendations"]) == 5
    try:
        asyncio.run(adapter.run_final("wrong", preliminary))
    except ValueError as error:
        assert "final trusted context" in str(error)
    else:
        raise AssertionError("final adapter accepted preliminary context")


def test_feedback_role_uses_separate_session_and_feedback_only_tools():
    """反馈理解角色使用独立 session，且看不到画像和排序工具。"""
    FakeRunner.instances.clear()
    FakeRunner.fail = False
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeRunner, memory_clearer=lambda *_: None
    )
    trusted = _trusted_context(agent_role="feedback")

    output = asyncio.run(adapter.run_feedback("feedback", trusted))

    assert output == '{"recommendations": []}'
    runner = FakeRunner.instances[-1]
    assert runner.kwargs["session_id"] == "__agentrank_feedback_run-1_alice__"
    assert runner.kwargs["trusted_context"].agent_role == "feedback"


def test_conversation_role_uses_separate_session_and_read_only_tools():
    """CinePilot Agent 对话使用独立 session 且只实例化六个只读工具。"""
    FakeRunner.instances.clear()
    adapter = AgentRankAgentAdapter(
        agent_factory=FakeRunner, memory_clearer=lambda *_: None
    )
    trusted = _trusted_context(agent_role="conversation")

    output = asyncio.run(adapter.run_conversation("conversation", trusted))

    assert output == '{"recommendations": []}'
    runner = FakeRunner.instances[-1]
    assert runner.kwargs["session_id"] == "__agentrank_conversation_run-1_alice__"
    assert runner.kwargs["trusted_context"].agent_role == "conversation"

    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_conversation_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=trusted,
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )
    agent._tool_context = {TRUSTED_CONTEXT_KEY: trusted}
    tools = agent._initialize_tools()
    assert tuple(type(tool) for tool in tools) == tuple(
        CONVERSATION_AGENT_TOOL_CLASSES
    )
    assert all(tool.name.startswith("read_agentrank_") for tool in tools)


def test_restricted_agent_injects_context_and_instantiates_exact_tool_classes():
    """The dedicated subclass bypasses the general factory and creates only five tools."""
    trusted = _trusted_context()
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=trusted,
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )

    context = asyncio.run(agent._build_tool_context(False))
    agent._tool_context.update(context)
    tools = agent._initialize_tools()

    assert context[TRUSTED_CONTEXT_KEY] is trusted
    assert context["should_dispatch_reply"] is False
    assert tuple(type(tool) for tool in tools) == tuple(AGENT_TOOL_CLASSES)
    assert {tool.name for tool in tools} == {tool.name for tool in AGENT_TOOL_CLASSES}
    assert all(tool._agent_context is agent._tool_context for tool in tools)
    assert all(tool.message_attr == (None, None, None) for tool in tools)


def test_restricted_profile_agent_instantiates_one_read_and_one_submit_tool():
    """画像 Agent 图只包含最小上下文读取和终结提交。"""
    trusted = _trusted_context(agent_role="profile")
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_profile_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=trusted,
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )

    agent._tool_context.update(asyncio.run(agent._build_tool_context(False)))
    tools = agent._initialize_tools()

    assert tuple(type(tool) for tool in tools) == tuple(PROFILE_AGENT_TOOL_CLASSES)
    assert [tool.name for tool in tools] == [
        "read_agentrank_profile_context",
        "submit_agentrank_profile_result",
    ]


def test_restricted_terminal_agent_repair_exposes_submission_tool_only():
    """repair 回合从工具白名单移除读取工具，只保留终结提交。"""
    trusted = _trusted_context(agent_role="final")
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_final_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=trusted,
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )
    agent._tool_context.update(asyncio.run(agent._build_tool_context(False)))

    agent.enable_submission_only()
    tools = agent._initialize_tools()

    assert [tool.name for tool in tools] == ["submit_agentrank_final_board"]


def test_restricted_feedback_agent_instantiates_only_feedback_read_tools():
    """反馈 Agent 图只包含事件、分析、确认记忆和待确认只读工具。"""
    trusted = _trusted_context(agent_role="feedback")
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_feedback_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=trusted,
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )

    agent._tool_context.update(asyncio.run(agent._build_tool_context(False)))
    tools = agent._initialize_tools()
    graph = asyncio.run(agent._create_agent(streaming=False))

    assert tuple(type(tool) for tool in tools) == tuple(FEEDBACK_AGENT_TOOL_CLASSES)
    assert tuple(tool.name for tool in tools) == (
        "read_agentrank_feedback_event",
        "read_agentrank_analysis",
        "read_agentrank_confirmed_memory",
        "read_agentrank_pending_context",
    )
    assert "CinePilot Agent" in graph["system_prompt"]
    assert "外部 MCP" in graph["system_prompt"]


def test_restricted_agent_builds_graph_with_provider_resolution_and_usage_only():
    """受限图继承宿主 Provider 分配，并且只保留用量统计中间件。"""
    created_agent_calls.clear()
    LLMHelper.calls.clear()
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=_trusted_context(),
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )
    agent._tool_context.update(asyncio.run(agent._build_tool_context(False)))

    graph = asyncio.run(agent._create_agent(streaming=False))

    assert graph is created_agent_calls[-1]
    assert graph["model"] == "builtin-model"
    assert agent.provider_resolution_calls == 1
    assert RestrictedAgentRankAgent._initialize_llm is MoviePilotAgent._initialize_llm
    assert LLMHelper.calls == [
        {
            "streaming": False,
            "provider": "agenttokens-provider",
            "model": "agenttokens-model-id",
            "api_key": "agenttokens-key",
            "base_url": "https://agenttokens.invalid/v1",
            "base_url_preset": "agenttokens-preset",
            "user_agent": "MoviePilot-test",
            "use_proxy": False,
            "thinking_level": "medium",
        }
    ]
    assert tuple(tool.name for tool in graph["tools"]) == tuple(
        tool.name for tool in AGENT_TOOL_CLASSES
    )
    assert len(graph["middleware"]) == 1
    usage_middleware = graph["middleware"][0]
    assert isinstance(usage_middleware, UsageMiddleware)
    usage_middleware.on_usage({"total_tokens": 42})
    assert agent.recorded_usage == [{"total_tokens": 42}]
    assert "四个只读工具" in graph["system_prompt"]
    assert isinstance(graph["checkpointer"], InMemorySaver)


def test_restricted_agent_inherits_agent_tokens_usage_broadcast():
    """AgentRank 必须继承宿主的 Agent Tokens 用量广播。"""
    agent = RestrictedAgentRankAgent(
        session_id="__agentrank_run-1_alice__",
        user_id="system",
        username="alice",
        trusted_context=_trusted_context(),
        replay_mode=ReplyMode.CAPTURE_ONLY,
        allow_message_tools=False,
    )

    assert (
        RestrictedAgentRankAgent._send_agent_tokens_usage_event
        is MoviePilotAgent._send_agent_tokens_usage_event
    )
    agent._send_agent_tokens_usage_event(success=True)
    agent._send_agent_tokens_usage_event(success=False, error="failed")
    assert agent.usage_events == [
        {"success": True, "error": None},
        {"success": False, "error": "failed"},
    ]


def test_session_scope_rejects_separator_injection():
    """Untrusted usernames and run IDs cannot alter the private session namespace."""
    adapter = AgentRankAgentAdapter(agent_factory=FakeRunner, memory_clearer=lambda *_: None)
    bad_context = _trusted_context(run_id="run/escape", username="alice")

    try:
        asyncio.run(adapter.run("rank", bad_context))
    except ValueError as error:
        assert "session scope" in str(error)
    else:
        raise AssertionError("unsafe session scope was accepted")
