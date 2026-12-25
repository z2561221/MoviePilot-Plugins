"""conversation_store 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

from datetime import datetime, timezone
from typing import Any, Iterable, List, Mapping, Optional, Tuple
from ..model.conversation import ConversationCommand, ConversationMessage, ConversationThread
from ..model.feedback_decision import PendingQuestion


def load_conversation_thread(
    self, profile_id: str
) -> Optional[ConversationThread]:
    """读取按 profile 隔离的 CinePilot Agent 对话线程。"""
    return self._load_scoped_model(
        self._learning_key("conversation", profile_id),
        ConversationThread,
        profile_id,
    )

def load_conversation_records(
    self, profile_id: str, *, strict: bool = False
) -> Tuple[List[ConversationMessage], List[ConversationCommand]]:
    """读取对话消息与命令；严格模式拒绝损坏或未知记录。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    key = self._learning_key("conversation_messages", target)
    raw = self._plugin.get_data(key=key)
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        self._record_recovery(
            key, "ignored_corrupt_data", "conversation records must be a list"
        )
        if strict:
            raise ValueError("conversation records are corrupt")
        return [], []
    messages: List[ConversationMessage] = []
    commands: List[ConversationCommand] = []
    for item in raw:
        if not isinstance(item, Mapping):
            self._record_recovery(
                key, "ignored_corrupt_item", "conversation record must be a mapping"
            )
            if strict:
                raise ValueError("conversation record is corrupt")
            continue
        try:
            record_type = str(item.get("record_type") or "")
            if record_type == "conversation_message":
                record = ConversationMessage.from_dict(item)
            elif record_type == "conversation_command":
                record = ConversationCommand.from_dict(item)
            else:
                raise ValueError("conversation record type is unknown")
            if record.profile_id != target:
                raise ValueError("conversation record profile mismatch")
            if record_type == "conversation_message":
                messages.append(record)
            else:
                commands.append(record)
        except (TypeError, ValueError, KeyError) as error:
            self._record_recovery(key, "ignored_corrupt_item", str(error))
            if strict:
                raise ValueError("conversation record is corrupt") from error
    return messages, commands

def load_conversation_read_marker(
    self, profile_id: str, actor_id: str
) -> Optional[str]:
    """读取一个 MP 用户在指定画像下最后已读的 Agent 回复 ID。"""
    target = str(profile_id or "").strip()
    actor = self._scope(actor_id, "actor_id")
    key = self._learning_key("conversation_reads", target)
    raw = self._plugin.get_data(key=key)
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        self._record_recovery(
            key, "ignored_corrupt_data", "conversation reads must be a mapping"
        )
        return None
    value = raw.get(actor)
    if not isinstance(value, Mapping):
        return None
    message_id = value.get("message_id")
    return str(message_id or "")[:128]

