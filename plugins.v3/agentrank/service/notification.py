"""Agent 榜单通知确认服务。"""

import hashlib
import html
import json
import logging
from typing import Any, Optional

from app.schemas.types import MessageType, NotificationChannel

from ..adapter import notification as notice_adapter
from ..model import notification as notice_format
from ..model.board import RecommendationBoard
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.pending_center import PendingNotice
from .notification_format import compact_html
from .notification_type import resolve_notification_type
from .prompt import AGENT_DISPLAY_NAME_DEFAULT, configured_agent_display_name

logger = logging.getLogger(__name__)


STATUS_LABELS = {
    "playback_unavailable": "播放数据不可用",
    "emby_unavailable": "Emby 不可用",
    "permission_error": "权限不足",
    "transient_error": "临时错误",
    "configuration_error": "配置错误",
    "sample_insufficient": "播放样本不足",
    "candidate_insufficient": "候选数量不足",
    "recommendation_incomplete": "推荐榜单不足",
    "recommendation_degraded": "推荐榜单已降级",
    "profile_agent_failed": "画像 Agent 调用失败",
    "profile_validation_failed": "画像输出校验失败",
    "profile_save_failed": "画像保存失败",
    "policy_superseded": "偏好已更新，策略已过期",
    "candidate_failed": "候选采集失败",
    "candidate_filter_failed": "候选过滤失败",
    "candidate_snapshot_failed": "候选快照失败",
    "ranking_agent_failed": "排序 Agent 调用失败",
    "ranking_validation_failed": "排序输出校验失败",
    "ranking_save_failed": "榜单保存失败",
    "subscription_partial_failed": "部分订阅失败",
    "runtime_exception": "运行异常",
    "playback_reporting": "播放记录服务",
    "validation_failed": "输出校验失败",
    "agent_failed": "Agent 调用失败",
    "failed": "运行失败",
}

PENDING_TYPE_LABELS = {
    "proposal": "偏好理解",
    "question": "补充问询",
    "command": "操作确认",
}

_EXPLICIT_FEEDBACK_KINDS = frozenset(
    {"like", "dislike", "neutral", "ignore", "analysis_comment", "correction"}
)
_NOTIFICATION_SENT = "sent"
_NOTIFICATION_SUPPRESSED = "suppressed_unacted_duplicate"


def _safe_notice_text(value: Any) -> str:
    """移除异常消息中的地址、凭据与稳定 Emby 身份细节。"""
    return notice_format.safe_notice_text(value)


def _compact_text(value: Any, limit: int) -> str:
    """压缩通知字段中的空白并限制长度，避免榜单列被异常文本撑开。"""
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}…"


def failure_notice_text(
    status: str, run_id: str, message: str, old_board_preserved: bool,
) -> str:
    """为初始通知和原消息更新生成一致且脱敏的异常摘要。"""
    reason = _compact_text(_safe_notice_text(message), 240) or "未知异常"
    return "\n".join([
        f"状态：{STATUS_LABELS.get(str(status or ''), '运行异常')}",
        f"运行 ID：{_compact_text(run_id, 64) or '未生成'}",
        f"原因：{reason}",
        "旧榜单：已保留" if old_board_preserved else "旧榜单：无可用数据",
    ])


def _format_ranking_block(board: RecommendationBoard, html_mode: bool = False) -> str:
    """将推荐渲染为分项列表，Telegram 使用转义后的 HTML。"""
    lines = []
    for item in board.recommendations[:RECOMMENDATION_LIMIT]:
        title = _compact_text(item.title, 42) or "未命名条目"
        summary = _compact_text(item.summary, 64) or "暂无推荐摘要"
        reason = _compact_text(getattr(item, "reason", ""), 32) or summary
        if html_mode:
            title = f"<b>{int(item.rank):02d}. {compact_html(title, 100)}</b>"
            reason = compact_html(reason, 100)
            summary = compact_html(summary, 160)
        else:
            title = f"{int(item.rank):02d}. {title}"
        lines.append(f"{title}\n推荐：{reason}\n简介：{summary}")
    return "\n\n".join(lines)


