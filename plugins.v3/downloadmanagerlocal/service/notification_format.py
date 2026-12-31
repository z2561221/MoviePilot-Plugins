"""下载中心结果卡：所有输入都是原文，只在 Telegram 输出边界转义。"""

from __future__ import annotations

import html
import keyword
import logging
import math
import time
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as dataclass_field

try:
    from app.sdk.notification import (
        ContentType,
        NotificationBlock,
        NotificationContent,
        NotificationField,
        NotificationLink,
        PluginNotificationSample,
        PluginNotificationType,
    )
except ImportError:
    ContentType = NotificationBlock = NotificationContent = None
    NotificationField = NotificationLink = PluginNotificationSample = PluginNotificationType = None

logger = logging.getLogger(__name__)
NOTICE_NAMES = {
    'transfer': '转移做种', 'reseed': '辅种记录', 'auto_delete': '自动删除',
    'sync_delete': '同步删除', 'upload_limit': '上传限速', 'speed_monitor': '速度监控',
}
_STATUS = {
    'completed': '已完成', 'partial': '部分完成', 'failed': '执行失败', 'cancelled': '已停止',
    'review': '待复核', 'skipped': '无需处理', 'alert': '发现异常', 'recovered': '已恢复',
    'confirming': '待确认删除', 'cancel_delete': '已取消删除', 'pending': '待核实',
}
RESERVED_TEMPLATE_NAMES = frozenset({
    'self', 'range', 'dict', 'lipsum', 'cycler', 'joiner', 'namespace', 'true', 'false', 'none',
    'notice', 'message', 'meta', 'mediainfo', 'torrentinfo', 'transferinfo',
    'file_extension', 'episodes_info', 'include_raw_objects', 'aggregate_music_album', 'instance_name',
})


def supports_rich_plugin_notice():
    """探测宿主真实能力，不由插件版号推断 SDK。"""
    return ContentType is not None and hasattr(ContentType, 'PluginMessage') and NotificationContent is not None


def sanitize_template_vars(variables):
    """只保留有界的纯 JSON 数据；拒绝子类、循环、非有限数及宿主保留名。"""
    def valid(value, depth=0):
        if value is None or type(value) in (bool, int, str):
            return True
        if type(value) is float:
            return math.isfinite(value)
        if depth >= 4:
            return False
        if type(value) is list:
            return all(valid(item, depth + 1) for item in value)
        if type(value) is dict:
            return all(type(key) is str and valid(item, depth + 1) for key, item in value.items())
        return False

    if type(variables) is not dict:
        return {}
    return {key: deepcopy(value) for key, value in variables.items()
            if type(key) is str and key.isidentifier() and not keyword.iskeyword(key)
            and not key.startswith('_') and key not in RESERVED_TEMPLATE_NAMES and valid(value)}


