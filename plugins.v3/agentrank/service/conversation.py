"""CinePilot Agent 对话、待确认命令与受控执行服务。"""

import asyncio
import hashlib
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..agent_tools.context import CONVERSATION_AGENT_ROLE, build_trusted_context
from ..model.conversation import (
    ConversationCommand,
    ConversationMessage,
    ConversationThread,
)
from ..storage.repository import AgentRankRepository
from .data_lifecycle import DataLifecycleService
from .feedback_action import FeedbackActionService
from .profile_preferences import ProfilePreferenceService
from .prompt import (
    AGENT_DISPLAY_NAME_DEFAULT,
    DEFAULT_CRITIC_PROMPT,
    DEFAULT_PERSONA_PROMPT,
    build_conversation_prompt,
    configured_agent_display_name,
)


logger = logging.getLogger(__name__)

from .conversation_reply import (
    _SENSITIVE_PSYCHOLOGY_TERMS,
    _INTENTS,
    ConversationError,
    ConversationCommandDraft,
    ConversationAgentReply,
    ConversationReplyParser,
)


from . import conversation_context
from . import conversation_actions


class ConversationService:
    """维护有界对话并在可恢复后台队列中串行处理每个 profile。"""

    def __init__(
        self,
        repository: AgentRankRepository,
        agent_adapter: Any,
        *,
        plugin: Any = None,
        message_limit: int = 200,
        now_factory: Callable[[], datetime] = None,
        pending_handler: Callable[[ConversationCommand], Any] = None,
        critic_prompt: str = DEFAULT_CRITIC_PROMPT,
        persona_prompt: str = DEFAULT_PERSONA_PROMPT,
        agent_name: str = AGENT_DISPLAY_NAME_DEFAULT,
        profile_ids: Iterable[str] = (),
        max_workers: int = 2,
        total_timeout_seconds: float = 90.0,
        retry_base_seconds: float = 1.0,
        retry_max_seconds: float = 15.0,
        poll_seconds: float = 0.25,
    ):
        """绑定仓储、受限 Agent、后台并发边界与可测试时钟。"""
        if not isinstance(repository, AgentRankRepository):
            raise TypeError("repository must be AgentRankRepository")
        self._repository = repository
        self._agent_adapter = agent_adapter
        self._plugin = plugin
        self._message_limit = max(1, min(int(message_limit), 100000))
        self._now_factory = now_factory or (lambda: datetime.now(timezone.utc))
        self._pending_handler = pending_handler
        self._critic_prompt = str(critic_prompt or DEFAULT_CRITIC_PROMPT).strip()
        self._persona_prompt = str(persona_prompt or DEFAULT_PERSONA_PROMPT).strip()
        self._agent_name = configured_agent_display_name(agent_name)
        self._profiles = {
            str(profile_id or "").strip()
            for profile_id in profile_ids or ()
            if str(profile_id or "").strip()
        }
        self._max_workers = max(1, min(int(max_workers), 32))
        self._total_timeout_seconds = max(0.1, float(total_timeout_seconds))
        self._retry_base_seconds = max(0.0, float(retry_base_seconds))
        self._retry_max_seconds = max(
            self._retry_base_seconds, float(retry_max_seconds)
        )
        self._poll_seconds = max(0.01, float(poll_seconds))
        self._state_lock = threading.RLock()
        self._wake = threading.Event()
        self._stop_event = threading.Event()
        self._dispatcher: Optional[threading.Thread] = None
        self._executor: Optional[ThreadPoolExecutor] = None
        self._active_profiles: set[str] = set()
        self._started = False
        self._generation = 0
        self._running_tasks: set[asyncio.Task] = set()

    @property
    def started(self) -> bool:
        """返回后台对话调度器是否已经启动。"""
        with self._state_lock:
            return self._started

    def register_profiles(self, profile_ids: Iterable[str]) -> None:
        """登记可恢复的 profile，并唤醒后台调度器。"""
        with self._state_lock:
            self._profiles.update(
                str(profile_id or "").strip()
                for profile_id in profile_ids or ()
                if str(profile_id or "").strip()
            )
        self._wake.set()

    def start(self) -> None:
        """启动后台调度器，并把 reload 遗留 processing 恢复为 queued。"""
        with self._state_lock:
            if self._started:
                return
            self._generation += 1
            self._stop_event.clear()
            self._active_profiles.clear()
            profiles = tuple(self._profiles)
            for profile_id in profiles:
                self._recover_profile(profile_id)
            self._executor = ThreadPoolExecutor(
                max_workers=self._max_workers,
                thread_name_prefix="agentrank-conversation",
            )
            self._started = True
            self._dispatcher = threading.Thread(
                target=self._dispatch_loop,
                args=(self._generation,),
                name="agentrank-conversation-dispatcher",
                daemon=True,
            )
            self._dispatcher.start()
        self._wake.set()

    def stop(self) -> None:
        """停止后台调度并把未完成消息恢复为 queued，供 reload 后续跑。"""
        with self._state_lock:
            if not self._started:
                return
            self._stop_event.set()
            self._generation += 1
            running_tasks = tuple(self._running_tasks)
            dispatcher = self._dispatcher
            executor = self._executor
            profiles = tuple(self._profiles)
            self._wake.set()
        for task in running_tasks:
            loop = task.get_loop()
            if not task.done() and not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(task.cancel)
                except RuntimeError:
                    if not loop.is_closed():
                        raise
        if dispatcher is not None and dispatcher is not threading.current_thread():
            dispatcher.join(timeout=max(1.0, self._poll_seconds * 4))
        for profile_id in profiles:
            self._recover_profile(profile_id)
        if executor is not None:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                executor.shutdown(wait=False)
        with self._state_lock:
            self._started = False
            self._dispatcher = None
            self._executor = None
            self._active_profiles.clear()

    def _recover_profile(self, profile_id: str) -> None:
        """把一个 profile 的中断消息恢复到可重新领取状态。"""
        try:
            with self._repository.feedback_action_guard(profile_id):
                thread = self._repository.load_conversation_thread(profile_id)
                if thread is None:
                    return
                messages, commands = self._repository.load_conversation_records(
                    profile_id, strict=True
                )
                changed = False
                recovered = []
                for message in messages:
                    if message.role == "user" and message.status == "processing":
                        message = replace(message, status="queued")
                        changed = True
                    recovered.append(message)
                if changed:
                    self._repository.save_conversation_state(
                        thread,
                        recovered,
                        commands,
                        limit=self._message_limit,
                        action="conversation_recovery_write_failed",
                    )
        except Exception:
            logger.exception(
                "AgentRank 对话恢复失败 profile_id=%s", profile_id
            )

    def _claim_next_message(self, profile_id: str) -> Optional[str]:
        """原子领取一个 profile 最早的 queued 用户消息。"""
        with self._repository.feedback_action_guard(profile_id):
            thread = self._repository.load_conversation_thread(profile_id)
            if thread is None:
                return None
            messages, commands = self._repository.load_conversation_records(
                profile_id, strict=True
            )
            source = next(
                (
                    item
                    for item in messages
                    if item.role == "user" and item.status == "queued"
                ),
                None,
            )
            if source is None:
                return None
            claimed = replace(source, status="processing")
            messages = [
                claimed if item.message_id == source.message_id else item
                for item in messages
            ]
            self._repository.save_conversation_state(
                thread,
                messages,
                commands,
                limit=self._message_limit,
                action="conversation_claim_write_failed",
            )
            return claimed.message_id

    def _dispatch_loop(self, generation: int) -> None:
        """按 profile 串行、跨 profile 有界并发地分发 queued 消息。"""
        while self._current_generation(generation):
            dispatched = False
            with self._state_lock:
                available = self._max_workers - len(self._active_profiles)
                profiles = sorted(self._profiles)
            if available > 0:
                for profile_id in profiles:
                    if not self._current_generation(generation) or available <= 0:
                        break
                    with self._state_lock:
                        if profile_id in self._active_profiles:
                            continue
                        executor = self._executor
                    if executor is None:
                        break
                    try:
                        message_id = self._claim_next_message(profile_id)
                    except Exception:
                        logger.exception(
                            "AgentRank 对话消息领取失败 profile_id=%s", profile_id
                        )
                        continue
                    if not message_id:
                        continue
                    with self._state_lock:
                        self._active_profiles.add(profile_id)
                    executor.submit(self._process_message, profile_id, message_id, generation)
                    available -= 1
                    dispatched = True
            if not dispatched:
                self._wake.wait(timeout=self._poll_seconds)
                self._wake.clear()

    def _current_generation(self, generation: int) -> bool:
        """停止或重新启动后，旧代次不能再提交业务结果。"""
        return generation == self._generation and not self._stop_event.is_set()

    def _process_message(self, profile_id: str, message_id: str, generation: int) -> None:
        """在独立 worker 中执行一条消息，并确保下一条同 profile 消息再开始。"""
        async def execute() -> None:
            """在所属事件循环登记任务，以便 stop 线程安全取消。"""
            task = asyncio.current_task()
            with self._state_lock:
                if not self._current_generation(generation):
                    return
                self._running_tasks.add(task)
            try:
                await self._run_message(
                    profile_id, message_id, created=False, generation=generation
                )
            finally:
                with self._state_lock:
                    self._running_tasks.discard(task)

        try:
            asyncio.run(execute())
        except asyncio.CancelledError:
            pass
        except ConversationError:
            logger.info(
                "AgentRank 对话消息已落为可重试失败 profile_id=%s message_id=%s",
                profile_id,
                message_id,
            )
        except Exception:
            logger.exception(
                "AgentRank 对话后台处理异常 profile_id=%s message_id=%s",
                profile_id,
                message_id,
            )
        finally:
            with self._state_lock:
                if generation == self._generation:
                    self._active_profiles.discard(profile_id)
            self._wake.set()

    def set_pending_handler(
        self, handler: Callable[[ConversationCommand], Any] = None
    ) -> None:
        """设置新建待确认命令的非阻断通知回调。"""
        self._pending_handler = handler

    def _emit_pending(self, commands: Sequence[ConversationCommand]) -> None:
        """逐条发送待确认命令通知，通知失败不回滚已完成对话。"""
        if not callable(self._pending_handler):
            return
        for command in commands:
            try:
                self._pending_handler(command)
            except Exception:
                logger.exception(
                    "AgentRank 对话待确认通知失败 command_id=%s",
                    command.command_id,
                )

    def _now(self) -> str:
        """返回带时区的当前 ISO 时间。"""
        now = self._now_factory()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now.isoformat()

    @staticmethod
    def _stable_id(prefix: str, *parts: Any) -> str:
        """根据作用域生成不泄露原文且重试稳定的记录 ID。"""
        payload = ":".join(str(item or "") for item in parts)
        digest = hashlib.sha256(f"{prefix}:{payload}".encode("utf-8")).hexdigest()[:24]
        return f"{prefix}:{digest}"

    @staticmethod
    def _scope_token(prefix: str, value: str) -> str:
        """生成满足 Agent 私有 session 约束的安全作用域。"""
        digest = hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()[:20]
        return f"{prefix}-{digest}"

    @staticmethod
    def _message_text(value: Any) -> str:
        """规范化并校验用户对话文本。"""
        text = " ".join(str(value or "").split()).strip()
        if not text:
            raise ConversationError("message_required", "请输入要发送的内容", 422)
        if len(text) > 1000:
            raise ConversationError("message_too_long", "单条消息不能超过一千字", 422)
        return text

    @staticmethod
    def _idempotency_key(value: Any) -> str:
        """校验对话写入幂等键。"""
        key = str(value or "").strip()
        if not key:
            raise ConversationError(
                "idempotency_key_required", "发送消息需要幂等键", 422
            )
        if len(key) > 256:
            raise ConversationError(
                "idempotency_key_invalid", "消息幂等键过长", 422
            )
        return key

    def _thread(
        self, profile_id: str, actor_id: str, created_at: str
    ) -> ConversationThread:
        """读取现有线程或创建一个稳定的 profile 线程。"""
        existing = self._repository.load_conversation_thread(profile_id)
        if existing is not None:
            return existing
        return ConversationThread(
            thread_id=self._stable_id("conversation-thread", profile_id),
            profile_id=profile_id,
            created_by_mp_user_id=actor_id,
            created_at=created_at,
            updated_at=created_at,
        )

    @staticmethod
    def _candidate_data(candidate: Any) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._candidate_data(candidate)

    @staticmethod
    def _playback_data(snapshot: Any) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._playback_data(snapshot)

    def _trusted_context(
        self,
        profile_id: str,
        message: ConversationMessage,
        messages: Sequence[ConversationMessage],
        commands: Sequence[ConversationCommand],
    ) -> Tuple[Any, set[str]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._trusted_context(self, profile_id, message, messages, commands)

    @staticmethod
    def _command_conflict_key(command: ConversationCommand) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_actions._command_conflict_key(command)

    def _materialize_commands(
        self,
        *,
        profile_id: str,
        thread: ConversationThread,
        source_message: ConversationMessage,
        drafts: Sequence[ConversationCommandDraft],
        existing: Sequence[ConversationCommand],
    ) -> Tuple[List[ConversationCommand], List[ConversationCommand]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_actions._materialize_commands(
            self,
            profile_id=profile_id,
            thread=thread,
            source_message=source_message,
            drafts=drafts,
            existing=existing,
        )

    @staticmethod
    def _provenance(value: Any) -> Tuple[str, str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._provenance(value)

    def _snapshot_data(
        self,
        thread: ConversationThread,
        messages: Sequence[ConversationMessage],
        commands: Sequence[ConversationCommand],
        *,
        created: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._snapshot_data(self, thread, messages, commands, created=created)

    def snapshot(
        self, profile_id: str, *, actor_id: str = "", mark_read: bool = False
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context.snapshot(self, profile_id, actor_id=actor_id, mark_read=mark_read)

    def append_feedback_notice(
        self,
        *,
        profile_id: str,
        event_id: str,
        content: str,
        actor_id: str = "",
        candidate_id: str = "",
    ) -> bool:
        """幂等追加一条后台反馈完成回执并触发未读角标。"""
        target = str(profile_id or "").strip()
        event = str(event_id or "").strip()
        text = self._message_text(content)
        if not target or not event:
            raise ConversationError(
                "feedback_notice_invalid", "反馈回执缺少稳定身份", 422
            )
        now = self._now()
        actor = str(actor_id or "").strip() or "system"
        message_id = self._stable_id("feedback-notice", target, event)
        with self._repository.feedback_action_guard(target):
            thread = self._thread(target, actor, now)
            messages, commands = self._repository.load_conversation_records(
                target, strict=True
            )
            if any(item.message_id == message_id for item in messages):
                return False
            if self._repository.load_conversation_read_marker(target, actor) is None:
                previous_assistant_ids = [
                    item.message_id for item in messages if item.role == "assistant"
                ]
                self._repository.save_conversation_read_marker(
                    target,
                    actor,
                    previous_assistant_ids[-1] if previous_assistant_ids else "",
                )
            assistant = ConversationMessage(
                message_id=message_id,
                profile_id=target,
                thread_id=thread.thread_id,
                role="assistant",
                content=text,
                status="completed",
                created_at=now,
                reply_to=f"feedback:{event}",
                related_candidate_ids=(candidate_id,) if candidate_id else (),
            )
            messages.append(assistant)
            thread = replace(
                thread,
                updated_at=now,
                revision=thread.revision + 1,
                summary=text[:400],
                last_message_id=message_id,
            )
            self._repository.save_conversation_state(
                thread,
                messages,
                commands,
                limit=self._message_limit,
                action="feedback_notice_write_failed",
            )
        return True

    def status(
        self, profile_id: str, *, actor_id: str, mark_read: bool = False
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context.status(self, profile_id, actor_id=actor_id, mark_read=mark_read)

    def _status_data(
        self,
        target: str,
        actor: str,
        thread: Optional[ConversationThread],
        messages: Sequence[ConversationMessage],
        *,
        mark_read: bool,
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_context._status_data(self, target, actor, thread, messages, mark_read=mark_read)

    async def send(
        self,
        *,
        profile_id: str,
        content: Any,
        idempotency_key: Any,
        actor_id: str,
    ) -> Dict[str, Any]:
        """幂等保存用户消息并立即返回，由后台队列继续调用只读 Agent。"""
        target = str(profile_id or "").strip()
        actor = str(actor_id or "").strip()
        if not target or not actor:
            raise ConversationError("conversation_actor_required", "无法确认当前操作用户", 403)
        text = self._message_text(content)
        key = self._idempotency_key(idempotency_key)
        now = self._now()
        with self._repository.feedback_action_guard(target):
            thread = self._thread(target, actor, now)
            messages, commands = self._repository.load_conversation_records(
                target, strict=True
            )
            for existing in messages:
                if existing.role != "user" or existing.idempotency_key != key:
                    continue
                if existing.content != text or existing.created_by_mp_user_id != actor:
                    raise ConversationError(
                        "idempotency_conflict", "该幂等键已用于不同消息", 409
                    )
                return self._snapshot_data(thread, messages, commands, created=False)
            message = ConversationMessage(
                message_id=self._stable_id("conversation-message", target, actor, key),
                profile_id=target,
                thread_id=thread.thread_id,
                role="user",
                content=text,
                status="queued",
                created_at=now,
                idempotency_key=key,
                created_by_mp_user_id=actor,
            )
            thread = replace(
                thread,
                updated_at=now,
                revision=thread.revision + 1,
                last_message_id=message.message_id,
            )
            messages.append(message)
            self._repository.save_conversation_state(
                thread, messages, commands, limit=self._message_limit
            )
            snapshot = self._snapshot_data(thread, messages, commands, created=True)
        self.register_profiles([target])
        if not self.started:
            self.start()
        self._wake.set()
        return snapshot

    async def retry(
        self, *, profile_id: str, message_id: str, actor_id: str
    ) -> Dict[str, Any]:
        """仅重新排队当前操作者的一条可重试失败消息，不创建重复记录。"""
        target = str(profile_id or "").strip()
        actor = str(actor_id or "").strip()
        source_id = str(message_id or "").strip()
        with self._repository.feedback_action_guard(target):
            thread = self._repository.load_conversation_thread(target)
            messages, commands = self._repository.load_conversation_records(
                target, strict=True
            )
            if thread is None:
                raise ConversationError("conversation_not_found", "对话不存在", 404)
            source = next((item for item in messages if item.message_id == source_id), None)
            if source is None or source.role != "user":
                raise ConversationError("message_not_found", "待重试消息不存在", 404)
            if source.created_by_mp_user_id != actor:
                raise ConversationError("message_forbidden", "不能重试其他用户的消息", 403)
            if source.status not in {"failed", "retryable_failed"}:
                raise ConversationError("message_not_retryable", "该消息当前不能重试", 409)
            source = replace(
                source,
                status="queued",
                error_code="",
                error_message="",
                provider="",
                model="",
            )
            messages = [source if item.message_id == source_id else item for item in messages]
            self._repository.save_conversation_state(
                thread, messages, commands, limit=self._message_limit
            )
            snapshot = self._snapshot_data(thread, messages, commands, created=False)
        self.register_profiles([target])
        if not self.started:
            self.start()
        self._wake.set()
        return snapshot

    @staticmethod
    def _rate_limited(error: BaseException) -> bool:
        """判断异常链是否表示供应商 HTTP 429，避免对普通失败盲目重试。"""
        seen: set[int] = set()
        current: Optional[BaseException] = error
        for _ in range(6):
            if current is None or id(current) in seen:
                break
            seen.add(id(current))
            response = getattr(current, "response", None)
            status = getattr(current, "status_code", None) or getattr(
                response, "status_code", None
            )
            code = str(getattr(current, "code", "") or "").casefold()
            text = str(current or "").casefold()
            if status == 429 or code in {"429", "rate_limit", "rate_limit_exceeded"}:
                return True
            if "429" in text or "rate limit" in text or "too many requests" in text:
                return True
            current = getattr(current, "__cause__", None) or getattr(
                current, "__context__", None
            )
        return False

    @staticmethod
    def _retry_after_seconds(error: BaseException) -> float:
        """从 429 响应读取 Retry-After 秒数，读取失败时返回零。"""
        response = getattr(error, "response", None)
        headers = getattr(response, "headers", None) or getattr(error, "headers", None)
        value = ""
        if isinstance(headers, Mapping):
            value = headers.get("retry-after") or headers.get("Retry-After") or ""
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0

    async def _call_agent_with_budget(
        self,
        method: Callable[..., Any],
        prompt: str,
        trusted_context: Any,
    ) -> Any:
        """在同一个 90 秒总预算内执行 Agent，并仅对 429 做指数退避。"""
        deadline = time.monotonic() + self._total_timeout_seconds
        attempt = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ConversationError(
                    "conversation_timeout",
                    f"{self._agent_name} 响应超时，消息已保留，可重试",
                    504,
                )
            try:
                result = method(prompt, trusted_context)
                if hasattr(result, "__await__"):
                    return await asyncio.wait_for(result, timeout=remaining)
                return result
            except asyncio.TimeoutError as error:
                raise ConversationError(
                    "conversation_timeout",
                    f"{self._agent_name} 响应超时，消息已保留，可重试",
                    504,
                ) from error
            except Exception as error:
                if not self._rate_limited(error):
                    raise
                attempt += 1
                suggested = self._retry_after_seconds(error)
                delay = suggested or min(
                    self._retry_max_seconds,
                    self._retry_base_seconds * (2 ** max(0, attempt - 1)),
                )
                remaining = deadline - time.monotonic()
                if delay <= 0:
                    delay = min(0.05, max(0.0, remaining))
                if remaining <= delay:
                    raise ConversationError(
                        "conversation_rate_limited",
                        "CinePilot Agent 请求受限且已超过处理时限，消息已保留，可重试",
                        429,
                    ) from error
                await asyncio.sleep(delay)

    async def _run_message(
        self, profile_id: str, message_id: str, *, created: bool, generation: int
    ) -> Dict[str, Any]:
        """调用受限 Agent，并把成功或失败状态原子写回草稿。"""
        thread = self._repository.load_conversation_thread(profile_id)
        messages, commands = self._repository.load_conversation_records(
            profile_id, strict=True
        )
        source = next((item for item in messages if item.message_id == message_id), None)
        if thread is None or source is None or source.status != "processing":
            raise ConversationError("message_not_processing", "消息状态已变化，请刷新", 409)
        trusted_context, allowed_refs = self._trusted_context(
            profile_id, source, messages, commands
        )
        try:
            method = getattr(self._agent_adapter, "run_conversation", None)
            if not callable(method):
                method = getattr(self._agent_adapter, "run", None)
            if not callable(method):
                raise RuntimeError("conversation Agent adapter is unavailable")
            raw = await self._call_agent_with_budget(
                method,
                build_conversation_prompt(
                    self._critic_prompt, self._persona_prompt
                ),
                trusted_context,
            )
            parsed = ConversationReplyParser.parse(
                raw, allowed_evidence_refs=allowed_refs
            )
            provider, model = self._provenance(raw)
        except Exception as error:
            with self._repository.feedback_action_guard(profile_id):
                current_thread = self._repository.load_conversation_thread(profile_id)
                current_messages, current_commands = self._repository.load_conversation_records(
                    profile_id, strict=True
                )
                current = next(
                    (item for item in current_messages if item.message_id == message_id),
                    None,
                )
                if (
                    self._current_generation(generation)
                    and current_thread is not None
                    and current is not None
                    and current.status == "processing"
                ):
                    provenance = getattr(error, "agentrank_provenance", None)
                    safe = dict(provenance) if isinstance(provenance, Mapping) else {}
                    failed = replace(
                        current,
                        status="retryable_failed",
                        error_code=(
                            error.code
                            if isinstance(error, ConversationError)
                            else "agent_unavailable"
                        ),
                    error_message=(
                        error.message
                        if isinstance(error, ConversationError)
                        else f"{self._agent_name} 生成失败，消息已保留，可重试"
                    ),
                        provider=str(safe.get("provider") or "")[:80],
                        model=str(safe.get("model") or "")[:120],
                    )
                    current_messages = [
                        failed if item.message_id == message_id else item
                        for item in current_messages
                    ]
                    self._repository.save_conversation_state(
                        current_thread,
                        current_messages,
                        current_commands,
                        limit=self._message_limit,
                        action="conversation_failure_write_failed",
                    )
            if isinstance(error, ConversationError):
                raise
            raise ConversationError(
                "conversation_failed",
                f"{self._agent_name} 生成失败，消息已保留，可重试",
                502,
            ) from error
        with self._repository.feedback_action_guard(profile_id):
            thread = self._repository.load_conversation_thread(profile_id)
            messages, commands = self._repository.load_conversation_records(
                profile_id, strict=True
            )
            source = next((item for item in messages if item.message_id == message_id), None)
            if (not self._current_generation(generation)
                    or thread is None or source is None or source.status != "processing"):
                raise ConversationError("message_superseded", "消息已被其他请求更新", 409)
            try:
                commands, created_commands = self._materialize_commands(
                    profile_id=profile_id,
                    thread=thread,
                    source_message=source,
                    drafts=parsed.commands,
                    existing=commands,
                )
            except Exception as error:
                failed = replace(
                    source,
                    status="retryable_failed",
                    error_code=(
                        error.code
                        if isinstance(error, ConversationError)
                        else "invalid_agent_command"
                    ),
                    error_message="Agent 命令无法绑定当前榜单，草稿已保留，可重试",
                    provider=provider,
                    model=model,
                )
                messages = [
                    failed if item.message_id == source.message_id else item
                    for item in messages
                ]
                self._repository.save_conversation_state(
                    thread,
                    messages,
                    commands,
                    limit=self._message_limit,
                    action="conversation_command_validation_write_failed",
                )
                if isinstance(error, ConversationError):
                    raise
                raise ConversationError(
                    "invalid_agent_command",
                    "Agent 命令无法绑定当前榜单，草稿已保留，可重试",
                    502,
                ) from error
            assistant_id = self._stable_id("conversation-reply", source.message_id)
            assistant = ConversationMessage(
                message_id=assistant_id,
                profile_id=profile_id,
                thread_id=thread.thread_id,
                role="assistant",
                content=parsed.reply,
                status="completed",
                created_at=self._now(),
                reply_to=source.message_id,
                related_candidate_ids=tuple(
                    item.removeprefix("candidate:")
                    for item in parsed.evidence_refs
                    if item.startswith("candidate:")
                ),
                related_analysis_ids=tuple(
                    item.removeprefix("analysis:")
                    for item in parsed.evidence_refs
                    if item.startswith("analysis:")
                ),
                command_ids=tuple(item.command_id for item in created_commands),
                provider=provider,
                model=model,
            )
            completed_source = replace(source, status="completed")
            messages = [
                completed_source if item.message_id == source.message_id else item
                for item in messages
            ]
            messages.append(assistant)
            pending_ids = tuple(
                item.command_id
                for item in commands
                if item.status == "pending_confirmation"
            )
            thread = replace(
                thread,
                updated_at=assistant.created_at,
                revision=thread.revision + 1,
                summary=assistant.content[:400],
                last_message_id=assistant.message_id,
                related_analysis_ids=tuple(
                    dict.fromkeys(
                        (*thread.related_analysis_ids, *assistant.related_analysis_ids)
                    )
                )[-24:],
                pending_command_ids=pending_ids[-64:],
            )
            self._repository.save_conversation_state(
                thread,
                messages,
                commands,
                limit=self._message_limit,
                action="conversation_completion_write_failed",
            )
            snapshot = self._snapshot_data(
                thread, messages, commands, created=created
            )
        if self._current_generation(generation):
            self._emit_pending(created_commands)
        return snapshot

    def _execute_command(
        self, command: ConversationCommand, *, actor_id: str, is_superuser: bool
    ) -> Tuple[str, str, Dict[str, Any]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_actions._execute_command(self, command, actor_id=actor_id, is_superuser=is_superuser)

    def respond_command(
        self,
        *,
        profile_id: str,
        command_id: str,
        action: str,
        actor_id: str,
        is_superuser: bool = False,
    ) -> Dict[str, Any]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return conversation_actions.respond_command(
            self,
            profile_id=profile_id,
            command_id=command_id,
            action=action,
            actor_id=actor_id,
            is_superuser=is_superuser,
        )
