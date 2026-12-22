"""通知纯数据、脱敏与有界渲染，不访问宿主服务或持久化状态。"""

import html
import keyword
import math
import re
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as data_field
from itertools import islice
from urllib.parse import urlsplit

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


BOARD_SELECTION_TITLE = "今日策展"

RESERVED_TEMPLATE_NAMES = frozenset({
    "notice", "message", "meta", "mediainfo", "torrentinfo", "transferinfo",
    "file_extension", "episodes_info", "include_raw_objects", "aggregate_music_album",
    "instance_name",
})


def supports_rich_plugin_notice():
    """按 SDK 实际能力选择结构化通知，兼容缺少插件消息类型的宿主。"""
    return ContentType is not None and hasattr(ContentType, "PluginMessage") and NotificationContent is not None


def sanitize_template_vars(variables):
    """深复制公共变量，仅允许四层以内、浮点有限的纯 JSON 树。"""
    def valid(value, depth=0):
        """验证原生 JSON 类型，深度上限同时阻断循环引用。"""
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
    return deepcopy({
        key: value for key, value in variables.items()
        if type(key) is str and key.isidentifier() and not keyword.iskeyword(key)
        and not key.startswith("_") and key not in RESERVED_TEMPLATE_NAMES and valid(value)
    })


def utf16_length(text):
    """按 Telegram 使用的 UTF-16 编码单元计数。"""
    return len(text.encode("utf-16-le", errors="replace")) // 2


def field(value, limit=120):
    """压平空白，安全截断 UTF-16 文本且不拆开代理对。"""
    if limit <= 0:
        return ""
    text = " ".join(str(value if value is not None else "").split())
    data = text.encode("utf-16-le", errors="surrogatepass")
    data = data.decode("utf-16-le", errors="replace").encode("utf-16-le")
    if len(data) <= 2 * limit:
        return data.decode("utf-16-le")
    return data[:2 * (limit - 1)].decode("utf-16-le", errors="ignore").rstrip() + "…"


def safe_notice_text(value):
    """完整保留旧通知的地址、IP、稳定 Emby 身份及凭据脱敏规则。"""
    text = str(value or "")
    text = re.sub(r"https?://[^\s,;]+", "[地址已隐藏]", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "[地址已隐藏]", text)
    text = re.sub(r"\bemby:[^\s,;]+", "[Emby身份已隐藏]", text, flags=re.IGNORECASE)
    return re.sub(
        r"\b(?:api[_ -]?key|token|password|authorization|user[_ -]?id|userid|host|address|base[_ -]?url)\s*[:=]\s*[^\s,;]+",
        "[敏感信息已隐藏]", text, flags=re.IGNORECASE,
    )


def _text(value, limit=120):
    """先脱敏再压缩，避免截断凭据后遗漏识别。"""
    return field(safe_notice_text(str(value) if value is not None else ""), limit)


def _links(link):
    """仅接受完整且有界的 HTTP 链接，拒绝凭据和控制字符。"""
    url = str(link or "").strip()
    if not url or utf16_length(url) > 1200 or any(ord(char) < 32 or char.isspace() for char in url):
        return ()
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.username or parts.password:
            return ()
    except ValueError:
        return ()
    return (("打开详情", url),)


