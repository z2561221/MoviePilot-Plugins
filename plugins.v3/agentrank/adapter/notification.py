"""集中封装宿主通知配置、链接、同步投递和原消息编辑。"""

import logging

from ..model import notification as fmt

logger = logging.getLogger(__name__)


def notification_configs():
    """延迟读取通知配置，保留宿主替身与运行时配置更新的可见性。"""
    from app.sdk.services import ServiceConfigHelper

    return ServiceConfigHelper.get_notification_configs() or []


def telegram_notification_sources(notification_type):
    """按通知类型的名称或值过滤启用的 Telegram 源并保持顺序去重。"""
    try:
        configs = notification_configs()
    except Exception:
        logger.debug("AgentRank Telegram 通知来源读取失败", exc_info=True)
        return []
    expected_value = getattr(notification_type, "value", str(notification_type))
    expected_name = getattr(notification_type, "name", "")
    sources = []
    for config in configs:
        if str(getattr(config, "type", "") or "").strip().lower() != "telegram":
            continue
        if not bool(getattr(config, "enabled", False)):
            continue
        switches = {str(value or "").strip() for value in (getattr(config, "switchs", None) or [])}
        if expected_value not in switches and expected_name not in switches:
            continue
        source = str(getattr(config, "name", "") or "").strip()
        if source and source not in sources:
            sources.append(source)
    return sources


def plugin_app_link(plugin, path_suffix=""):
    """延迟构造当前实例的插件页面深链。"""
    from app.sdk.config import settings

    plugin_id = plugin.__class__.__name__
    return settings.MP_DOMAIN(f"#/plugin-app/{plugin_id}/main{path_suffix}")


def plugin_installed_link(plugin):
    """延迟构造宿主插件详情链接，兼容克隆实例。"""
    from app.sdk.config import settings

    plugin_id = plugin.__class__.__name__
    return settings.MP_DOMAIN(f"#/plugins?tab=installed&id={plugin_id}")


def build_notification(payload):
    """在调用时取得宿主消息模型，避免提前绑定导致替身失效。"""
    from app.schemas.message import Message

    return Message(**payload)


def post_card(plugin, *, mtype, card, legacy_title, legacy_text, **route):
    """只提交一次通知，旧宿主完全不接收富文本新增键。"""
    payload = (card.rich_payload() if fmt.supports_rich_plugin_notice()
               else {"title": legacy_title, "text": legacy_text, "parse_mode": "plain"})
    return plugin.post_message(mtype=mtype, **route, **payload)


def send_direct_card(plugin, payload):
    """同步发送并返回宿主消息身份，不自行重发或改写路由。"""
    send = getattr(getattr(plugin, "chain", None), "send_direct_message", None)
    return send(build_notification(payload)) if callable(send) else None


def edit_telegram_card(plugin, payload, *, allow_chain_edit=False, prefer_module=True):
    """仅编辑原消息，模块入口缺失时可使用链编辑入口，绝不发送新消息。"""
    chain = getattr(plugin, "chain", None)
    dispatcher = getattr(chain, "run_module", None)
    if prefer_module and callable(dispatcher):
        result = dispatcher("edit_message", **payload)
        if result is not False or not (payload.get("metadata") or {}).get("telegram_rich_message"):
            return result
        # 富文本接口只能编辑文本。旧图片卡需要普通 HTML 编辑才能回退到图片说明。
        fallback = {**payload, "metadata": {"telegram_wait_for_edit_interval": True}}
        lines = []
        for line in payload["text"].splitlines():
            if fmt.utf16_length("\n".join([payload["title"], *lines, line])) > 980:
                lines.append("其余内容请查看插件详情。")
                break
            lines.append(line)
        fallback["text"] = "\n".join(lines)
        return dispatcher("edit_message", **fallback)
    edit = getattr(chain, "edit_message", None)
    if allow_chain_edit and callable(edit):
        # 旧链入口不透传 parse_mode 或 metadata；正文仍为安全有界文本。
        legacy = {key: value for key, value in payload.items() if key not in {"parse_mode", "metadata"}}
        return edit(**legacy)
    return False


def attach_card_buttons(plugin, *, payload, session, card=None):
    """身份持久化后补挂按钮，新宿主优先保留结构化表格，失败回退原地编辑。"""
    if not payload.get("buttons"):
        return None
    if not all((session.source, session.message_id, session.chat_id)):
        return False
    rich = card is not None and fmt.supports_rich_plugin_notice()
    chain = getattr(plugin, "chain", None)
    post = getattr(chain, "post_message", None)
    if rich and callable(post):
        try:
            result = post(build_notification({
                **payload, "source": session.source, "original_message_id": session.message_id,
                "original_chat_id": str(session.chat_id), "save_history": False,
            }), _strict_delivery=True)
            if result is not False:
                return True
        except Exception:
            logger.warning("AgentRank Telegram 富文本按钮补挂失败，回退原地编辑", exc_info=True)
    edit_payload = {
        "channel": payload["channel"], "source": session.source,
        "message_id": session.message_id, "chat_id": session.chat_id,
        "buttons": payload.get("buttons"),
    }
    if rich:
        edit_payload.update(card.edit_payload(wait=False))
    else:
        edit_payload.update(title=payload.get("title"), text=payload.get("text"), parse_mode=payload.get("parse_mode"))
    return edit_telegram_card(plugin, edit_payload, allow_chain_edit=True) is True


def delete_telegram_message(plugin, payload):
    """调用宿主删除入口，不承担业务重试或会话状态修改。"""
    delete = getattr(getattr(plugin, "chain", None), "delete_message", None)
    return delete(**payload) if callable(delete) else False