class DeliveryError(RuntimeError):
    """通知适配器失败，只将异常类型传出消息边界。"""

    def __init__(self, message, *, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


def delivery_call(callback, *args, **kwargs):
    """隔离第三方渠道异常，避免凭据或原始服务响应出现在通知中。"""
    try:
        return callback(*args, **kwargs)
    except Exception as error:
        raise DeliveryError(type(error).__name__) from error


def field(value, limit=120):
    """压平空白，按 UTF-16 单元截断，不留下半个代理对。"""
    text = " ".join(str(value if value is not None else "").split())
    data = text.encode("utf-16-le", errors="replace")
    if len(data) <= 2 * limit:
        return data.decode("utf-16-le")
    return data[:2 * (limit - 1)].decode("utf-16-le", errors="ignore").rstrip() + "…"


@dataclass(frozen=True)
class Card:
    """有界首屏、可选折叠明细和始终可见的风险提示。"""

    title: str
    lines: tuple
    details: tuple = ()
    risk: str = ""
    torrent_hash: str = ""
    notice_type: str = ""
    variables: dict = dataclass_field(default_factory=dict)
    fields: tuple = ()
    blocks: tuple = ()
    details_title: str = "执行明细"
    rich_details: tuple | None = None

    def content(self):
        """新版只交原文与结构，转义和渠道排版交给宿主。"""
        name = NOTICE_NAMES.get(self.notice_type)
        title = f'下载中心·{name}' if name else self.title
        fields = []
        if name:
            status = _STATUS.get(self.variables.get('status'), '待处理')
            fields.append(NotificationField('处理状态', status))
        for label, value, wide in self.fields:
            if name and label in {'处理状态', '状态'}:
                continue
            text = field(value, 240 if wide else 120)
            if text:
                fields.append(NotificationField(label, text, full_width=wide))
        blocks = [NotificationBlock(title=heading, text=text, collapsed=collapsed)
                  for heading, text, collapsed in self.blocks if text and text.strip()]
        if self.risk:
            blocks.append(NotificationBlock(title='操作提示', text=field(self.risk, 192), collapsed=False))
        rows = self.details if self.rich_details is None else self.rich_details
        details = [text for line in rows[:8] if (text := field(line, 768 if len(rows) == 1 else 240))]
        if len(rows) > 8:
            details.append(f'另有 {len(rows) - 8} 条未展开')
        if self.torrent_hash:
            details.append('Hash：' + field(self.torrent_hash, 128))
        if details:
            blocks.append(NotificationBlock(title=self.details_title, text='\n'.join(details), collapsed=True))
        if not self.fields and not blocks:
            blocks.append(NotificationBlock(text='\n'.join(field(line, 240) for line in self.lines if line)))
        return NotificationContent(title=title, fields=fields, blocks=blocks)

    def rich_payload(self):
        """生成宿主模板入口需要的共同参数。"""
        content = self.content()
        return {'mtype': plugin_notification_type(), 'title': content.title, 'text': content.plain_text(),
                'rich_content': content, 'notice_type': self.notice_type,
                'template_vars': sanitize_template_vars(self.variables)}

    def render(self, html_mode=False):
        """从同一份原文分别生成可发送的 HTML 或纯文本。"""
        def show(value, limit):
            """只在最终输出处转义已限长的字段。"""
            raw = field(value, limit)
            return html.escape(raw) if html_mode else raw

        lines = [show(line, 240) for line in self.lines[:5] if line]
        if html_mode and lines:
            lines[0] = f"<b>{lines[0]}</b>"
        if self.risk:
            risk = show(self.risk, 192)
            lines.append(f"<blockquote>{risk}</blockquote>" if html_mode else risk)
        details = [show(line, 768 if len(self.details) == 1 else 240) for line in self.details[:8] if line]
        if self.torrent_hash:
            digest = show(self.torrent_hash, 128)
            details.append(f"Hash：<code>{digest}</code>" if html_mode else f"Hash：{digest}")
        if details:
            block = "\n".join(details)
            lines.append(f"<blockquote expandable>{block}</blockquote>" if html_mode else block)
        return "\n".join(lines)


def plugin_notification_type(notification_type=None):
    """保留离线适配能力，所有结果使用插件分类。"""
    if notification_type is None:
        from app.schemas.types import MessageType

        notification_type = MessageType
    return notification_type.Plugin


def telegram_ref(source, chat_id, message_id):
    """仅接受可持久化的原消息地址，不靠用户名或当前聊天猜测目标。"""
    if not isinstance(source, str) or not source.strip():
        return None
    if not all(type(value) in (str, int) and str(value).strip() for value in (chat_id, message_id)):
        return None
    return {"source": source, "chat_id": chat_id, "message_id": message_id}


def telegram_refs(*items):
    """按实例、聊天与消息编号去重，兼容宿主返回的整数和字符串编号。"""
    unique = {}
    for item in items:
        if isinstance(item, dict):
            ref = telegram_ref(item.get("source"), item.get("chat_id"), item.get("message_id"))
            if ref:
                unique.setdefault((ref["source"], str(ref["chat_id"]), str(ref["message_id"])), ref)
    return list(unique.values())


def _telegram_operation(plugin, ref, operation, **payload):
    """只操作明确的原消息；渠道拒绝时不向别的聊天试投。"""
    from app.schemas.types import NotificationChannel

    chain = getattr(plugin, "chain", None)
    address = {**ref, "channel": NotificationChannel.Telegram}
    try:
        if operation == "delete_message":
            return bool(delivery_call(getattr(chain, operation, None), **address))
        return bool(delivery_call(getattr(chain, "run_module", None), operation, **address,
                                  parse_mode="HTML", metadata={"telegram_wait_for_edit_interval": True}, **payload))
    except DeliveryError as error:
        logger.warning("Telegram 原消息操作 %s 失败：%s", operation, error)
        return False


def retire_telegram(plugin, ref, card, checkpoint=None, *, marked="已标记恢复"):
    """撤不回时将原卡编辑为终态，显式清除旧操作按钮。"""
    addresses = telegram_refs(ref)
    if not addresses:
        return "未能更新"
    ref = addresses[0]
    if checkpoint:
        checkpoint()
    if _telegram_operation(plugin, ref, "delete_message"):
        return "已撤回"
    if checkpoint:
        checkpoint()
    if _telegram_operation(plugin, ref, "edit_message", title=card.title, text=card.render(True), buttons=None):
        return marked
    return "未能更新"


def _uses_host_template(plugin):
    """直发接口没有模板渲染步骤；有通用或源插件覆盖时交回 SDK 投递一次。"""
    from app.schemas.types import SystemConfigKey

    get = getattr(getattr(plugin, "systemconfig", None), "get", None)
    if not callable(get):
        return False
    try:
        templates = get(getattr(SystemConfigKey, "NotificationTemplates", "NotificationTemplates"))
    except (OSError, RuntimeError, ValueError, TypeError, LookupError):
        return True
    if not templates:
        return False
    if not isinstance(templates, dict):
        return True
    scene = getattr(ContentType.PluginMessage, "value", ContentType.PluginMessage)
    source = getattr(plugin, "plugin_source_id", None) or type(plugin).__name__
    return any(templates.get(key) for key in (scene, f"{scene}:{source}"))


def _direct_telegram(plugin, payload, refs, on_reference):
    """已发送但回执缺少定位字段时不重复发，也不伪造引用。"""
    from app.schemas.message import Message

    send = getattr(getattr(plugin, "chain", None), "send_direct_message", None)
    if not callable(send) or (payload.get("notice_type") and _uses_host_template(plugin)):
        return False
    try:
        direct = {key: value for key, value in payload.items()
                  if key not in {"buttons", "notice_type", "template_vars", "_legacy_html"}}
        response = delivery_call(send, Message(**direct))
    except DeliveryError as error:
        logger.warning("Telegram 直发未取得回执：%s", error)
        raise DeliveryError("telegram_receipt_unknown", uncertain=True) from None
    if response is None:
        raise DeliveryError("telegram_receipt_unknown", uncertain=True)
    if getattr(response, "success", None) is not True:
        raise DeliveryError("telegram_send_unconfirmed", uncertain=getattr(response, "success", None) is not False)
    source = getattr(response, "source", None) or payload["source"]
    ref = telegram_ref(source, getattr(response, "chat_id", None), getattr(response, "message_id", None))
    buttons = payload.get("buttons")
    if not ref or source != payload["source"]:
        if buttons:
            raise DeliveryError('telegram_reference_unavailable', uncertain=True)
        return not buttons
    refs.append(ref)
    if on_reference:
        on_reference(ref, True)
    edited = True
    if buttons:
        edited = bool(payload.get('rich_content')) and edit_rich_telegram(plugin, ref, payload, buttons)
        if not edited:
            # 旧编辑入口不支持结构化 HTML，回退正文必须使用既有安全 HTML。
            fallback = payload.get('_legacy_html', payload['text'])
            edited = _telegram_operation(plugin, ref, 'edit_message', title=payload['title'],
                                         text=fallback, buttons=buttons)
    if not edited:
        if _telegram_operation(plugin, ref, "delete_message"):
            refs.remove(ref)
            if on_reference:
                on_reference(ref, False)
            raise DeliveryError('telegram_buttons_unconfirmed')
        # 原卡仍存在时保留引用，不能再发第二条无法撤回的告警。
        raise DeliveryError('telegram_buttons_unconfirmed', uncertain=True)
    return True


def edit_rich_telegram(plugin, ref, payload, buttons):
    """有按钮才走结构化原地编辑；同步严格投递使失败可回退，绝不误发终态。"""
    from app.schemas.message import Message
    from app.schemas.types import NotificationChannel

    post = getattr(getattr(plugin, 'chain', None), 'post_message', None)
    if not buttons or not callable(post) or not telegram_refs(ref):
        return False
    # 直发与挂按钮相邻，留足 Telegram 单聊天编辑间隔，失败仍由旧接口有界等待。
    time.sleep(1.1)
    # 强制私聊会清空原消息地址，挂按钮时必须保留首发回执的定位。
    values = {key: value for key, value in payload.items()
              if key not in {'notice_type', 'template_vars', '_legacy_html', 'private_delivery'}}
    values.update(channel=NotificationChannel.Telegram, source=ref['source'], buttons=buttons,
                  original_message_id=ref['message_id'], original_chat_id=str(ref['chat_id']), save_history=False)
    context = {"_strict_delivery": True}
    if supports_rich_plugin_notice() and _uses_host_template(plugin):
        from app.schemas.message import PluginNoticeRef

        instance = type(plugin).__name__
        values.update(ctype=ContentType.PluginMessage, plugin_notice=PluginNoticeRef(
            plugin_id=getattr(plugin, "plugin_source_id", None) or instance, instance_id=instance,
            plugin_name=getattr(plugin, "plugin_name", "") or "", type=payload.get("notice_type") or "speed_monitor",
        ))
        context["_plugin_template_vars"] = sanitize_template_vars(payload.get("template_vars"))
    try:
        result = delivery_call(lambda: post(Message(**values), **context))
        return result is True or getattr(result, "success", None) is True
    except DeliveryError as error:
        logger.warning('Telegram 结构化原消息编辑失败：%s', error)
        return False


def _routes(category):
    """先完成全量枚举再发，枚举中途失败也只走一次通用回退。"""
    from app.sdk.services import ServiceConfigHelper

    configs = list(ServiceConfigHelper.get_notification_configs() or ())
    return None if not configs else [
        (cfg.name, str(getattr(cfg.type, "value", cfg.type)).lower() == "telegram")
        for cfg in configs if cfg.enabled and category.value in (cfg.switchs or ())]


def send_card(plugin, card, *, buttons=None, targets=None, return_tg_refs=False, on_reference=None,
              stopped=None, notification_type=None):
    """按实例发送；直发回执只供原实例撤回，Web 历史只记一次。"""
    category = plugin_notification_type(notification_type)
    plain = {"mtype": category, "title": card.title, "text": card.render(), "parse_mode": "plain"}
    rich = supports_rich_plugin_notice() and bool(card.notice_type)
    if rich:
        plain = card.rich_payload()
        plain['mtype'] = category
    post = getattr(plugin, "post_message", None)
    if rich and not return_tg_refs:
        if not (stopped and stopped()):
            delivery_call(post, **plain)
        return []
    try:
        routes = delivery_call(_routes, category)
    except DeliveryError:
        routes = None
    refs = []
    if stopped and stopped():
        return refs
    if routes is None:
        delivery_call(post, **plain)
        return refs

    from app.schemas.types import NotificationChannel

    errors = []
    delivered = False
    for source, telegram in routes:
        if stopped and stopped():
            return refs
        payload = dict(plain, source=source, save_history=False)
        if telegram:
            if not rich:
                payload.update(text=card.render(True), parse_mode="HTML")
            payload.update(channel=NotificationChannel.Telegram, disable_web_page_preview=True)
            if buttons:
                payload["buttons"] = buttons
            if targets:
                payload["targets"] = targets
                userid = str(targets.get("telegram_userid") or "").strip() if isinstance(targets, dict) else ""
                if userid:
                    payload.update(userid=userid, private_delivery=True)
        try:
            direct = dict(payload, _legacy_html=card.render(True)) if rich else payload
            if not (telegram and return_tg_refs and _direct_telegram(plugin, direct, refs, on_reference)):
                delivery_call(post, **payload)
            delivered = True
        except DeliveryError as error:
            errors.append(error)
            logger.warning("通知实例投递失败：%s", error)
    if not (stopped and stopped()):
        try:
            delivery_call(post, **plain, channel=NotificationChannel.Web)
        except DeliveryError as error:
            if not delivered:
                raise
            logger.warning("写入通知历史失败：%s", error)
    if errors and not delivered:
        raise errors[0]
    return refs
