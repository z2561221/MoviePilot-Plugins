"""榜单生成后处理、反馈通知与结果归因。"""

import logging
from typing import Any, Dict, List

from ..model.config import configured_identities
from .prompt import effective_persona_prompt
from .recommendation_support import _safe_agent_failure_reason


logger = logging.getLogger(__name__)


class RuntimeActions:
    """在当前实例内处理结果及待办通知。"""

    def _apply_post_action(
        self, profile_id: str, result: Any, *, source: str = "scheduled"
    ) -> None:
        """按动作模式执行通知或自动订阅后处理。"""
        inline_retry = source == "telegram_retry" and self._retry_card_key(profile_id) is not None
        status = getattr(result, "status", "")
        if status not in {"success", "recommendation_incomplete"}:
            if status not in {"", "running"}:
                if source != "manual" and not inline_retry:
                    self._notify_result_failure(profile_id, result)
            return
        mode = self.config.get("action_mode")
        board = getattr(result, "board", None)
        if mode == "notify":
            if not inline_retry and self.notification_service is not None and board is not None:
                self.notification_service.send_confirmation(
                    getattr(board, "username", "")
                    or self._display_name(profile_id, self.config),
                    board,
                )
            return
        if mode != "auto_subscribe" or self.subscription_service is None:
            return
        batch = self.subscription_service.subscribe_top_n(
            profile_id=profile_id,
            top_n=int(self.config.get("auto_subscribe_top_n") or 0),
            configured_limit=int(self.config.get("auto_subscribe_limit") or 0),
            confidence_threshold=float(
                self.config.get("confidence_threshold") or 0.0
            ),
        )
        result.subscription_result = batch
        repository = getattr(self.plugin, "_repository", None)
        failures = [
            f"{item_index}: {_safe_agent_failure_reason(item.message)}"
            for item_index, item in (
                (
                    getattr(board.recommendations[index], "candidate_id", str(index + 1))
                    if board is not None and index < len(board.recommendations)
                    else str(index + 1),
                    item,
                )
                for index, item in enumerate(batch.items)
            )
            if not item.success
        ]
        if batch.failure_count and not failures:
            failures.append(f"auto subscription: {batch.status}")
        if batch.status not in {"success", "disabled"}:
            result.status = "subscription_partial_failed"
            result.message = f"自动订阅部分失败：{batch.failure_count} 项"
            if board is not None:
                board.status = "subscription_partial_failed"
                board.message = result.message
                if repository is not None:
                    repository.save_board(board)
        if repository is not None and getattr(result, "run_id", ""):
            repository.annotate_run(
                profile_id=profile_id,
                run_id=result.run_id,
                status=result.status,
                metrics={
                    "subscription_success_count": batch.success_count,
                    "subscription_failure_count": batch.failure_count,
                },
                errors=failures,
            )

    def _notifications_enabled(self) -> bool:
        """返回当前配置是否允许发送 AgentRank 通知。"""
        return bool(self.config.get("notify", True))

    def _notify_result_failure(self, profile_id: str, result: Any) -> None:
        """发送一次结构化运行失败通知。"""
        if not self._notifications_enabled() or self.notification_service is None:
            return
        self.notification_service.send_failure(
            profile_id=profile_id,
            username=self._display_name(profile_id, self.config),
            status=str(getattr(result, "status", "failed") or "failed"),
            run_id=str(getattr(result, "run_id", "") or ""),
            message=str(getattr(result, "message", "") or "运行失败"),
            old_board_preserved=getattr(result, "board", None) is not None,
        )

    def _notify_exception(self, profile_id: str, stage: str, error: Exception) -> None:
        """发送未捕获运行异常通知。"""
        if not self._notifications_enabled() or self.notification_service is None:
            return
        self.notification_service.send_failure(
            profile_id=profile_id,
            username=self._display_name(profile_id, self.config),
            status="runtime_exception",
            run_id="",
            message=f"{stage}: {error}",
            old_board_preserved=True,
        )

    def _notify_feedback_attention(self, job: Any) -> None:
        """在反馈任务达到重试上限后发送不含事件载荷的通知。"""
        profile_id = str(getattr(job, "profile_id", "") or "").strip()
        event_id = str(getattr(job, "event_id", "") or "").strip()
        append_notice = getattr(
            self.conversation_service, "append_feedback_notice", None
        )
        if profile_id and event_id and callable(append_notice):
            actor_id = ""
            repository = getattr(self.plugin, "_repository", None)
            if repository is not None:
                event = next(
                    (
                        item
                        for item in repository.load_feedback_events(profile_id)
                        if item.event_id == event_id
                    ),
                    None,
                )
                actor_id = str(
                    getattr(event, "created_by_mp_user_id", "") or ""
                )
            append_notice(
                profile_id=profile_id,
                event_id=f"failed:{event_id}",
                actor_id=actor_id,
                content="这条反馈暂时没有理解完成，原始操作已经保留，可以稍后重试。",
            )
        if self._notifications_enabled() and self.notification_service is not None:
            self.notification_service.send_failure(
                username=self._display_name(profile_id, self.config),
                status="feedback_needs_attention",
                run_id="",
                message="反馈理解失败，原始操作已保留，可稍后重试",
                old_board_preserved=True,
            )

    def _notify_conversation_pending(self, command: Any) -> None:
        """把对话产生的操作确认同时投递到待办中心和 Telegram。"""
        if self.pending_center_service is None or self.notification_service is None:
            return
        notice = self.pending_center_service.notice_for_command(command)
        self._notify_pending_notice(notice)

    def _notify_pending_notice(self, notice: Any) -> None:
        """把已生成待办强制投递到 Telegram；通知开关不抑制待办。"""
        if notice is None or self.notification_service is None:
            return
        profile_id = str(getattr(getattr(notice, "item", None), "profile_id", "") or "")
        if not profile_id:
            return
        self.notification_service.send_pending(
            self._display_name(profile_id, self.config), notice
        )

    def _notify_feedback_completion(self, job: Any, result: Any) -> None:
        """把反馈理解结果收束为待办通知或 CinePilot Agent 可见回执。"""
        profile_id = str(getattr(job, "profile_id", "") or "").strip()
        event_id = str(getattr(job, "event_id", "") or "").strip()
        if not profile_id or not event_id:
            return
        notice = (
            self.pending_center_service.notice_for_event(profile_id, event_id)
            if self.pending_center_service is not None
            else None
        )
        if notice is not None:
            if self.notification_service is not None:
                self._notify_pending_notice(notice)
            return
        append_notice = getattr(
            self.conversation_service, "append_feedback_notice", None
        )
        if not callable(append_notice):
            return
        repository = getattr(self.plugin, "_repository", None)
        actor_id = ""
        candidate_id = str(getattr(result, "candidate_id", "") or "")
        title = "这条推荐"
        if repository is not None:
            events = repository.load_feedback_events(profile_id)
            event = next(
                (item for item in events if item.event_id == event_id), None
            )
            actor_id = str(
                getattr(event, "created_by_mp_user_id", "") or ""
            )
            board = repository.load_board(profile_id)
            if board is not None:
                candidate = next(
                    (
                        item
                        for item in board.recommendations
                        if item.candidate_id == candidate_id
                    ),
                    None,
                )
                if candidate is not None:
                    title = str(candidate.title or title)
        action = str(getattr(result, "action", "") or "")
        action_label = {
            "like": "点赞",
            "dislike": "点踩",
            "ignore": "忽略",
            "analysis_comment": "分析意见",
        }.get(action, "反馈")
        restatement = str(getattr(result, "restatement", "") or "").strip()
        detail = f"{restatement}。" if restatement else ""
        append_notice(
            profile_id=profile_id,
            event_id=event_id,
            actor_id=actor_id,
            candidate_id=candidate_id,
            content=(
                f"已完成对《{title}》的{action_label}理解。"
                f"{detail}当前不需要进一步确认。"
            ),
        )

    def _create_playback_calibration(self, profile_id: str) -> None:
        """首次画像运行后创建整体偏好校准问题并立即投递。"""
        repository = getattr(self.plugin, "_repository", None)
        if repository is None:
            return
        snapshot = repository.load_playback_snapshot(profile_id)
        if snapshot is None:
            return
        from .feedback_proposal import FeedbackProposalService

        event, created = FeedbackProposalService(
            repository,
            record_limit=int(self.config.get("analysis_record_limit") or 500),
            persona_prompt=effective_persona_prompt(
                self.config.get("persona_preset"), self.config.get("persona_prompt")
            ),
            interaction_mode=str(self.config.get("interaction_mode") or "auto"),
        ).create_playback_calibration(profile_id, snapshot)
        if event is None or not created or self.feedback_queue is None:
            return
        self.feedback_queue.enqueue_event(event)

    def notify_pending_event(self, profile_id: str, event_id: str) -> bool:
        """供手动同步等 API 把已生成问询立即投递到 Telegram。"""
        if self.pending_center_service is None:
            return False
        notice = self.pending_center_service.notice_for_event(profile_id, event_id)
        if notice is None:
            return False
        self._notify_pending_notice(notice)
        return True

    def verify_outcomes(self) -> List[Dict[str, Any]]:
        """复查全部配置画像的订阅、入库和播放归因。"""
        if (
            self._stopped
            or not self.config.get("enabled")
            or self.attribution_service is None
        ):
            return []
        results: List[Dict[str, Any]] = []
        for identity in configured_identities(self.config):
            try:
                result = self.attribution_service.verify_profile(identity.profile_id)
                results.append(result.to_dict())
            except Exception:
                logger.exception(
                    "AgentRank 结果归因复查失败 profile_id=%s",
                    identity.profile_id,
                )
                results.append(
                    {
                        "profile_id": identity.profile_id,
                        "checked": 0,
                        "advanced": 0,
                        "pending": 0,
                        "status": "verification_failed",
                    }
                )
        return results
