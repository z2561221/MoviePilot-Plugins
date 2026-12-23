"""Telegram 单页榜单与待订阅选择交互服务。"""

import html
import logging
import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.schemas.types import MessageType, NotificationChannel

from ..adapter import notification as notice_adapter
from ..adapter.telegram import TelegramTargetAdapter
from ..adapter.telegram_compat import telegram_message_not_found_guard
from ..model import notification as notice_format
from ..model.board import RecommendationBoard, RecommendationItem
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.pending_center import PendingNotice
from ..model.telegram_pending import TelegramPendingSession
from ..model.telegram_selection import TelegramSelectionSession
from . import telegram_pending
from .notification_format import caption_units, compact_html
from .notification_type import resolve_notification_type
from .prompt import AGENT_DISPLAY_NAME_DEFAULT, configured_agent_display_name

logger = logging.getLogger(__name__)

def _compact_text(value: Any, limit: int) -> str:
    """压缩连续空白并限制 Telegram 卡片字段长度。"""
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}…"


class TelegramSelectionService:
    """管理 Telegram 单页榜单、待订阅选择与最终确认。"""

    callback_prefix = "ar"
    pending_callback_prefix = "arp"
    session_ttl_hours = 24
    caption_limit = 1024
    pending_message_retry_attempts = 2

    def __init__(
        self,
        plugin: Any,
        repository: Any,
        subscription_service: Any,
        config: Dict[str, Any],
        pending_center: Any = None,
        target_adapter: Any = None,
        token_factory: Callable[[], str] = None,
        now_factory: Callable[[], datetime] = None,
    ):
        """绑定插件、仓库、订阅安全链与可替换测试依赖。"""
        self._plugin = plugin
        self._repository = repository
        self._subscription_service = subscription_service
        self._config = config
        self._pending_center = pending_center
        self._target_adapter = target_adapter or TelegramTargetAdapter()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(7))
        self._now_factory = now_factory or (lambda: datetime.now(timezone.utc))
        self._lock = threading.RLock()

    def _agent_label(self) -> str:
        """返回 Telegram 用户可见的 Agent 标签。"""
        return configured_agent_display_name(
            self._config.get("agent_display_name", AGENT_DISPLAY_NAME_DEFAULT)
        )

    def set_pending_center(self, service: Any) -> None:
        """绑定统一待处理中心，供运行时完成依赖组装。"""
        self._pending_center = service

    @staticmethod
    def _notification_sources(notification_type: MessageType) -> List[str]:
        """返回所有允许当前通知类型的启用 Telegram 配置名。"""
        return notice_adapter.telegram_notification_sources(notification_type)

    @classmethod
    def _notification_source(
        cls, notification_type: MessageType
    ) -> Optional[str]:
        """返回允许当前通知类型的首个启用 Telegram 配置名。"""
        sources = cls._notification_sources(notification_type)
        return sources[0] if sources else None

    def _pending_message_sources(
        self, session: TelegramPendingSession
    ) -> List[str]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._pending_message_sources(self, session)

    @staticmethod
    def _ranked_items(board: RecommendationBoard) -> List[RecommendationItem]:
        """返回稳定排序且不超过固定榜单数量的项目。"""
        return sorted(
            list(board.recommendations or []),
            key=lambda item: (int(item.rank), str(item.candidate_id)),
        )[:RECOMMENDATION_LIMIT]

    @staticmethod
    def _item_map(board: RecommendationBoard) -> Dict[str, RecommendationItem]:
        """按候选标识建立当前榜单项目索引。"""
        return {
            str(item.candidate_id): item
            for item in TelegramSelectionService._ranked_items(board)
        }

    @staticmethod
    def _linked_title(item: RecommendationItem) -> str:
        """返回带 TMDB 详情链接的安全标题，缺少有效 ID 时使用纯文本。"""
        title = compact_html(_compact_text(notice_format.safe_notice_text(item.title), 14) or "未命名条目", 36)
        tmdb_id = str((item.source_ids or {}).get("tmdb") or "").strip()
        if not tmdb_id.isdigit() or len(tmdb_id) > 20:
            return title
        media_path = "movie" if item.media_type == "movie" else "tv"
        url = f"https://www.themoviedb.org/{media_path}/{tmdb_id}"
        return f'<a href="{html.escape(url, quote=True)}">{title}</a>'

    def _image_url(self, item: RecommendationItem) -> Optional[str]:
        """返回榜首横版封面，缺失时回退到可抓取的海报地址。"""
        backdrop = str(getattr(item, "backdrop_path", "") or "").strip()
        if backdrop.lower().startswith(("http://", "https://")):
            return backdrop
        service = getattr(self._plugin, "_poster_service", None)
        poster = str(item.poster_path or "").strip()
        if service is not None and hasattr(service, "thumbnail_url"):
            poster = str(service.thumbnail_url(poster) or "").strip()
        if poster.lower().startswith(("http://", "https://")):
            return poster
        return None

    def _callback(self, token: str, action: str, argument: str = "") -> str:
        """生成符合 MoviePilot 插件格式且不超过 64 字节的回调。"""
        suffix = f":{argument}" if argument else ""
        value = (
            f"[PLUGIN]{self._plugin.__class__.__name__}|"
            f"{self.callback_prefix}:{token}:{action}{suffix}"
        )
        if len(value.encode("utf-8")) > 64:
            raise ValueError("telegram callback_data exceeds 64 bytes")
        return value

    def _pending_callback(
        self, token: str, action: str, argument: str = ""
    ) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._pending_callback(self, token, action, argument)

    @staticmethod
    def _pending_type_label(item_type: str) -> str:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._pending_type_label(item_type)

    def _pending_buttons(
        self,
        session: TelegramPendingSession,
        notice: PendingNotice,
    ) -> List[List[Dict[str, str]]]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._pending_buttons(self, session, notice, _compact_text=_compact_text)

    @staticmethod
    def _response_value(response: Any, name: str, default: Any = None) -> Any:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._response_value(response, name, default)

    def _send_pending_card(
        self,
        session: TelegramPendingSession,
        message_payload: Dict[str, Any],
        card=None,
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._send_pending_card(self, session, message_payload, card)

    def start_pending(
        self,
        *,
        username: str,
        notice: PendingNotice,
        detail_link: str = "",
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending.start_pending(
            self,
            username=username,
            notice=notice,
            detail_link=detail_link,
            _compact_text=_compact_text,
        )

    @staticmethod
    def _parse_pending_callback(
        text: str,
    ) -> Optional[Tuple[str, str, str]]:
        """解析 Telegram 待处理回调。"""
        parts = str(text or "").split(":", 3)
        if len(parts) < 3 or parts[0] != TelegramSelectionService.pending_callback_prefix:
            return None
        token = parts[1].strip()
        action = parts[2].strip()
        argument = parts[3].strip() if len(parts) == 4 else ""
        if not token or not action:
            return None
        return token, action, argument

    def _post_pending_terminal(
        self,
        session: TelegramPendingSession,
        event_data: Dict[str, Any],
        text: str,
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._post_pending_terminal(
            self,
            session,
            event_data,
            text,
            _compact_text=_compact_text,
        )

    def resolve_pending_item(self, item: Any) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending.resolve_pending_item(self, item)

    def reconcile_pending_sessions(self) -> int:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending.reconcile_pending_sessions(self)

    def _delete_session_message(self, session: TelegramPendingSession) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._delete_session_message(self, session)

    def _edit_session_terminal(
        self, session: TelegramPendingSession, text: str
    ) -> bool:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._edit_session_terminal(self, session, text, _compact_text=_compact_text)

    def _handle_pending_callback(
        self, event_data: Dict[str, Any]
    ) -> Optional[bool]:
        """沿用原门面入口，委托内聚子域并保留实例方法分派。"""
        return telegram_pending._handle_pending_callback(self, event_data)

    def _selection_detail_link(self) -> str:
        """显式取得宿主默认详情链接，使发送与长度预算使用同一地址。"""
        return notice_adapter.plugin_installed_link(self._plugin) or ""

    def _single_page_payload(
        self,
        session: TelegramSelectionSession,
        board: RecommendationBoard,
        notice: str = "",
        *,
        title: str = "",
        detail_link: str = "",
    ) -> Tuple[str, List[List[Dict[str, str]]], Optional[str]]:
        """在完整图片说明预算内生成五条简明推荐及编号按钮。"""
        item_map = self._item_map(board)
        items = [
            item_map[candidate_id]
            for candidate_id in session.candidate_ids
            if candidate_id in item_map
        ]
        total = len(items)
        lines = [
            f"已选 <b>{len(session.selected_ids)}</b> / {total}",
            "",
        ]
        buttons: List[List[Dict[str, str]]] = []
        choice_buttons: List[Dict[str, str]] = []
        reason_slots = []
        for index, item in enumerate(items):
            candidate_id = str(item.candidate_id)
            selected = candidate_id in session.selected_ids
            linked_title = self._linked_title(item)
            year = compact_html(item.year, 6)
            if index:
                lines.append("")
            title_line = f"<code>{index + 1:02d}</code> {linked_title}"
            if year:
                title_line = f"{title_line} · {year}"
            if selected:
                title_line += "　✓"
            lines.extend([title_line, ""])
            reason_slots.append((len(lines) - 1, notice_format.safe_notice_text(item.reason) or "暂无推荐理由"))
            choice_buttons.append(
                {
                    "text": f"✓{index + 1:02d}" if selected else f"{index + 1:02d}",
                    "callback_data": self._callback(session.token, "t", str(index)),
                }
            )
        if notice:
            lines.extend(["", f"<i>{compact_html(notice_format.safe_notice_text(notice), 80)}</i>"])
        buttons.extend(
            choice_buttons[index : index + 5]
            for index in range(0, len(choice_buttons), 5)
        )
        buttons.append(
            [
                {
                    "text": "清空选择",
                    "callback_data": self._callback(session.token, "e"),
                },
                {
                    "text": f"确认订阅（{len(session.selected_ids)}）",
                    "callback_data": self._callback(session.token, "c"),
                },
                {
                    "text": "关闭榜单",
                    "callback_data": self._callback(session.token, "x"),
                },
            ]
        )
        title = title or notice_format.BOARD_SELECTION_TITLE
        available = self.caption_limit - 1 - caption_units(
            title, "\n".join(lines), detail_link
        )
        reason_limit = min(96, available // max(total, 1))
        if reason_limit < 2:
            raise ValueError("telegram single-page caption has no room for recommendations")
        for position, reason in reason_slots:
            lines[position] += compact_html(reason, reason_limit)
        text = "\n".join(lines)
        if caption_units(title, text, detail_link) >= self.caption_limit:
            raise ValueError("telegram single-page caption exceeds safe character limit")
        return text, buttons, self._image_url(items[0]) if items else None

    def _post(
        self,
        session: TelegramSelectionSession,
        board: RecommendationBoard,
        event_data: Dict[str, Any] = None,
        notice: str = "",
    ) -> None:
        """发送单页榜单卡片或原地更新选择状态。"""
        event_data = event_data or {}
        title = notice_format.BOARD_SELECTION_TITLE
        detail_link = self._selection_detail_link()
        text, buttons, image = self._single_page_payload(
            session, board, notice, title=title, detail_link=detail_link
        )
        original_message_id = event_data.get("original_message_id")
        payload = {
            "channel": NotificationChannel.Telegram,
            "source": event_data.get("source"),
            "mtype": resolve_notification_type(self._config, MessageType),
            "title": title,
            "text": text,
            "image": image,
            "link": detail_link,
            "username": session.username,
            "targets": {"telegram_userid": session.telegram_userid},
            "buttons": buttons,
            "original_message_id": original_message_id,
            "original_chat_id": event_data.get("original_chat_id"),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "save_history": not bool(original_message_id),
        }
        if notice_format.supports_rich_plugin_notice():
            item_map = self._item_map(board)
            items = [
                item_map[candidate_id]
                for candidate_id in session.candidate_ids
                if candidate_id in item_map
            ]
            card = notice_format.build_board_selection_card(
                title=title, selected_ids=session.selected_ids, items=items,
                notice=notice,
            )
            rich_payload = card.rich_payload()
            # Web/AppPush consume the structured content; Telegram still needs its
            # bounded HTML caption and callback buttons from the legacy payload.
            rich_payload["text"] = text
            payload.update(rich_payload)
        self._plugin.post_message(**payload)

    def _post_terminal(
        self,
        session: TelegramSelectionSession,
        event_data: Dict[str, Any],
        title: str,
        text: str,
    ) -> None:
        """关闭或失效时清理选片卡，删除失败则尝试在原卡收尾。"""
        if notice_format.supports_rich_plugin_notice():
            if not self._delete_original_message(event_data):
                if not event_data.get("original_message_id") or not event_data.get("original_chat_id"):
                    return
                try:
                    notice_adapter.edit_telegram_card(self._plugin, {
                        "channel": NotificationChannel.Telegram, "source": event_data.get("source"),
                        "message_id": event_data.get("original_message_id"),
                        "chat_id": event_data.get("original_chat_id"),
                        "title": title, "text": text, "parse_mode": "HTML", "buttons": None,
                        "metadata": {"telegram_wait_for_edit_interval": True},
                    }, allow_chain_edit=True)
                except Exception:
                    logger.warning("AgentRank Telegram 榜单终态编辑失败，保留原卡片", exc_info=True)
            return
        board = (
            self._repository.load_board(session.profile_id)
            if session.profile_id
            else None
        )
        items = self._ranked_items(board) if board is not None else []
        image = self._image_url(items[0]) if items else None
        deleted = self._delete_original_message(event_data)
        self._plugin.post_message(
            channel=NotificationChannel.Telegram,
            source=event_data.get("source"),
            mtype=resolve_notification_type(self._config, MessageType),
            title=title,
            text=text,
            image=image,
            username=session.username,
            targets={"telegram_userid": session.telegram_userid},
            buttons=None,
            original_message_id=(
                None if deleted else event_data.get("original_message_id")
            ),
            original_chat_id=(
                None if deleted else event_data.get("original_chat_id")
            ),
            parse_mode="HTML",
            disable_web_page_preview=True,
            save_history=False,
        )

    def _delete_original_message(self, event_data: Dict[str, Any]) -> bool:
        """通过 MoviePilot 消息链删除原 Telegram 交互卡片。"""
        message_id = (event_data or {}).get("original_message_id")
        if message_id in (None, ""):
            return False
        try:
            with telegram_message_not_found_guard():
                return bool(
                    notice_adapter.delete_telegram_message(self._plugin, {
                        "channel": NotificationChannel.Telegram,
                        "source": (event_data or {}).get("source"), "message_id": message_id,
                        "chat_id": (event_data or {}).get("original_chat_id"),
                    })
                )
        except Exception:
            logger.exception("AgentRank Telegram 原交互消息删除失败，回退原地编辑")
            return False

    def _post_rejection(self, event_data: Dict[str, Any], text: str) -> None:
        """向越权点击者单独发送拒绝提示，不修改原卡片。"""
        self._plugin.post_message(
            channel=NotificationChannel.Telegram,
            source=event_data.get("source"),
            mtype=resolve_notification_type(self._config, MessageType),
            title=self._agent_label(),
            text=html.escape(text),
            targets={"telegram_userid": str(event_data.get("userid") or "")},
            parse_mode="HTML",
            save_history=False,
        )

    @staticmethod
    def _parse_callback(text: str) -> Optional[Tuple[str, str, str]]:
        """解析插件消息事件中的紧凑选择回调。"""
        parts = str(text or "").split(":", 3)
        if len(parts) < 3 or parts[0] != TelegramSelectionService.callback_prefix:
            return None
        token = parts[1].strip()
        action = parts[2].strip()
        argument = parts[3].strip() if len(parts) == 4 else ""
        if not token or not action:
            return None
        return token, action, argument

    def start(self, profile_id: str, username: str, board: RecommendationBoard) -> bool:
        """为指定画像创建 Telegram 卡片，显示名只用于发送目标。"""
        target = str(profile_id or "").strip()
        if not target or board.profile_id != target:
            raise ValueError("telegram selection profile_id does not match board")
        items = self._ranked_items(board)
        if not items:
            return False
        try:
            telegram_userid = self._target_adapter.resolve_userid(username)
        except Exception as error:
            logger.warning("AgentRank Telegram 用户目标解析失败 user=%s reason=%s", username, error)
            return False
        if not telegram_userid:
            logger.info("AgentRank 用户未绑定 Telegram，回退摘要通知 user=%s", username)
            return False
        now = self._now_factory()
        token = str(self._token_factory() or "").strip()
        if not token or ":" in token:
            raise ValueError("invalid telegram selection token")
        session = TelegramSelectionSession(
            token=token,
            username=username,
            profile_id=target,
            telegram_userid=str(telegram_userid),
            run_id=board.run_id,
            candidate_ids=[str(item.candidate_id) for item in items],
            created_at=now.isoformat(),
            expires_at=(now + timedelta(hours=self.session_ttl_hours)).isoformat(),
        )
        with self._lock:
            self._repository.save_telegram_session(session)
        self._post(session, board)
        return True

    def _confirm(
        self,
        session: TelegramSelectionSession,
        event_data: Dict[str, Any],
    ) -> None:
        """逐项执行既有订阅安全链并把原消息编辑为结果摘要。"""
        if not session.selected_ids:
            self._repository.save_telegram_session(session)
            board = self._repository.load_board(session.profile_id)
            if board is not None:
                self._post(session, board, event_data, "请至少选择一部作品后再确认。")
            return
        session.status = "processing"
        self._repository.save_telegram_session(session)
        results = []
        threshold = float(self._config.get("confidence_threshold") or 0.0)
        board = self._repository.load_board(session.profile_id)
        item_map = self._item_map(board) if board is not None else {}
        for candidate_id in session.candidate_ids:
            if candidate_id not in session.selected_ids:
                continue
            item = item_map.get(candidate_id)
            try:
                result = self._subscription_service.subscribe(
                    session.profile_id, candidate_id, threshold
                )
                if result.success:
                    outcome = "created" if result.changed else "existing"
                    reason = ""
                else:
                    outcome, reason = "failed", result.message
            except Exception as error:
                outcome, reason = "failed", notice_format.safe_notice_text(error) or "订阅异常"
                # 只记录脱敏后的异常和原始调用位置。
                safe_error = RuntimeError(reason)
                logger.warning("AgentRank Telegram 订阅异常：%s", type(error).__name__,
                               exc_info=(type(safe_error), safe_error, error.__traceback__))
            results.append((getattr(item, "title", ""), outcome, reason))
        session.status = "completed"
        self._repository.save_telegram_session(session)
        card = notice_format.build_subscription_receipt_card(results)
        self._edit_receipt(event_data, card)

    def _edit_receipt(self, event_data: dict[str, Any], card: notice_format.Card) -> None:
        """仅更新已确认的选片卡，编辑失败也不触发新的投递或订阅。"""
        message_id = event_data.get("original_message_id")
        chat_id = event_data.get("original_chat_id")
        if not message_id or not chat_id:
            logger.warning("AgentRank 订阅回执缺少原消息身份")
            return
        payload = {
            "channel": NotificationChannel.Telegram, "source": event_data.get("source"),
            "message_id": message_id, "chat_id": chat_id, "buttons": None,
        }
        if notice_format.supports_rich_plugin_notice():
            payload.update(card.edit_payload())
        else:
            payload.update(title=card.title, text=card.render(include_title=False), parse_mode="plain")
        try:
            if notice_adapter.edit_telegram_card(self._plugin, payload, allow_chain_edit=True) is not True:
                logger.warning("AgentRank Telegram 订阅回执未能更新原消息")
        except Exception:
            logger.warning("AgentRank Telegram 订阅回执编辑失败", exc_info=True)

    def handle_callback(self, event_data: Dict[str, Any]) -> bool:
        """处理 MoviePilot MessageAction 传入的 Telegram 轮播回调。"""
        pending_result = self._handle_pending_callback(event_data)
        if pending_result is not None:
            return pending_result
        parsed = self._parse_callback((event_data or {}).get("text"))
        if not parsed:
            return False
        channel = (event_data or {}).get("channel")
        if getattr(channel, "value", channel) != NotificationChannel.Telegram.value:
            return False
        token, action, argument = parsed
        with self._lock:
            session = self._repository.load_telegram_session(token)
            if session is None:
                self._post_rejection(event_data, "本轮选择会话不存在或已清理。")
                return True
            if str(event_data.get("userid") or "") != session.telegram_userid:
                self._post_rejection(event_data, "这不是发送给你的榜单，无法操作。")
                return True
            if session.status in {"processing", "completed"}:
                return True
            if not session.profile_id:
                session.status = "stale"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 会话已失效",
                    "旧版选择会话缺少稳定画像身份，无法继续创建订阅。",
                )
                return True
            if session.is_expired(self._now_factory()):
                session.status = "expired"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 会话已过期",
                    "本轮选择已超过 24 小时，请等待或生成新榜单。",
                )
                return True
            terminal_messages = {
                "cancelled": (
                    "榜单中心 · 已关闭",
                    "本轮选择已经关闭，没有创建任何新订阅。",
                ),
                "stale": (
                    "榜单中心 · 榜单已更新",
                    "这条通知对应的榜单已经失效，请使用最新榜单通知。",
                ),
                "disabled": (
                    "榜单中心 · 插件已停用",
                    "插件当前已停用，旧榜单不会继续创建订阅。",
                ),
            }
            if session.status in terminal_messages:
                title, text = terminal_messages[session.status]
                self._post_terminal(session, event_data, title, text)
                return True
            if session.status != "open":
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 正在处理",
                    "本轮订阅正在处理，请勿重复提交。",
                )
                return True
            get_state = getattr(self._plugin, "get_state", None)
            if callable(get_state) and not get_state():
                session.status = "disabled"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 插件已停用",
                    "插件当前已停用，旧榜单不会继续创建订阅。",
                )
                return True
            board = self._repository.load_board(session.profile_id)
            if board is None or board.run_id != session.run_id:
                session.status = "stale"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 榜单已更新",
                    "这条通知对应的榜单已失效，请使用最新榜单通知。",
                )
                return True
            item_map = self._item_map(board)
            if any(candidate_id not in item_map for candidate_id in session.candidate_ids):
                session.status = "stale"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 榜单已变化",
                    "候选内容已经变化，请使用最新榜单通知。",
                )
                return True
            total = len(session.candidate_ids)
            notice = ""
            if action == "t":
                try:
                    index = int(argument) if argument else session.current_index
                except (TypeError, ValueError):
                    index = -1
                if not 0 <= index < total:
                    return False
                candidate_id = session.candidate_ids[index]
                if candidate_id in session.selected_ids:
                    session.selected_ids.remove(candidate_id)
                else:
                    session.selected_ids.append(candidate_id)
                    session.selected_ids = [
                        value
                        for value in session.candidate_ids
                        if value in session.selected_ids
                    ]
            elif action == "e":
                session.selected_ids = []
            elif action == "d":
                try:
                    index = int(argument)
                except (TypeError, ValueError):
                    index = -1
                if 0 <= index < total:
                    candidate_id = session.candidate_ids[index]
                    if candidate_id in session.selected_ids:
                        session.selected_ids.remove(candidate_id)
            elif action in {"p", "n", "s", "b"}:
                notice = "通知已升级为单页，请直接点击编号选择。"
            elif action == "c":
                self._confirm(session, event_data)
                return True
            elif action == "x":
                session.status = "cancelled"
                self._repository.save_telegram_session(session)
                self._post_terminal(
                    session,
                    event_data,
                    "榜单中心 · 已关闭",
                    "本轮选择已关闭，没有创建任何新订阅。",
                )
                return True
            else:
                return False
            self._repository.save_telegram_session(session)
            self._post(session, board, event_data, notice)
            return True
