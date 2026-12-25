"""conversation_context 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

from typing import Any, Dict, Mapping, Optional, Sequence, Tuple
from ..agent_tools.context import CONVERSATION_AGENT_ROLE, build_trusted_context
from ..model.conversation import ConversationCommand, ConversationMessage, ConversationThread
from .conversation_reply import ConversationError




def _candidate_data(candidate: Any) -> Dict[str, Any]:
    """投影对话所需的有界作品事实。"""
    raw = candidate.to_dict() if hasattr(candidate, "to_dict") else dict(candidate or {})
    return {
        "candidate_id": str(raw.get("candidate_id") or ""),
        "title": str(raw.get("title") or "")[:160],
        "media_type": str(raw.get("media_type") or "")[:24],
        "year": raw.get("year"),
        "overview": str(raw.get("overview") or "")[:1000],
        "genres": list(raw.get("genres") or ())[:24],
        "actors": list(raw.get("actors") or ())[:12],
        "directors": list(raw.get("directors") or ())[:8],
        "regions": list(raw.get("regions") or ())[:12],
    }

def _playback_data(snapshot: Any) -> Dict[str, Any]:
    """投影最多二十条播放证据并保留来源状态。"""
    if snapshot is None:
        return {"status": "unavailable", "samples": []}
    raw = snapshot.to_dict() if hasattr(snapshot, "to_dict") else dict(snapshot or {})
    samples = list(raw.get("samples") or ())[-20:]
    return {
        "status": str(raw.get("status") or ""),
        "source": str(raw.get("source") or ""),
        "collected_at": str(raw.get("collected_at") or ""),
        "samples": samples,
    }

def _trusted_context(
    self,
    profile_id: str,
    message: ConversationMessage,
    messages: Sequence[ConversationMessage],
    commands: Sequence[ConversationCommand],
) -> Tuple[Any, set[str]]:
    """组装只含当前 profile 可验证事实的对话 Agent 上下文。"""
    board = self._repository.load_board(profile_id)
    board_ids = [item.candidate_id for item in board.recommendations] if board else []
    candidates = []
    if board is not None:
        candidates = [
            self._candidate_data(item)
            for item in self._repository.load_candidate_snapshot(
                board.run_id, profile_id
            )
            if item.candidate_id in board_ids
        ]
    analyses = []
    analysis_ids = set()
    if board is not None:
        visible_ids = {
            item.analysis_id for item in board.recommendations if item.analysis_id
        }
        for analysis in self._repository.load_recommendation_analyses(profile_id):
            if analysis.analysis_id in visible_ids:
                analyses.append(analysis.to_dict())
                analysis_ids.add(analysis.analysis_id)
    memory = self._repository.load_preference_memory(profile_id)
    memory_data = memory.to_dict()
    memory_ids = {
        item.item_id
        for item in memory.items
        if item.status == "active" and not item.tombstone
    }
    playback = self._playback_data(
        self._repository.load_playback_snapshot(profile_id)
    )
    playback_ids = {
        str(item.get("stable_id") or "")
        for item in playback.get("samples") or []
        if isinstance(item, Mapping) and item.get("stable_id")
    }
    proposals = [
        {
            "proposal_id": item.proposal_id,
            "status": item.status,
            "impact_preview": list(item.impact_preview),
        }
        for item in self._repository.load_memory_proposals(profile_id)
        if item.status == "pending_confirmation"
    ][-8:]
    questions = [
        {
            "question_id": item.question_id,
            "status": item.status,
            "question": item.question,
        }
        for item in self._repository.load_pending_questions(profile_id)
        if item.status == "pending"
    ][-8:]
    pending_commands = [
        {
            "command_id": item.command_id,
            "kind": item.kind,
            "preview": item.preview,
        }
        for item in commands
        if item.status == "pending_confirmation"
    ][-8:]
    history = [
        {
            "message_id": item.message_id,
            "role": item.role,
            "content": item.content,
            "status": item.status,
        }
        for item in messages
        if item.status == "completed" and item.message_id != message.message_id
    ][-8:]
    allowed_refs = {
        *[f"candidate:{item}" for item in board_ids],
        *[f"analysis:{item}" for item in analysis_ids],
        *[f"memory:{item}" for item in memory_ids],
        *[f"playback:{item}" for item in playback_ids],
    }
    context = build_trusted_context(
        username=self._scope_token("profile", profile_id),
        run_id=self._scope_token("message", message.message_id),
        candidates=candidates,
        archive_feedback={"entries": []},
        weights={},
        playback=playback,
        agent_role=CONVERSATION_AGENT_ROLE,
        confirmed_memory=memory_data,
        analysis={"items": analyses},
        pending_context={
            "memory_proposals": proposals,
            "questions": questions,
            "commands": pending_commands,
        },
        conversation={
            "thread_id": message.thread_id,
            "current_message": {
                "message_id": message.message_id,
                "content": message.content,
            },
            "recent_messages": history,
        },
    )
    return context, allowed_refs

def _provenance(value: Any) -> Tuple[str, str]:
    """只读取 Agent 适配器允许公开的供应商与模型字段。"""
    raw = getattr(value, "provenance", None)
    provenance = dict(raw) if isinstance(raw, Mapping) else {}
    return (
        str(provenance.get("provider") or "")[:80],
        str(provenance.get("model") or "")[:120],
    )

def _snapshot_data(
    self,
    thread: ConversationThread,
    messages: Sequence[ConversationMessage],
    commands: Sequence[ConversationCommand],
    *,
    created: Optional[bool] = None,
) -> Dict[str, Any]:
    """返回前端可安全展示的完整线程快照。"""
    data = {
        "thread": thread.to_public_dict(),
        "messages": [item.to_public_dict() for item in messages],
        "commands": [item.to_public_dict() for item in commands],
    }
    if created is not None:
        data["created"] = bool(created)
    return data

def snapshot(
    self, profile_id: str, *, actor_id: str = "", mark_read: bool = False
) -> Dict[str, Any]:
    """读取有界对话快照，可用同批消息计算操作者的未读状态。"""
    target = str(profile_id or "").strip()
    actor = str(actor_id or "").strip()
    if actor_id and (not target or not actor):
        raise ConversationError(
            "conversation_actor_required", "无法确认当前操作用户", 403
        )
    thread = self._repository.load_conversation_thread(target)
    messages, commands = (
        self._repository.load_conversation_records(target)
        if thread is not None or actor_id else ([], [])
    )
    data = (
        self._snapshot_data(thread, messages, commands)
        if thread is not None else {"thread": None, "messages": [], "commands": []}
    )
    if actor_id:
        data["status"] = self._status_data(
            target, actor, thread, messages, mark_read=mark_read
        )
    return data

def status(
    self, profile_id: str, *, actor_id: str, mark_read: bool = False
) -> Dict[str, Any]:
    """返回按 MP 用户隔离的未读回复数量与后台处理状态。"""
    target = str(profile_id or "").strip()
    actor = str(actor_id or "").strip()
    if not target or not actor:
        raise ConversationError(
            "conversation_actor_required", "无法确认当前操作用户", 403
        )
    thread = self._repository.load_conversation_thread(target)
    messages, _commands = self._repository.load_conversation_records(target)
    return self._status_data(target, actor, thread, messages, mark_read=mark_read)

def _status_data(
    self,
    target: str,
    actor: str,
    thread: Optional[ConversationThread],
    messages: Sequence[ConversationMessage],
    *,
    mark_read: bool,
) -> Dict[str, Any]:
    """按已读取的消息计算未读状态，保留首次标记与显式已读行为。"""
    assistant_ids = [
        item.message_id
        for item in messages
        if item.role == "assistant" and item.status == "completed"
    ]
    latest = assistant_ids[-1] if assistant_ids else ""
    marker = self._repository.load_conversation_read_marker(target, actor)
    if marker is None:
        self._repository.save_conversation_read_marker(target, actor, latest)
        marker = latest
    if mark_read and marker != latest:
        self._repository.save_conversation_read_marker(target, actor, latest)
        marker = latest
    if marker and marker in assistant_ids:
        unread_count = len(assistant_ids) - assistant_ids.index(marker) - 1
    elif marker:
        unread_count = len(assistant_ids)
    else:
        unread_count = len(assistant_ids)
    return {
        "profile_id": target,
        "thread_revision": int(getattr(thread, "revision", 0) or 0),
        "updated_at": str(getattr(thread, "updated_at", "") or ""),
        "latest_assistant_message_id": latest,
        "unread_count": 0 if mark_read else max(0, unread_count),
        "has_pending": any(
            item.role == "user" and item.status in {"queued", "processing"}
            for item in messages
        ),
    }