@dataclass(frozen=True)
class Card:
    """保存通知快照，每次输出独立宿主对象，仅在 HTML 边界转义。"""

    title: str
    notice_type: str
    fields: tuple = ()
    blocks: tuple = ()
    links: tuple = ()
    variables: dict = data_field(default_factory=dict)
    footer: str = ""

    def content(self):
        """每次创建全新内容、字段、块和链接，避免样本或消息相互污染。"""
        return NotificationContent(
            title=self.title,
            fields=[NotificationField(label, str(value), full_width=wide) for label, value, wide in self.fields],
            blocks=[NotificationBlock(title=title, text=text, collapsed=collapsed)
                    for title, text, collapsed in self.blocks],
            links=[NotificationLink(label=label, url=url) for label, url in self.links],
            footer=self.footer or None,
        )

    def rich_payload(self):
        """从同一个内容对象生成纯文本和富文本，清洗独立模板变量。"""
        content = self.content()
        return {
            "title": self.title, "text": content.plain_text(), "rich_content": content,
            "notice_type": self.notice_type, "template_vars": sanitize_template_vars(self.variables),
        }

    def render(self, html_mode=False):
        """按完整行保守控长，预留页脚和省略提示，绝不截断 HTML 实体。"""
        def show(value, limit=240):
            """先限制原文再转义，标题与页脚共同预算不会溢出。"""
            text = field(value, limit)
            return html.escape(text, quote=True) if html_mode else text

        heading = show(self.title, 120)
        lines = [f"<b>{heading}</b>" if html_mode else heading]
        footer = show(self.footer) if self.footer else ""
        marker = "其余内容请查看插件详情"

        def rows():
            """逐行生成展示内容，链接只输出允许的协议并完整转义属性。"""
            for label, value, _wide in self.fields:
                yield f"{show(label, 80)}：{show(value)}"
            for title, text, _collapsed in self.blocks:
                yield f"<b>{show(title)}</b>" if html_mode else show(title)
                for row in str(text).splitlines():
                    yield show(row)
            for label, url in self.links:
                if _links(url):
                    yield (f'<a href="{html.escape(url, quote=True)}">{show(label)}</a>'
                           if html_mode else f"{show(label)}：{url}")

        for row in rows():
            if utf16_length("\n".join([*lines, row, marker, footer])) > 3500:
                lines.append(marker)
                break
            lines.append(row)
        if footer:
            lines.append(footer)
        return "\n".join(lines)


def build_board_summary_card(*, agent_name, count, items, run_id="", link=""):
    """构造最多五条推荐摘要，保留排名、推荐理由、简介与手动订阅声明。"""
    name = _text(agent_name, 64)
    blocks = []
    for index, item in enumerate(islice(items or (), 5), 1):
        def value(key, default="", item=item):
            """兼容字典样本和榜单领域对象，不读取任何外部数据。"""
            return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)

        rank = _text(value("rank", index), 8)
        title = _text(value("title"), 72) or "未命名条目"
        summary = _text(value("summary"), 200) or "暂无推荐摘要"
        reason = _text(value("reason"), 160) or summary
        blocks.append((f"{rank}. {title}", f"推荐：{reason}\n简介：{summary}", True))
    total = _text(count, 12)
    run = _text(run_id, 64)
    return Card(
        f"{name}推荐确认", "board_summary",
        fields=(("推荐总数", total, False), ("运行 ID", run or "未生成", False)),
        blocks=tuple(blocks), links=_links(link),
        variables={"agent_name": name, "count": total, "run_id": run},
        footer=f"请前往 {name} 手动订阅；此通知不会自动创建订阅。",
    )


def build_board_selection_card(*, title, selected_ids, items, link="", notice=""):
    """构造可交互 Top 榜单的结构化内容，同时保留 Telegram 选择状态。"""
    selected = {str(value or "").strip() for value in (selected_ids or ())}
    selected.discard("")
    ranked_items = list(islice(items or (), 5))
    blocks = []
    selected_count = 0
    for index, item in enumerate(ranked_items, 1):
        def value(key, default="", item=item):
            """兼容字典样本与榜单领域对象。"""
            return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)

        candidate_id = str(value("candidate_id") or "").strip()
        is_selected = bool(candidate_id and candidate_id in selected)
        selected_count += int(is_selected)
        rank = _text(value("rank", index), 8) or str(index)
        item_title = _text(value("title"), 72) or "未命名条目"
        year = _text(value("year"), 8)
        heading = f"{rank}. {item_title}" + (f" · {year}" if year else "")
        if is_selected:
            heading = f"✓ {heading}"
        reason = _text(value("reason"), 160) or "暂无推荐理由"
        summary = _text(value("summary"), 180)
        body = f"推荐：{reason}"
        if summary and summary != reason:
            body += f"\n简介：{summary}"
        blocks.append((heading, body, True))

    safe_notice = _text(notice, 100)
    if safe_notice:
        blocks.append(("提示", safe_notice, False))
    total = len(ranked_items)
    safe_title = _text(title, 120) or "榜单选择"
    selected_value = f"{selected_count} / {total}"
    return Card(
        safe_title, "board_selection",
        fields=(("已选", selected_value, False),),
        blocks=tuple(blocks), links=_links(link),
        variables={"selected_count": str(selected_count), "total": str(total)},
        footer="点击编号选择，确认后创建订阅；完整简介见插件详情。",
    )


