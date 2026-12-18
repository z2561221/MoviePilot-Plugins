"""读取宿主通知路由与管理员个人 Telegram 绑定，不连接通知客户端。"""

import re
from urllib.parse import quote

from app.schemas.types import NotificationChannel
from app.sdk.logging import logger

from ..model import notification as fmt


def destinations(message_type) -> list[dict]:
    """显式尊重渠道启用及分类开关，再按来源发送以免 Telegram 双发。"""
    from app.sdk.services import ServiceConfigHelper

    configs = ServiceConfigHelper.get_notification_configs() or []
    return list({
        config.name: {"id": str(getattr(config, "id", "") or ""), "name": config.name, "type": config.type.lower()}
        for config in configs
        if config.enabled and config.name and config.type and message_type.value in (config.switchs or [])
    }.values())


def telegram_userid() -> str:
    """使用公开 UserOper 合同读取管理员绑定，群聊 ID 不能充当操作人。"""
    from app.db.oper.user import UserOper
    from app.sdk.config import settings

    user = UserOper().get_by_name(settings.SUPERUSER)
    if not user or not user.is_active or not user.is_superuser:
        return ""
    targets = user.settings
    value = str((targets if isinstance(targets, dict) else {}).get("telegram_userid") or "").strip()
    return value if re.fullmatch(r"[1-9][0-9]{0,19}", value) else ""


def detail_link(plugin) -> str:
    """复用宿主的登录态插件页面，不把 API 凭据放进通知链接。"""
    from app.sdk.config import settings

    plugin_id = quote(plugin.__class__.__name__, safe="")
    return settings.MP_DOMAIN(f"#/plugins?tab=installed&id={plugin_id}") or ""


def _card_payload(card, legacy_title, legacy_text):
    """按宿主能力生成通知正文，旧宿主完全不接收新增参数。"""
    if fmt.supports_rich_plugin_notice():
        return card.rich_payload()
    return {"title": legacy_title, "text": legacy_text, "parse_mode": "plain"}


def post_card(plugin, *, mtype, card, legacy_title, legacy_text, source=None, channel=None,
              userid=None, targets=None, buttons=None, link=None):
    """透传已选路由并提交一次通知；失败交由业务层决定节流或认领结果。"""
    route = {"source": source, "channel": channel, "userid": userid, "targets": targets,
             "buttons": buttons, "link": link}
    result = plugin.post_message(mtype=mtype, **{key: value for key, value in route.items() if value is not None},
                                 **_card_payload(card, legacy_title, legacy_text))
    if result is False:
        raise RuntimeError("通知渠道拒绝提交")
    return result


def edit_or_reply_card(plugin, *, data, mtype, card, legacy_title, legacy_text, buttons=None,
                       edit=True, before_post=None):
    """先编辑原 Telegram 卡，失败只发无按钮回执；注入检查保留业务代次边界。"""
    if edit:
        edit_message = getattr(getattr(plugin, "chain", None), "run_module", None)
        if callable(edit_message):
            rich_terminal = fmt.supports_rich_plugin_notice() and buttons is None
            payload = {
                "channel": NotificationChannel.Telegram, "source": data["source"],
                "message_id": data["original_message_id"], "chat_id": data["original_chat_id"],
                "title": card.title if rich_terminal else legacy_title,
                "text": card.render(html_mode=True) if rich_terminal else legacy_text,
                "parse_mode": "HTML" if rich_terminal else "plain", "buttons": buttons,
            }
            if rich_terminal:
                payload["metadata"] = {"telegram_wait_for_edit_interval": True}
            try:
                if edit_message("edit_message", **payload) is True:
                    return
            except Exception:
                logger.warning("豆瓣中心：原观察卡片编辑失败，改为无按钮回执")
    if before_post is not None:
        before_post()
    return plugin.post_message(
        channel=NotificationChannel.Telegram, source=data["source"], userid=str(data["userid"]),
        targets={"telegram_userid": str(data["userid"])}, mtype=mtype, buttons=None,
        **_card_payload(card, legacy_title, legacy_text),
    )
