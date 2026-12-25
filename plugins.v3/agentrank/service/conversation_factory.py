"""组装 API 懒创建路径的 CinePilot Agent 对话服务。"""

from typing import Any

from .conversation import ConversationService
from .prompt import configured_agent_display_name, effective_persona_prompt


def build_conversation_service(plugin: Any, repository: Any) -> ConversationService:
    """延迟加载适配器，沿用运行时配置且不启动后台任务。"""
    from ..adapter.agent import AgentRankAgentAdapter

    return ConversationService(
        repository,
        AgentRankAgentAdapter(),
        plugin=plugin,
        message_limit=int(plugin._config.get("conversation_message_limit") or 200),
        agent_name=configured_agent_display_name(
            plugin._config.get("agent_display_name")
        ),
        persona_prompt=effective_persona_prompt(
            plugin._config.get("persona_preset"),
            plugin._config.get("persona_prompt"),
        ),
    )