def _recommendation_fingerprint(board: RecommendationBoard) -> str:
    """按候选集合生成忽略排序变化的榜单指纹。"""
    candidate_ids = sorted(
        {
            str(item.candidate_id or "").strip()
            for item in (board.recommendations or [])[:RECOMMENDATION_LIMIT]
            if str(item.candidate_id or "").strip()
        }
    )
    payload = json.dumps(candidate_ids, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class NotificationService:
    """优先发送 Telegram 自选订阅卡片，并保留摘要降级。"""

    def __init__(self, plugin: Any, interaction_service: Any = None, retry_service: Any = None):
        """绑定插件通知扩展点与可选 Telegram 交互服务。"""
        self._plugin = plugin
        self._interaction_service = interaction_service
        self._retry_service = retry_service

    def _agent_name(self) -> str:
        """读取当前配置的用户可见 Agent 名称。"""
        return configured_agent_display_name(
            getattr(self._plugin, "_config", {}).get(
                "agent_display_name", AGENT_DISPLAY_NAME_DEFAULT
            )
        )

    def _repository(self) -> Optional[Any]:
        """返回可选的 AgentRank 仓库；缺少仓库时跳过历史去重。"""
        repository = getattr(self._plugin, "_repository", None)
        if repository is None or not callable(
            getattr(repository, "load_run_history", None)
        ):
            return None
        return repository

    @staticmethod
    def _has_explicit_feedback(repository: Any, profile_id: str, run_id: str) -> bool:
        """判断指定榜单是否已有明确操作，不把无操作当成负向事实。"""
        load_events = getattr(repository, "load_feedback_events", None)
        if not callable(load_events):
            return False
        try:
            events = load_events(profile_id)
        except Exception:
            logger.exception(
                "AgentRank 读取榜单反馈失败，按未反馈处理 profile_id=%s run_id=%s",
                profile_id,
                run_id,
            )
            return False
        return any(
            str(getattr(event, "run_id", "") or "") == run_id
            and str(getattr(event, "status", "") or "") == "recorded"
            and str(getattr(event, "kind", "") or "") in _EXPLICIT_FEEDBACK_KINDS
            for event in events or ()
        )

    def _notification_state(
        self, board: RecommendationBoard, fingerprint: str
    ) -> str:
        """读取当前或上一份相同榜单的通知状态。"""
        repository = self._repository()
        if repository is None:
            return ""
        try:
            history = repository.load_run_history(board.profile_id)
        except Exception:
            logger.exception(
                "AgentRank 读取通知历史失败，跳过重复榜单抑制 profile_id=%s",
                board.profile_id,
            )
            return ""
        for run in history:
            run_id = str(getattr(run, "run_id", "") or "")
            metrics = dict(getattr(run, "metrics", {}) or {})
            if run_id == str(board.run_id or ""):
                if metrics.get("recommendation_notification_fingerprint") == fingerprint:
                    return str(metrics.get("recommendation_notification_status") or "")
                continue
            if (
                metrics.get("recommendation_notification_fingerprint") != fingerprint
                or metrics.get("recommendation_notification_status") != _NOTIFICATION_SENT
            ):
                continue
            if self._has_explicit_feedback(repository, board.profile_id, run_id):
                return ""
            return _NOTIFICATION_SUPPRESSED
        return ""

    def _record_notification_state(
        self, board: RecommendationBoard, fingerprint: str, status: str
    ) -> None:
        """把通知发送或抑制结果写入本轮运行指标。"""
        repository = self._repository()
        annotate_run = getattr(repository, "annotate_run", None) if repository else None
        if not callable(annotate_run) or not board.run_id:
            return
        try:
            annotate_run(
                profile_id=board.profile_id,
                run_id=board.run_id,
                status=str(board.status or "success"),
                metrics={
                    "recommendation_notification_fingerprint": fingerprint,
                    "recommendation_notification_status": status,
                },
            )
        except Exception:
            logger.exception(
                "AgentRank 写入通知状态失败 profile_id=%s run_id=%s",
                board.profile_id,
                board.run_id,
            )

    def send_confirmation(self, username: str, board: RecommendationBoard) -> bool:
        """发送榜单通知；无反馈的同榜单只发送一次。"""
        fingerprint = _recommendation_fingerprint(board)
        state = self._notification_state(board, fingerprint)
        if state in {_NOTIFICATION_SENT, _NOTIFICATION_SUPPRESSED}:
            if state == _NOTIFICATION_SUPPRESSED:
                self._record_notification_state(board, fingerprint, state)
            return state == _NOTIFICATION_SENT
        if self._interaction_service is not None:
            try:
                if self._interaction_service.start(board.profile_id, username, board):
                    self._record_notification_state(
                        board, fingerprint, _NOTIFICATION_SENT
                    )
                    return True
            except Exception:
                # Telegram 交互异常不得阻断榜单通知的摘要降级路径。
                logger.exception(
                    "AgentRank Telegram 交互通知失败，回退摘要 user=%s", username
                )
        ranking = _format_ranking_block(board)
        count = len(board.recommendations[:RECOMMENDATION_LIMIT])
        agent_name = self._agent_name()
        text = f"本轮 {agent_name} 推荐已生成，共 {count} 条：\n\n{ranking}"
        text += f"\n\n请前往 {agent_name} 手动订阅；此通知不会自动创建订阅。"
        html_text = (
            f"本轮 {html.escape(agent_name)} 推荐已生成，共 {count} 条：\n\n"
            f"{_format_ranking_block(board, html_mode=True)}\n\n"
            f"请前往 <b>{html.escape(agent_name)}</b> 手动订阅；此通知不会自动创建订阅。"
        )
        if notice_format.supports_rich_plugin_notice():
            try:
                board_link = notice_adapter.plugin_app_link(self._plugin)
            except Exception:
                logger.debug("AgentRank 榜单详情入口不可用", exc_info=True)
                board_link = ""
            card = notice_format.build_board_summary_card(
                agent_name=agent_name, count=count,
                items=board.recommendations[:RECOMMENDATION_LIMIT], run_id=board.run_id, link=board_link,
            )
            notice_adapter.post_card(
                self._plugin,
                mtype=resolve_notification_type(getattr(self._plugin, "_config", {}), MessageType),
                card=card, legacy_title=f"{agent_name}推荐确认", legacy_text=text,
                username=username, disable_web_page_preview=True,
            )
        else:
            self._post_summary(username, f"{agent_name}推荐确认", text, html_text)
        self._record_notification_state(board, fingerprint, _NOTIFICATION_SENT)
        return True

    def _post_summary(
        self, username: str, title: str, text: str, html_text: str
    ) -> None:
        """按通知源选择格式，消息中心只保存一份纯文本摘要。"""
        mtype = resolve_notification_type(
            getattr(self._plugin, "_config", {}), MessageType
        )
        try:
            configs = notice_adapter.notification_configs()
        except Exception:
            logger.warning("AgentRank 读取通知源失败，使用纯文本摘要", exc_info=True)
            configs = []
        common = {
            "mtype": mtype, "title": title, "username": username,
            "disable_web_page_preview": True,
        }
        if not configs:
            self._plugin.post_message(text=text, parse_mode="plain", **common)
            return
        for config in configs:
            if not config.enabled or mtype.value not in (config.switchs or []):
                continue
            is_telegram = str(config.type).lower() == "telegram"
            self._plugin.post_message(
                source=config.name,
                text=html_text if is_telegram else text,
                parse_mode="HTML" if is_telegram else "plain",
                save_history=False,
                **common,
            )
        self._plugin.post_message(
            channel=NotificationChannel.Web, text=text, parse_mode="plain", **common
        )

    def send_failure(
        self,
        username: str,
        status: str,
        run_id: str,
        message: str,
        old_board_preserved: bool,
        profile_id: str = "",
    ) -> None:
        """向目标用户发送一次简洁的 Agent 运行异常通知。"""
        text = failure_notice_text(status, run_id, message, old_board_preserved)
        kwargs = {}
        if profile_id and self._retry_service is not None and status not in notice_format.CONFIG_ERRORS:
            try:
                buttons = self._retry_service.create_buttons(
                    profile_id, username, run_id, text
                )
                if buttons:
                    kwargs["buttons"] = buttons
            except Exception:
                logger.warning("AgentRank 重试按钮创建失败，保留异常通知", exc_info=True)
        card = notice_format.build_run_failure_card(
            agent_name=self._agent_name(), status=status,
            status_label=STATUS_LABELS.get(str(status or ""), "运行异常"),
            run_id=run_id, message=message, old_board_preserved=old_board_preserved,
            can_retry=bool(kwargs.get("buttons")),
        )
        notice_adapter.post_card(
            self._plugin,
            mtype=resolve_notification_type(
                getattr(self._plugin, "_config", {}), MessageType
            ),
            card=card, legacy_title=f"{self._agent_name()}运行异常", legacy_text=text,
            username=username,
            **kwargs,
        )

    def _pending_detail_link(self) -> Any:
        """返回待处理中心深链；未配置外部域名时交给宿主默认详情链接。"""
        try:
            return notice_adapter.plugin_app_link(self._plugin, "?panel=pending")
        except Exception:
            return None

    def send_pending(
        self,
        username: str,
        notice: PendingNotice,
    ) -> bool:
        """发送安全待处理摘要，Telegram 可用时提供直接交互。"""
        if not isinstance(notice, PendingNotice):
            raise TypeError("notice must be PendingNotice")
        detail_link = self._pending_detail_link()
        if self._interaction_service is not None:
            start_pending = getattr(self._interaction_service, "start_pending", None)
            if callable(start_pending):
                try:
                    if start_pending(
                        username=username,
                        notice=notice,
                        detail_link=detail_link or "",
                    ):
                        return True
                except Exception:
                    logger.exception(
                        "AgentRank Telegram 待处理通知失败，回退普通通知 type=%s",
                        notice.item.item_type,
                    )
        item = notice.item
        label = PENDING_TYPE_LABELS.get(item.item_type, "待处理")
        lines = [
            f"类型：{label}",
            f"内容：{_compact_text(_safe_notice_text(item.summary), 240)}",
            "状态：尚未生效",
            f"请前往 {self._agent_name()} 的待处理区域处理。",
        ]
        card = notice_format.build_pending_notice_card(
            agent_name=self._agent_name(), item_type=item.item_type, type_label=label,
            summary=item.summary, requires_superuser=item.requires_superuser,
            allow_custom_answer=item.allow_custom_answer, link=detail_link or "",
        )
        kwargs = {
            "mtype": resolve_notification_type(
                getattr(self._plugin, "_config", {}), MessageType
            ),
            "username": username,
        }
        if detail_link and not notice_format.supports_rich_plugin_notice():
            kwargs["link"] = detail_link
        notice_adapter.post_card(
            self._plugin, card=card, legacy_title=f"{self._agent_name()}待处理",
            legacy_text="\n".join(lines), **kwargs,
        )
        return False
