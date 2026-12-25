"""严格对话回复解析、命令草案与稳定错误类型，无宿主副作用。"""

import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Tuple


_SENSITIVE_PSYCHOLOGY_TERMS = (
    "人格",
    "焦虑",
    "孤独",
    "疾病",
    "创伤",
    "抑郁",
    "心理诊断",
    "心理障碍",
)
_INTENTS = frozenset({"read_only", "write_request", "ambiguous"})


class ConversationError(RuntimeError):
    """表示对话或命令不能安全继续。"""

    def __init__(self, code: str, message: str, status_code: int = 409):
        """保存稳定错误码、用户文案和 HTTP 状态码。"""
        self.code = str(code)
        self.message = str(message)
        self.status_code = int(status_code)
        super().__init__(self.message)


@dataclass(frozen=True)
class ConversationCommandDraft:
    """表示通过严格解析但尚未绑定宿主事实的命令草案。"""

    kind: str
    payload: Mapping[str, Any]


@dataclass(frozen=True)
class ConversationAgentReply:
    """表示不含思维链和模型原文的结构化对话回答。"""

    intent: str
    reply: str
    evidence_refs: Tuple[str, ...]
    commands: Tuple[ConversationCommandDraft, ...]
    uncertainties: Tuple[str, ...]


class ConversationReplyParser:
    """严格解析 CinePilot Agent JSON 并拒绝越权命令。"""

    root_keys = frozenset(
        {"intent", "reply", "evidence_refs", "commands", "uncertainties"}
    )
    command_keys = frozenset({"kind", "payload"})

    @staticmethod
    def _text(value: Any, limit: int) -> str:
        """把不可信标量规范为有界单行文本。"""
        return " ".join(str(value or "").split()).strip()[: max(1, int(limit))]

    @classmethod
    def _texts(
        cls, values: Any, *, limit: int, text_limit: int
    ) -> Tuple[str, ...]:
        """解析有界唯一字符串数组。"""
        if not isinstance(values, list):
            raise ConversationError("invalid_agent_output", "Agent 对话输出格式无效", 502)
        result = []
        for value in values:
            if not isinstance(value, str):
                raise ConversationError(
                    "invalid_agent_output", "Agent 对话输出格式无效", 502
                )
            text = " ".join(value.split()).strip()
            if len(text) > text_limit:
                raise ConversationError(
                    "invalid_agent_output", "Agent 对话输出文本超限", 502
                )
            if text and text not in result:
                result.append(text)
            if len(result) > limit:
                raise ConversationError(
                    "invalid_agent_output", "Agent 对话输出数量超限", 502
                )
        return tuple(result)

    @classmethod
    def parse(
        cls, raw: Any, *, allowed_evidence_refs: Iterable[str]
    ) -> ConversationAgentReply:
        """解析单个严格 JSON 对象并验证命令与证据引用。"""
        try:
            value = json.loads(str(raw or ""))
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ConversationError(
                "invalid_agent_output", "Agent 对话输出不是合法 JSON", 502
            ) from error
        if not isinstance(value, Mapping) or set(value) != cls.root_keys:
            raise ConversationError("invalid_agent_output", "Agent 对话输出字段无效", 502)
        intent = cls._text(value.get("intent"), 32)
        raw_reply = value.get("reply")
        reply = " ".join(raw_reply.split()).strip() if isinstance(raw_reply, str) else ""
        if len(reply) > 800:
            raise ConversationError("invalid_agent_output", "Agent 对话回答过长", 502)
        if intent not in _INTENTS or not reply:
            raise ConversationError("invalid_agent_output", "Agent 对话回答不完整", 502)
        if any(term in reply for term in _SENSITIVE_PSYCHOLOGY_TERMS):
            raise ConversationError(
                "unsafe_agent_output", "Agent 对话包含不允许的敏感心理推断", 502
            )
        evidence_refs = cls._texts(
            value.get("evidence_refs"), limit=24, text_limit=160
        )
        allowed = {str(item or "").strip() for item in allowed_evidence_refs or ()}
        if any(item not in allowed for item in evidence_refs):
            raise ConversationError(
                "invalid_evidence_reference", "Agent 对话引用了当前上下文外的证据", 502
            )
        raw_commands = value.get("commands")
        if not isinstance(raw_commands, list) or len(raw_commands) > 3:
            raise ConversationError("invalid_agent_output", "Agent 对话命令数量无效", 502)
        commands = []
        for raw_command in raw_commands:
            if not isinstance(raw_command, Mapping) or set(raw_command) != cls.command_keys:
                raise ConversationError(
                    "invalid_agent_output", "Agent 对话命令格式无效", 502
                )
            kind = cls._text(raw_command.get("kind"), 32)
            payload = raw_command.get("payload")
            if kind not in {"profile_tag", "ignore", "subscribe", "reset_learning"}:
                raise ConversationError(
                    "invalid_agent_command", "Agent 提出了不允许的写操作", 502
                )
            if not isinstance(payload, Mapping):
                raise ConversationError(
                    "invalid_agent_command", "Agent 写操作参数无效", 502
                )
            normalized = dict(payload)
            if kind == "profile_tag":
                if set(normalized) != {"kind", "action", "tag"}:
                    raise ConversationError(
                        "invalid_agent_command", "Agent 标签命令字段无效", 502
                    )
                raw_tag = normalized.get("tag")
                tag = " ".join(raw_tag.split()).strip() if isinstance(raw_tag, str) else ""
                if len(tag) > 20:
                    raise ConversationError(
                        "invalid_agent_command", "Agent 标签命令参数过长", 502
                    )
                normalized = {
                    "kind": cls._text(normalized.get("kind"), 16),
                    "action": cls._text(normalized.get("action"), 16),
                    "tag": tag,
                }
                if (
                    normalized["kind"] not in {"positive", "negative"}
                    or normalized["action"] not in {"add", "remove", "restore"}
                    or not normalized["tag"]
                ):
                    raise ConversationError(
                        "invalid_agent_command", "Agent 标签命令参数无效", 502
                    )
            elif kind in {"ignore", "subscribe"}:
                if set(normalized) != {"candidate_id"}:
                    raise ConversationError(
                        "invalid_agent_command", "Agent 作品命令字段无效", 502
                    )
                raw_candidate_id = normalized.get("candidate_id")
                candidate_id = (
                    " ".join(raw_candidate_id.split()).strip()
                    if isinstance(raw_candidate_id, str)
                    else ""
                )
                if len(candidate_id) > 128:
                    raise ConversationError(
                        "invalid_agent_command", "Agent 候选标识过长", 502
                    )
                if not candidate_id:
                    raise ConversationError(
                        "invalid_agent_command", "Agent 作品命令缺少候选标识", 502
                    )
                normalized = {"candidate_id": candidate_id}
            elif normalized:
                raise ConversationError(
                    "invalid_agent_command", "Agent 重置命令不能包含参数", 502
                )
            commands.append(ConversationCommandDraft(kind=kind, payload=normalized))
        uncertainties = cls._texts(
            value.get("uncertainties"), limit=8, text_limit=240
        )
        if intent == "read_only" and commands:
            raise ConversationError(
                "invalid_agent_command", "只读回答不能包含写操作", 502
            )
        if intent == "write_request" and not commands:
            raise ConversationError(
                "invalid_agent_command", "写操作请求缺少待确认命令", 502
            )
        if intent == "ambiguous" and (commands or not uncertainties):
            raise ConversationError(
                "invalid_agent_output", "含义不明确时必须询问且不能写入", 502
            )
        return ConversationAgentReply(
            intent=intent,
            reply=reply,
            evidence_refs=evidence_refs,
            commands=tuple(commands),
            uncertainties=uncertainties,
        )
