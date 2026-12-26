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


def _card_payload(card):
    """按宿主能力生成通知正文，旧宿主完全不接收新增参数。"""
    if fmt.supports_rich_plugin_notice():
        return card.rich_payload()
    return {"title": card.title, "text": card.plain_text(), "parse_mode": "plain"}


def post_card(plugin, *, mtype, card, source=None, channel=None,
              userid=None, targets=None, buttons=None, link=None, image=None):
    """透传已选路由与可选安全封面并提交一次通知；失败交由业务层决定节流或认领结果。"""
    resolved_image = image if image is not None else (card.image or None)
    route = {"source": source, "channel": channel, "userid": userid, "targets": targets,
             "buttons": buttons, "link": link, "image": resolved_image}
    result = plugin.post_message(mtype=mtype, **{key: value for key, value in route.items() if value is not None},
                                 **_card_payload(card))
    if result is False:
        raise RuntimeError("通知渠道拒绝提交")
    return result


def edit_or_reply_card(plugin, *, data, mtype, card, buttons=None,
                       edit=True, before_post=None, retract=False, allow_reply=True):
    """清理原 Telegram 卡并返回 deleted/edited/failed；失败不影响已完成业务。"""
    run_module = getattr(getattr(plugin, "chain", None), "run_module", None)
    cleanup_requested = edit
    if cleanup_requested and callable(run_module):
        payload = {
            "channel": NotificationChannel.Telegram, "source": data["source"],
            "message_id": data["original_message_id"], "chat_id": data["original_chat_id"],
            "title": card.title, "text": card.plain_text(),
            "parse_mode": "plain", "buttons": buttons,
        }
        if fmt.supports_rich_plugin_notice():
            payload["metadata"] = {
                "telegram_rich_message": card.telegram_edit_source(),
                "telegram_wait_for_edit_interval": buttons is None,
            }
        attempts = [("edit_message", payload)]
        if retract:
            attempts.insert(0, ("delete_message", None))
        for method, arguments in attempts:
            try:
                if method == "delete_message":
                    arguments = {
                        "channel": NotificationChannel.Telegram, "source": data["source"],
                        "message_id": int(data["original_message_id"]),
                        "chat_id": int(data["original_chat_id"]),
                    }
                if run_module(method, **arguments) is True:
                    return "deleted" if method == "delete_message" else "edited"
            except Exception as error:
                if method == "delete_message":
                    logger.warning(f"豆瓣中心：原观察卡片撤回失败（{type(error).__name__}），改为原地编辑")
                else:
                    logger.warning(f"豆瓣中心：原观察卡片编辑失败（{type(error).__name__}）")
            else:
                if method == "delete_message":
                    logger.warning("豆瓣中心：原观察卡片撤回返回 False/None，改为原地编辑")
                else:
                    logger.warning("豆瓣中心：原观察卡片编辑返回 False/None")
            if method == "delete_message" and before_post is not None:
                before_post()
        logger.warning("豆瓣中心：原观察卡片清理最终失败，保留已完成业务状态并等待有界清理重试")
        if retract:
            return "failed"
    elif cleanup_requested:
        logger.warning("豆瓣中心：原观察卡片清理最终失败（宿主缺少可调用的 run_module），保留已完成业务状态并等待有界清理重试")
        if retract:
            return "failed"
    if cleanup_requested and not allow_reply:
        return "failed"
    if retract:
        return "failed"
    if before_post is not None:
        before_post()
    plugin.post_message(
        channel=NotificationChannel.Telegram, source=data["source"], userid=str(data["userid"]),
        targets={"telegram_userid": str(data["userid"])}, mtype=mtype, buttons=None,
        **_card_payload(card),
    )
    return "failed" if cleanup_requested else None