def save_conversation_read_marker(
    self, profile_id: str, actor_id: str, message_id: str
) -> None:
    """保存一个 MP 用户在指定画像下最后已读的 Agent 回复 ID。"""
    target = str(profile_id or "").strip()
    actor = self._scope(actor_id, "actor_id")
    marker = str(message_id or "").strip()[:128]
    key = self._learning_key("conversation_reads", target)
    with self._feedback_lock(target):
        raw = self._plugin.get_data(key=key)
        values = dict(raw) if isinstance(raw, Mapping) else {}
        values[actor] = {
            "message_id": marker,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._atomic_raw_update(
            updates={key: values},
            recovery_key=key,
            action="conversation_read_marker_write_failed",
        )

def save_conversation_state(
    self,
    thread: ConversationThread,
    messages: Iterable[ConversationMessage],
    commands: Iterable[ConversationCommand],
    *,
    limit: int = 200,
    action: str = "conversation_write_failed",
) -> None:
    """原子替换线程与有界记录，并保留失败草稿和待确认命令。"""
    if not isinstance(thread, ConversationThread):
        raise TypeError("thread must be ConversationThread")
    message_values = list(messages or ())
    command_values = list(commands or ())
    if any(
        not isinstance(item, ConversationMessage)
        or item.profile_id != thread.profile_id
        or item.thread_id != thread.thread_id
        for item in message_values
    ):
        raise ValueError("conversation messages do not match thread")
    if any(
        not isinstance(item, ConversationCommand)
        or item.profile_id != thread.profile_id
        or item.thread_id != thread.thread_id
        for item in command_values
    ):
        raise ValueError("conversation commands do not match thread")
    keep_limit = max(1, min(int(limit), 100000))
    protected_message_ids = {
        item.message_id
        for item in message_values
        if item.status in {"draft", "processing", "failed"}
        or item.message_id == thread.last_message_id
    }
    protected_command_ids = {
        item.command_id
        for item in command_values
        if item.status == "pending_confirmation"
        or item.command_id in thread.pending_command_ids
    }
    optional_records = [
        *[
            item
            for item in message_values
            if item.message_id not in protected_message_ids
        ],
        *[
            item
            for item in command_values
            if item.command_id not in protected_command_ids
        ],
    ]
    optional_slots = max(
        0,
        keep_limit - len(protected_message_ids) - len(protected_command_ids),
    )
    selected_optional = optional_records[-optional_slots:] if optional_slots else []
    selected_ids = {
        getattr(item, "message_id", "") or getattr(item, "command_id", "")
        for item in selected_optional
    }
    retained_messages = [
        item
        for item in message_values
        if item.message_id in protected_message_ids
        or item.message_id in selected_ids
    ]
    retained_commands = [
        item
        for item in command_values
        if item.command_id in protected_command_ids
        or item.command_id in selected_ids
    ]
    records = sorted(
        [*retained_messages, *retained_commands],
        key=lambda item: (
            item.created_at,
            getattr(item, "message_id", "") or getattr(item, "command_id", ""),
        ),
    )
    thread_key = self._learning_key("conversation", thread.profile_id)
    records_key = self._learning_key("conversation_messages", thread.profile_id)
    self._atomic_raw_update(
        updates={
            thread_key: thread.to_dict(),
            records_key: [item.to_dict() for item in records],
        },
        recovery_key=records_key,
        action=action,
    )

def prune_conversation_records(self, profile_id: str, limit: int) -> int:
    """裁剪已完成对话记录并永久保留待确认命令与失败草稿。"""
    target = str(profile_id or "").strip()
    keep_limit = max(1, min(int(limit), 100000))
    with self._feedback_lock(target):
        thread = self.load_conversation_thread(target)
        messages, commands = self.load_conversation_records(target, strict=True)
        before = len(messages) + len(commands)
        if thread is None or before <= keep_limit:
            return 0
        self.save_conversation_state(
            thread,
            messages,
            commands,
            limit=keep_limit,
            action="conversation_prune_failed",
        )
        retained_messages, retained_commands = self.load_conversation_records(
            target, strict=True
        )
        return max(0, before - len(retained_messages) - len(retained_commands))

def load_pending_questions(self, profile_id: str) -> List[PendingQuestion]:
    """读取按 profile 隔离的有界待回答问题。"""
    target = str(profile_id or "").strip()
    self._scope(target, "profile_id")
    key = self._learning_key("pending_questions", target)
    with self._feedback_lock(target):
        value = self._plugin.get_data(key=key)
        if value is None:
            return []
        if not isinstance(value, list):
            self._record_recovery(
                key, "ignored_corrupt_data", "pending questions must be a list"
            )
            return []
        result: List[PendingQuestion] = []
        for item in value:
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "pending_question":
                continue
            try:
                question = PendingQuestion.from_dict(item)
                if question.profile_id != target:
                    raise ValueError("pending question profile mismatch")
            except (TypeError, ValueError, KeyError) as error:
                self._record_recovery(
                    key, "ignored_corrupt_item", str(error)
                )
                continue
            result.append(question)
        return sorted(
            result, key=lambda item: (item.event_sequence, item.question_id)
        )

def load_pending_question(
    self, profile_id: str, event_id: str
) -> Optional[PendingQuestion]:
    """按来源事件读取已有待回答问题。"""
    target_event = str(event_id or "").strip()
    if not target_event:
        raise ValueError("event_id is required")
    return next(
        (
            item
            for item in self.load_pending_questions(profile_id)
            if item.event_id == target_event
        ),
        None,
    )

def get_pending_question(
    self, profile_id: str, question_id: str
) -> Optional[PendingQuestion]:
    """按问题身份读取指定 profile 的待回答问询。"""
    target_id = str(question_id or "").strip()
    if not target_id:
        raise ValueError("question_id is required")
    return next(
        (
            item
            for item in self.load_pending_questions(profile_id)
            if item.question_id == target_id
        ),
        None,
    )

def append_pending_question(
    self, question: PendingQuestion, *, limit: int = 500
) -> PendingQuestion:
    """按 event_id 幂等追加待回答问题并执行有界保留。"""
    if not isinstance(question, PendingQuestion):
        raise TypeError("question must be PendingQuestion")
    keep_limit = max(1, min(int(limit), 100000))
    key = self._learning_key("pending_questions", question.profile_id)
    with self._feedback_lock(question.profile_id):
        value = self._plugin.get_data(key=key)
        if value is None:
            items: List[Any] = []
        elif isinstance(value, list):
            items = list(value)
        else:
            self._record_recovery(
                key, "ignored_corrupt_data", "pending questions must be a list"
            )
            raise ValueError("pending question data is corrupt")
        for item in items:
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "pending_question":
                continue
            if str(item.get("event_id") or "") != question.event_id:
                continue
            existing = PendingQuestion.from_dict(item)
            if existing.profile_id != question.profile_id:
                raise ValueError("pending question profile mismatch")
            return existing
        items.append(question.to_dict())
        retained = self._retain_pending_records(items, keep_limit, {"pending"})
        self._atomic_raw_update(
            updates={key: retained},
            recovery_key=key,
            action="pending_question_write_failed",
        )
        return question

def replace_pending_question(
    self, question: PendingQuestion, *, expected_status: str
) -> bool:
    """仅在当前状态匹配时原位替换待回答问题。"""
    if not isinstance(question, PendingQuestion):
        raise TypeError("question must be PendingQuestion")
    expected = str(expected_status or "").strip()
    if not expected:
        raise ValueError("expected_status is required")
    key = self._learning_key("pending_questions", question.profile_id)
    with self._feedback_lock(question.profile_id):
        value = self._plugin.get_data(key=key)
        if not isinstance(value, list):
            return False
        updated = list(value)
        for index, item in enumerate(updated):
            if not isinstance(item, Mapping) or str(
                item.get("record_type") or ""
            ) != "pending_question":
                continue
            if str(item.get("question_id") or "") != question.question_id:
                continue
            current = PendingQuestion.from_dict(item)
            if current.profile_id != question.profile_id:
                raise ValueError("pending question profile mismatch")
            if current.status != expected:
                return False
            updated[index] = question.to_dict()
            self._atomic_raw_update(
                updates={key: updated},
                recovery_key=key,
                action="pending_question_replace_failed",
            )
            return True
        return False
