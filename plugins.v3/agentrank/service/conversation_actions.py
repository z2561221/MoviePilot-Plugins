"""conversation_actions 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

import json
from dataclasses import replace
from typing import Any, Dict, List, Sequence, Tuple
from ..model.conversation import ConversationCommand, ConversationMessage, ConversationThread
from .data_lifecycle import DataLifecycleService
from .feedback_action import FeedbackActionService
from .profile_preferences import ProfilePreferenceService
from .conversation_reply import ConversationError, ConversationCommandDraft




def _command_conflict_key(command: ConversationCommand) -> str:
    """返回用于 supersedes 的确定性命令目标键。"""
    payload = dict(command.payload)
    if command.kind == "profile_tag":
        return f"profile_tag:{payload.get('kind')}:{payload.get('tag')}"
    if command.kind in {"ignore", "subscribe"}:
        return f"{command.kind}:{payload.get('candidate_id')}"
    return command.kind

def _materialize_commands(
    self,
    *,
    profile_id: str,
    thread: ConversationThread,
    source_message: ConversationMessage,
    drafts: Sequence[ConversationCommandDraft],
    existing: Sequence[ConversationCommand],
) -> Tuple[List[ConversationCommand], List[ConversationCommand]]:
    """用当前榜单事实重建命令并标记同目标旧提案被替代。"""
    board = self._repository.load_board(profile_id)
    board_items = {
        item.candidate_id: item for item in (board.recommendations if board else ())
    }
    now = self._now()
    created = []
    updated_existing = list(existing)
    for index, draft in enumerate(drafts, 1):
        payload = dict(draft.payload)
        if draft.kind == "profile_tag":
            title = "更新明确偏好标签"
            action_text = {"add": "添加", "remove": "归档", "restore": "恢复"}.get(
                str(payload.get("action") or ""), "更新"
            )
            direction = "喜欢" if payload.get("kind") == "positive" else "不喜欢"
            preview = f"{action_text}{direction}标签：{str(payload.get('tag') or '')[:20]}"
        elif draft.kind in {"ignore", "subscribe"}:
            candidate_id = str(payload.get("candidate_id") or "").strip()
            item = board_items.get(candidate_id)
            if board is None or item is None:
                raise ConversationError(
                    "stale_agent_command", "Agent 引用了当前榜单外的作品", 502
                )
            if draft.kind == "ignore":
                payload = {
                    "candidate_id": candidate_id,
                    "run_id": board.run_id,
                    "analysis_id": item.analysis_id,
                    "board_revision": board.revision,
                }
                title = "忽略榜单作品"
                preview = f"从当前榜单忽略：{item.title}"
            else:
                payload = {"candidate_id": candidate_id}
                title = "订阅榜单作品"
                preview = f"确认后订阅：{item.title}"
        else:
            payload = {}
            title = f"重置 {self._agent_name} 学习数据"
            preview = "清除反馈、记忆、对话与学习策略；保留榜单和人工标签"
        payload_json = json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        command_id = self._stable_id(
            "conversation-command",
            source_message.message_id,
            index,
            draft.kind,
            payload_json,
        )
        command = ConversationCommand(
            command_id=command_id,
            profile_id=profile_id,
            thread_id=thread.thread_id,
            source_message_id=source_message.message_id,
            kind=draft.kind,
            title=title,
            preview=preview,
            payload=payload,
            requested_by_mp_user_id=source_message.created_by_mp_user_id,
            created_at=now,
            requires_superuser=False,
        )
        conflict_key = self._command_conflict_key(command)
        for position, current in enumerate(updated_existing):
            if (
                current.status == "pending_confirmation"
                and self._command_conflict_key(current) == conflict_key
            ):
                superseded = current.resolve(
                    status="superseded",
                    actor_id=source_message.created_by_mp_user_id,
                    resolved_at=now,
                    code="superseded",
                    message="已由更新的对话命令替代",
                )
                updated_existing[position] = superseded
                command = replace(command, supersedes=current.command_id)
        created.append(command)
        updated_existing.append(command)
    return updated_existing, created

def _execute_command(
    self, command: ConversationCommand, *, actor_id: str, is_superuser: bool
) -> Tuple[str, str, Dict[str, Any]]:
    """把确认命令委托给现有受控 service，并返回安全结果。"""
    if command.requires_superuser and not is_superuser:
        raise ConversationError(
            "superuser_required", "该全局设置只能由管理员确认", 403
        )
    payload = dict(command.payload)
    if command.kind == "profile_tag":
        result = ProfilePreferenceService(self._repository).update(
            command.profile_id,
            str(payload.get("kind") or ""),
            str(payload.get("action") or ""),
            payload.get("tag"),
        )
        return (
            "profile_tag_updated",
            "明确偏好标签已更新" if result.changed else "明确偏好标签无需变更",
            {"changed": result.changed},
        )
    if command.kind == "ignore":
        result = FeedbackActionService(
            self._repository,
            analysis_limit=int(
                (getattr(self._plugin, "_config", {}) or {}).get(
                    "analysis_record_limit", 500
                )
            ),
        ).act(
            profile_id=command.profile_id,
            candidate_id=str(payload.get("candidate_id") or ""),
            kind="ignore",
            idempotency_key=f"conversation-command:{command.command_id}",
            actor_id=actor_id,
            analysis_id=str(payload.get("analysis_id") or ""),
            expected_board_revision=payload.get("board_revision"),
            expected_run_id=str(payload.get("run_id") or ""),
        )
        queue = getattr(self._plugin, "_feedback_queue", None) if self._plugin else None
        if queue is not None and hasattr(queue, "enqueue_event"):
            try:
                queue.enqueue_event(result.event)
            except Exception:
                return (
                    "candidate_ignored_learning_pending",
                    "作品已忽略，偏好理解任务可稍后重试",
                    {"changed": result.changed, "learning_pending": True},
                )
        return "candidate_ignored", "作品已从当前榜单忽略", {"changed": result.changed}
    if command.kind == "subscribe":
        runtime = getattr(self._plugin, "_runtime", None) if self._plugin else None
        service = getattr(runtime, "subscription_service", None) if runtime else None
        if service is None:
            raise ConversationError(
                "subscription_not_ready", "订阅安全链尚未就绪", 409
            )
        threshold = float(
            (getattr(self._plugin, "_config", {}) or {}).get(
                "confidence_threshold", 0.0
            )
        )
        result = service.subscribe(
            command.profile_id,
            str(payload.get("candidate_id") or ""),
            threshold,
        )
        if not result.success:
            raise ConversationError(result.code, result.message, 409)
        return result.code, result.message, {"changed": result.changed}
    lifecycle = DataLifecycleService(
        self._repository,
        getattr(self._plugin, "_config", {}) if self._plugin else {},
    )
    result = lifecycle.reset_learning(command.profile_id, True)
    return "learning_reset", f"{self._agent_name} 学习数据已重置", result

def respond_command(
    self,
    *,
    profile_id: str,
    command_id: str,
    action: str,
    actor_id: str,
    is_superuser: bool = False,
) -> Dict[str, Any]:
    """确认或拒绝一条命令；重复同终态请求保持幂等。"""
    target = str(profile_id or "").strip()
    actor = str(actor_id or "").strip()
    target_command_id = str(command_id or "").strip()
    decision = str(action or "").strip()
    if decision not in {"confirm", "reject"}:
        raise ConversationError(
            "invalid_command_action", "命令操作必须是 confirm 或 reject", 422
        )
    if not actor:
        raise ConversationError("conversation_actor_required", "无法确认当前操作用户", 403)
    with self._repository.feedback_action_guard(target):
        thread = self._repository.load_conversation_thread(target)
        messages, commands = self._repository.load_conversation_records(
            target, strict=True
        )
        if thread is None:
            raise ConversationError("conversation_not_found", "对话不存在", 404)
        command = next(
            (item for item in commands if item.command_id == target_command_id),
            None,
        )
        if command is None:
            raise ConversationError("command_not_found", "待确认命令不存在", 404)
        if command.requested_by_mp_user_id != actor and not is_superuser:
            raise ConversationError("command_forbidden", "不能确认其他用户的命令", 403)
        desired_status = "confirmed" if decision == "confirm" else "rejected"
        if command.terminal:
            if command.status == desired_status:
                return {
                    "command": command.to_public_dict(),
                    "idempotent": True,
                }
            raise ConversationError(
                "command_already_resolved", "命令已经以其他结果结束", 409
            )
        now = self._now()
        if decision == "reject":
            resolved = command.resolve(
                status="rejected",
                actor_id=actor,
                resolved_at=now,
                code="rejected",
                message="用户已拒绝执行",
            )
            result_data: Dict[str, Any] = {"changed": False}
        elif command.kind == "reset_learning":
            prepared = command.resolve(
                status="confirmed",
                actor_id=actor,
                resolved_at=now,
                code="learning_reset",
                message=f"{self._agent_name} 学习数据已重置",
            )
            commands = [
                prepared if item.command_id == command.command_id else item
                for item in commands
            ]
            thread = replace(
                thread,
                updated_at=now,
                revision=thread.revision + 1,
                pending_command_ids=tuple(
                    item.command_id
                    for item in commands
                    if item.status == "pending_confirmation"
                ),
            )
            self._repository.save_conversation_state(
                thread, messages, commands, limit=self._message_limit
            )
            code, message, result_data = self._execute_command(
                command, actor_id=actor, is_superuser=is_superuser
            )
            receipt_thread = ConversationThread(
                thread_id=thread.thread_id,
                profile_id=thread.profile_id,
                created_by_mp_user_id=thread.created_by_mp_user_id,
                created_at=thread.created_at,
                updated_at=now,
                revision=thread.revision + 1,
                summary=f"{self._agent_name} 学习数据已重置。",
            )
            self._repository.save_conversation_state(
                receipt_thread,
                [],
                [prepared],
                limit=self._message_limit,
                action="conversation_reset_receipt_write_failed",
            )
            return {
                "command": prepared.to_public_dict(),
                "idempotent": False,
                "result": result_data,
                "conversation_cleared": True,
                "receipt_preserved": True,
            }
        else:
            try:
                code, message, result_data = self._execute_command(
                    command, actor_id=actor, is_superuser=is_superuser
                )
                resolved = command.resolve(
                    status="confirmed",
                    actor_id=actor,
                    resolved_at=now,
                    code=code,
                    message=message,
                )
            except ConversationError:
                raise
            except Exception as error:
                resolved = command.resolve(
                    status="failed",
                    actor_id=actor,
                    resolved_at=now,
                    code="command_failed",
                    message="命令执行失败，未确认任何新偏好",
                )
                result_data = {"changed": False}
                commands = [
                    resolved if item.command_id == command.command_id else item
                    for item in commands
                ]
                thread = replace(
                    thread,
                    updated_at=now,
                    revision=thread.revision + 1,
                    pending_command_ids=tuple(
                        item.command_id
                        for item in commands
                        if item.status == "pending_confirmation"
                    ),
                )
                self._repository.save_conversation_state(
                    thread, messages, commands, limit=self._message_limit
                )
                raise ConversationError(
                    "command_failed", "命令执行失败，原状态已保留", 500
                ) from error
        commands = [
            resolved if item.command_id == command.command_id else item
            for item in commands
        ]
        thread = replace(
            thread,
            updated_at=now,
            revision=thread.revision + 1,
            pending_command_ids=tuple(
                item.command_id
                for item in commands
                if item.status == "pending_confirmation"
            ),
        )
        self._repository.save_conversation_state(
            thread, messages, commands, limit=self._message_limit
        )
        return {
            "command": resolved.to_public_dict(),
            "idempotent": False,
            "result": result_data,
        }