def build_run_failure_card(*, agent_name, status, status_label, run_id, message, old_board_preserved):
    """构造脱敏运行异常，明确旧榜单是否仍然可用。"""
    name, state, label = _text(agent_name, 64), _text(status, 64), _text(status_label, 80)
    run, detail = _text(run_id, 64), _text(message, 600) or "未知异常"
    preserved = bool(old_board_preserved)
    return Card(
        f"{name}运行异常", "run_failure",
        fields=(("状态", label, True), ("运行 ID", run or "未生成", False),
                ("旧榜单", "已保留" if preserved else "无可用数据", False)),
        blocks=(("异常原因", detail, False),),
        variables={"agent_name": name, "status": state, "status_label": label,
                   "run_id": run, "detail": detail, "old_board_preserved": preserved},
    )


def build_run_retry_card(*, agent_name, stage_status, status_label, run_id="", stage_message="",
                         summary_lines=(), old_board_preserved=None):
    """构造重试进行中、完成、失败、停止或忙碌的原消息编辑卡片。"""
    name, state, label = _text(agent_name, 64), _text(stage_status, 64), _text(status_label, 80)
    run, detail = _text(run_id, 64), _text(stage_message, 400)
    fields = [("状态", label, True), ("运行 ID", run or "未生成", False)]
    if old_board_preserved is not None:
        fields.append(("旧榜单", "已保留" if old_board_preserved else "无可用数据", False))
    blocks = [("当前阶段" if state == "retrying" else "处理结果", detail, False)] if detail else []
    summaries = [_text(line, 200) for line in islice(summary_lines or (), 8)]
    if summaries:
        blocks.append(("运行摘要", "\n".join(summaries), False))
    return Card(
        f"{name} · 榜单运行", "run_retry", fields=tuple(fields), blocks=tuple(blocks),
        variables={"agent_name": name, "status": state, "status_label": label,
                   "run_id": run, "detail": detail, "summary_lines": summaries,
                   "old_board_preserved": old_board_preserved is True if old_board_preserved is not None else None},
    )


def build_pending_notice_card(*, agent_name, item_type, type_label, summary, requires_superuser=False,
                              allow_custom_answer=False, link="", terminal_message=""):
    """构造待处理或已处理卡片，明确管理员、自定义回答及未生效边界。"""
    name, kind, label = _text(agent_name, 64), _text(item_type, 24), _text(type_label, 64)
    detail, terminal = _text(summary, 600), _text(terminal_message, 400)
    status = "已处理" if terminal else "尚未生效"
    blocks = [("内容摘要", detail, False)]
    if terminal:
        blocks.append(("处理结果", terminal, False))
    else:
        blocks.append(("操作说明", "尚未写入长期画像，也不会自动执行操作。", False))
        if requires_superuser:
            blocks.append(("管理员确认", "此操作需要管理员在插件详情页确认。", False))
        if allow_custom_answer:
            blocks.append(("自定义回答", "自定义回答请在插件详情页填写。", False))
    return Card(
        f"{name} · 已处理" if terminal else f"{name}待处理", "pending_notice",
        fields=(("类型", label, False), ("状态", status, False)),
        blocks=tuple(blocks), links=_links(link),
        variables={"agent_name": name, "item_type": kind, "type_label": label, "status": status,
                   "summary": detail, "requires_superuser": bool(requires_superuser),
                   "allow_custom_answer": bool(allow_custom_answer), "terminal_message": terminal},
    )
