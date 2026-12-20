"""telegram_pending 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

import logging
import html
from datetime import timedelta
from typing import Any, Dict, List, Mapping, Optional
from app.schemas.types import MessageType, NotificationChannel
from ..adapter import notification as notice_adapter
from ..adapter.telegram_compat import telegram_message_not_found_guard
from ..model import notification as notice_format
from ..model.pending_center import PendingNotice
from ..model.telegram_pending import TelegramPendingSession
from .notification_type import resolve_notification_type
from .prompt import configured_agent_display_name


logger = logging.getLogger(__name__.rsplit(".", 1)[0] + ".telegram_interaction")


def _pending_message_sources(
    self, session: TelegramPendingSession
) -> List[str]:
    """返回原消息来源及当前可用插件来源，供删除和编辑回退。"""
    notification_type = resolve_notification_type(self._config, MessageType)
    sources: List[str] = []
    for source in (
        session.source,
        *self._notification_sources(notification_type),
    ):
        target = str(source or "").strip()
        if target and target not in sources:
            sources.append(target)
    return sources

def _pending_callback(
    self, token: str, action: str, argument: str = ""
) -> str:
    """生成紧凑的待处理回调数据。"""
    suffix = f":{argument}" if argument else ""
    value = (
        f"[PLUGIN]{self._plugin.__class__.__name__}|"
        f"{self.pending_callback_prefix}:{token}:{action}{suffix}"
    )
    if len(value.encode("utf-8")) > 64:
        raise ValueError("telegram pending callback_data exceeds 64 bytes")
    return value

def _pending_type_label(item_type: str) -> str:
    """返回 Telegram 待处理卡片的类型标签。"""
    return {
        "proposal": "偏好理解",
        "question": "需要补充",
        "command": "操作确认",
    }.get(str(item_type or ""), "待处理")

def _pending_buttons(
    self,
    session: TelegramPendingSession,
    notice: PendingNotice,

    *, _compact_text,
) -> List[List[Dict[str, str]]]:
    """生成直接答复、确认、拒绝、关闭与详情按钮。"""
    item = notice.item
    buttons: List[List[Dict[str, str]]] = []
    direct_allowed = bool(session.actor_id) and not item.requires_superuser
    if item.item_type == "question" and direct_allowed:
        for index, option in enumerate(item.options):
            buttons.append(
                [
                    {
                        "text": _compact_text(option.get("label"), 24),
                        "callback_data": self._pending_callback(
                            session.token, "o", str(index)
                        ),
                    }
                ]
            )
    elif item.item_type in {"proposal", "command"} and direct_allowed:
        confirm_text = "确认采纳" if item.item_type == "proposal" else "确认执行"
        reject_text = "拒绝采纳" if item.item_type == "proposal" else "拒绝执行"
        buttons.append(
            [
                {
                    "text": confirm_text,
                    "callback_data": self._pending_callback(session.token, "y"),
                },
                {
                    "text": reject_text,
                    "callback_data": self._pending_callback(session.token, "x"),
                },
            ]
        )
    if item.item_type == "question":
        buttons.append(
            [
                {
                    "text": "关闭问询",
                    "callback_data": self._pending_callback(session.token, "x"),
                }
            ]
        )
    final_row: List[Dict[str, str]] = []
    if session.detail_link:
        final_row.append({"text": "打开详情", "url": session.detail_link})
    if final_row:
        buttons.append(final_row)
    return buttons

def _response_value(response: Any, name: str, default: Any = None) -> Any:
    """读取宿主消息响应，兼容字典和 MessageResponse 对象。"""
    if isinstance(response, Mapping):
        return response.get(name, default)
    return getattr(response, name, default)

def _send_pending_card(
    self,
    session: TelegramPendingSession,
    message_payload: Dict[str, Any],
    card=None,
) -> bool:
    """同步发送待办卡片，仅在持久化消息身份后报告成功。"""
    if getattr(self._plugin, "chain", None) is not None:
        try:
            response = notice_adapter.send_direct_card(self._plugin, message_payload)
            if self._response_value(response, "success", False):
                message_id = self._response_value(response, "message_id")
                if message_id not in (None, ""):
                    session.message_id = str(message_id)
                    session.chat_id = str(
                        self._response_value(
                            response,
                            "chat_id",
                            session.telegram_userid,
                        )
                        or session.telegram_userid
                    )
                    session.source = str(
                        self._response_value(response, "source", "Telegram")
                        or "Telegram"
                    )
                    self._repository.save_telegram_pending_session(session)
                    if message_payload.get("buttons"):
                        try:
                            edited = notice_adapter.attach_card_buttons(
                                self._plugin, payload=message_payload, session=session, card=card,
                            )
                            if edited is False:
                                logger.warning(
                                    "AgentRank Telegram 待办按钮补挂失败 item_id=%s",
                                    session.item_id,
                                )
                        except Exception:
                            logger.exception(
                                "AgentRank Telegram 待办按钮补挂异常 item_id=%s",
                                session.item_id,
                            )
                    return True
                logger.warning(
                    "AgentRank Telegram 待办直发成功但缺少消息身份，"
                    "不建立交互会话 item_id=%s",
                    session.item_id,
                )
        except Exception:
            logger.exception("AgentRank Telegram 待办直接发送失败，回退普通通知")
    return False

def start_pending(
    self,
    *,
    username: str,
    notice: PendingNotice,
    detail_link: str = "",

    _compact_text,
) -> bool:
    """向已绑定 Telegram 的用户发送安全待处理交互卡片。"""
    if not isinstance(notice, PendingNotice):
        raise TypeError("notice must be PendingNotice")
    try:
        telegram_userid = self._target_adapter.resolve_userid(username)
    except Exception as error:
        logger.warning(
            "AgentRank Telegram 待处理目标解析失败 user=%s reason=%s",
            username,
            error,
        )
        return False
    if not telegram_userid:
        return False
    try:
        self.reconcile_pending_sessions()
    except Exception:
        logger.warning("AgentRank Telegram 新题投递前对账失败", exc_info=True)
    notification_type = resolve_notification_type(self._config, MessageType)
    notification_source = self._notification_source(notification_type)
    existing = self._repository.load_telegram_pending_sessions(
        notice.item.profile_id,
        notice.item.item_type,
        notice.item.item_id,
        status="",
    )
    if existing:
        if any(session.status == "open" for session in existing) or not notice.reopened:
            return True
    now = self._now_factory()
    token = str(self._token_factory() or "").strip()
    if not token or ":" in token:
        raise ValueError("invalid telegram pending token")
    item = notice.item
    session = TelegramPendingSession(
        token=token,
        profile_id=item.profile_id,
        username=username,
        telegram_userid=str(telegram_userid),
        item_type=item.item_type,
        item_id=item.item_id,
        actor_id=(
            str(notice.actor_id or "").strip()
            or f"telegram:{telegram_userid}"
        ),
        title=item.title,
        summary=item.summary,
        option_ids=[str(value.get("option_id") or "") for value in item.options],
        requires_superuser=item.requires_superuser,
        detail_link=detail_link,
        created_at=now.isoformat(),
        expires_at=(now + timedelta(hours=self.session_ttl_hours)).isoformat(),
    )
    lines = [
        f"<b>{html.escape(self._pending_type_label(item.item_type))}</b>",
        html.escape(_compact_text(item.summary, 240)),
        "",
        "<i>尚未写入长期画像，也不会自动执行操作。</i>",
    ]
    if item.requires_superuser:
        lines.extend(["", "此操作需要管理员在插件详情页确认。"])
    elif item.allow_custom_answer:
        lines.extend(["", "自定义回答请在插件详情页填写。"])
    with self._lock:
        self._repository.save_telegram_pending_session(session)
    message_payload = dict(
        channel=NotificationChannel.Telegram,
        source=notification_source,
        mtype=notification_type,
        title=f"{self._agent_label()} · 待处理",
        text="\n".join(lines),
        username=username,
        userid=session.telegram_userid,
        targets={"telegram_userid": session.telegram_userid},
        buttons=self._pending_buttons(session, notice),
        parse_mode="HTML",
        disable_web_page_preview=True,
        save_history=False,
    )
    card = None
    if notice_format.supports_rich_plugin_notice():
        card = notice_format.build_pending_notice_card(
            agent_name=self._agent_label(), item_type=item.item_type,
            type_label=self._pending_type_label(item.item_type), summary=item.summary,
            requires_superuser=item.requires_superuser, allow_custom_answer=item.allow_custom_answer,
            link=detail_link,
        )
        message_payload.pop("parse_mode")
        message_payload.update(card.rich_payload())
    delivered = (
        (self._send_pending_card(session, message_payload, card=card)
         if card is not None else self._send_pending_card(session, message_payload))
        if notification_source
        else False
    )
    if not notification_source:
        logger.warning(
            "AgentRank Telegram 未找到允许 %s 的启用配置，回退普通通知 item_id=%s",
            notification_type.value,
            session.item_id,
        )
    if delivered:
        return True
    with self._lock:
        self._repository.delete_telegram_pending_session(session.token)
    return False

def _post_pending_terminal(
    self,
    session: TelegramPendingSession,
    event_data: Dict[str, Any],
    text: str,

    *, _compact_text,
) -> bool:
    """删除待处理卡片；失败时原地收束为无按钮状态。"""
    deleted = self._delete_session_message(session)
    if not deleted:
        deleted = self._delete_original_message(event_data)
    if deleted:
        return True
    if self._edit_session_terminal(session, text):
        return True
    if notice_format.supports_rich_plugin_notice():
        return False
    notification_type = resolve_notification_type(self._config, MessageType)
    notification_source = self._notification_source(notification_type)
    payload = dict(
        channel=NotificationChannel.Telegram,
        mtype=notification_type,
        title=f"{self._agent_label()} · 已处理",
        text=html.escape(_compact_text(text, 300)),
        username=session.username,
        targets={"telegram_userid": session.telegram_userid},
        buttons=None,
        original_message_id=event_data.get("original_message_id"),
        original_chat_id=event_data.get("original_chat_id"),
        parse_mode="HTML",
        save_history=False,
    )
    if notification_source:
        payload["source"] = notification_source
    self._plugin.post_message(
        **payload,
    )
    return False

def resolve_pending_item(self, item: Any) -> int:
    """删除一个已处理事项关联的全部 Telegram 原交互消息。"""
    sessions = self._repository.load_telegram_pending_sessions(
        getattr(item, "profile_id", ""),
        getattr(item, "item_type", ""),
        getattr(item, "item_id", ""),
        status="",
    )
    resolved = 0
    if not sessions:
        logger.info(
            "AgentRank Telegram 待办无关联消息身份 type=%s item_id=%s",
            getattr(item, "item_type", ""),
            getattr(item, "item_id", ""),
        )
    for session in sessions:
        deleted = self._delete_session_message(session)
        terminalized = deleted
        if not deleted:
            terminalized = self._edit_session_terminal(
                session, "该事项已在其他终端处理。"
            )
        if terminalized:
            session.status = "resolved"
            session.message_id = ""
            session.chat_id = ""
            self._repository.save_telegram_pending_session(session)
            resolved += 1
            logger.info(
                "AgentRank Telegram 待办消息已收束 item_id=%s mode=%s source=%s",
                session.item_id,
                "delete" if deleted else "edit",
                session.source,
            )
        else:
            session.status = "open"
            self._repository.save_telegram_pending_session(session)
            logger.warning(
                "AgentRank Telegram 待办消息收束失败，保留重试 item_id=%s sources=%s",
                session.item_id,
                ",".join(self._pending_message_sources(session)) or "none",
            )
    return resolved

def reconcile_pending_sessions(self) -> int:
    """启动时清理已在其他终端完成但仍开放的 Telegram 卡片。"""
    item_loader = getattr(self._pending_center, "item", None)
    loader = getattr(
        self._repository, "load_all_telegram_pending_sessions", None
    )
    if not callable(item_loader) or not callable(loader):
        return 0
    pending_statuses = {
        "proposal": "pending_confirmation",
        "question": "pending",
        "command": "pending_confirmation",
    }
    reconciled = 0
    visited = set()
    sessions = loader(status="")
    logger.info(
        "AgentRank Telegram 待办会话对账扫描 count=%s",
        len(sessions),
    )
    for session in sessions:
        if not session.message_id:
            if session.status != "resolved" or session.chat_id:
                session.status = "resolved"
                session.chat_id = ""
                self._repository.save_telegram_pending_session(session)
            continue
        identity = (
            session.profile_id,
            session.item_type,
            session.item_id,
        )
        if identity in visited:
            continue
        visited.add(identity)
        try:
            item = item_loader(*identity)
        except Exception:
            continue
        if getattr(item, "status", "") == pending_statuses.get(
            session.item_type
        ):
            continue
        reconciled += self.resolve_pending_item(item)
    if reconciled:
        logger.info(
            "AgentRank Telegram 已追补收束历史待办消息 count=%s",
            reconciled,
        )
    return reconciled

def _delete_session_message(self, session: TelegramPendingSession) -> bool:
    """按持久化消息身份有界重试删除原卡片。"""
    if not session.message_id:
        return False
    sources = self._pending_message_sources(session)
    for attempt in range(self.pending_message_retry_attempts):
        for source in sources:
            try:
                with telegram_message_not_found_guard():
                    result = notice_adapter.delete_telegram_message(self._plugin, {
                        "channel": NotificationChannel.Telegram, "source": source,
                        "message_id": session.message_id, "chat_id": session.chat_id or None,
                    })
                if result is True:
                    session.source = source
                    return True
            except Exception:
                logger.warning(
                    "AgentRank Telegram 删除待办消息异常 item_id=%s source=%s attempt=%s",
                    session.item_id,
                    source,
                    attempt + 1,
                    exc_info=True,
                )
    return False

def _edit_session_terminal(
    self, session: TelegramPendingSession, text: str
,
    *, _compact_text,
) -> bool:
    """删除失败时有界重试原地编辑并移除按钮。"""
    if not session.message_id or not session.chat_id:
        return False
    rich = notice_format.supports_rich_plugin_notice()
    card = None
    if rich:
        card = notice_format.build_pending_notice_card(
            agent_name=self._agent_label(), item_type=session.item_type,
            type_label=self._pending_type_label(session.item_type), summary=session.summary,
            requires_superuser=session.requires_superuser, link=session.detail_link,
            terminal_message=text or "该事项已处理。",
        )
    sources = self._pending_message_sources(session)
    for attempt in range(self.pending_message_retry_attempts):
        for source in sources:
            try:
                with telegram_message_not_found_guard():
                    payload = dict(
                        channel=NotificationChannel.Telegram, source=source,
                        message_id=session.message_id, chat_id=session.chat_id,
                        title=f"{self._agent_label()} · 已处理", text=_compact_text(text, 300), buttons=None,
                    )
                    if card is not None:
                        payload.update(
                            title=card.title, text=card.render(html_mode=True), parse_mode="HTML",
                            metadata={"telegram_wait_for_edit_interval": True},
                        )
                    result = notice_adapter.edit_telegram_card(
                        self._plugin, payload, allow_chain_edit=True, prefer_module=rich,
                    )
                if result is True:
                    session.source = source
                    return True
            except Exception:
                logger.warning(
                    "AgentRank Telegram 编辑待办消息异常 item_id=%s source=%s attempt=%s",
                    session.item_id,
                    source,
                    attempt + 1,
                    exc_info=True,
                )
    return False

def _handle_pending_callback(
    self, event_data: Dict[str, Any]
) -> Optional[bool]:
    """处理待处理回调；不是本协议时返回 None。"""
    parsed = self._parse_pending_callback((event_data or {}).get("text"))
    if not parsed:
        return None
    channel = (event_data or {}).get("channel")
    if getattr(channel, "value", channel) != NotificationChannel.Telegram.value:
        return False
    token, action, argument = parsed
    with self._lock:
        session = self._repository.load_telegram_pending_session(token)
        if session is None:
            self._post_rejection(event_data, "待处理会话不存在或已清理。")
            return True
        if str(event_data.get("userid") or "") != session.telegram_userid:
            self._post_rejection(event_data, "这不是发送给你的待处理消息。")
            return True
        if session.is_expired(self._now_factory()):
            session.status = "expired"
            self._repository.save_telegram_pending_session(session)
            self._post_pending_terminal(
                session, event_data, "这条待处理通知已过期，请前往详情页查看。"
            )
            return True
        if session.status != "open":
            self._post_pending_terminal(
                session, event_data, "这条待处理通知已经处理，不会重复提交。"
            )
            return True
        get_state = getattr(self._plugin, "get_state", None)
        if callable(get_state) and not get_state():
            session.status = "disabled"
            self._repository.save_telegram_pending_session(session)
            self._post_pending_terminal(
                session, event_data, "插件当前已停用，待处理操作不会执行。"
            )
            return True
        if self._pending_center is None:
            self._post_pending_terminal(
                session, event_data, "待处理服务暂不可用，请前往详情页处理。"
            )
            return True
        if not session.actor_id:
            self._post_pending_terminal(
                session, event_data, "缺少可审计用户身份，请前往详情页处理。"
            )
            return True
        kwargs: Dict[str, Any] = {
            "profile_id": session.profile_id,
            "item_type": session.item_type,
            "item_id": session.item_id,
            "actor_id": session.actor_id,
            "is_superuser": False,
        }
        message = "待处理项已处理。"
        if action == "o" and session.item_type == "question":
            try:
                option_index = int(argument)
            except (TypeError, ValueError):
                option_index = -1
            if not 0 <= option_index < len(session.option_ids):
                return False
            kwargs.update(
                action="answer",
                option_id=session.option_ids[option_index],
                idempotency_key=(
                    f"telegram-pending:{session.token}:{session.option_ids[option_index]}"
                ),
            )
            message = f"回答已提交，{configured_agent_display_name(self._config.get('agent_display_name'))} 会异步重新理解。"
        elif action == "y" and not session.requires_superuser:
            kwargs["action"] = "confirm"
            message = "已确认并完成受控处理。"
        elif action == "y" and session.requires_superuser:
            self._post_pending_terminal(
                session, event_data, "该操作需要管理员在插件详情页确认。"
            )
            return True
        elif action == "x":
            kwargs["action"] = (
                "close" if session.item_type == "question" else "reject"
            )
            message = (
                "问询已关闭，不会形成负向偏好。"
                if session.item_type == "question"
                else "已拒绝，本次内容不会生效。"
            )
        else:
            return False
        try:
            self._pending_center.respond(**kwargs)
        except Exception as error:
            safe = getattr(error, "message", "待处理失败，请前往详情页重试")
            self._post_pending_terminal(session, event_data, str(safe))
            return True
        terminalized = self._post_pending_terminal(session, event_data, message)
        session.status = "resolved" if terminalized else "open"
        if terminalized:
            session.message_id = ""
            session.chat_id = ""
        self._repository.save_telegram_pending_session(session)
        return True
