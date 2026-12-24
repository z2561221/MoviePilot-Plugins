"""通知纯数据、脱敏与有界渲染，不访问宿主服务或持久化状态。"""

import html
import keyword
import math
import re
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as data_field
from itertools import islice
from urllib.parse import urlsplit

from .candidate import canonical_media_type, infer_media_identity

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


NOTICE_NAMES = {
    "board_selection": "今日策展",
    "board_summary": "榜单摘要",
    "run_failure": "运行异常",
    "run_retry": "运行重试",
    "pending_notice": "待办事项",
    "subscription_receipt": "订阅回执",
}


def notice_title(kind):
    """模板和发送入口共用四字分类。"""
    return f"榜单中心·{NOTICE_NAMES[kind]}"


BOARD_SELECTION_TITLE = notice_title("board_selection")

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


def _links(link, label="查看详情"):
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
    return ((label, url),)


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
    block_links: tuple = ()

    def content(self):
        """每次创建全新内容、字段、块和链接，避免样本或消息相互污染。"""
        content_type = NotificationContent
        links = self.links
        if self.notice_type in {"board_selection", "board_summary"}:
            notice_type = self.notice_type

            class BoardContent(NotificationContent):
                """样本通过公开渲染接口展示相同榜单；正式消息保存显式 HTML。"""

                def _card(self):
                    """从当前样本字段重建卡片，标题定制和样本隔离均保留。"""
                    urls = {link.label: link.url for link in self.links}
                    titles = {block.title for block in self.blocks}
                    return Card(
                        self.title, notice_type,
                        fields=tuple((item.label, item.value, item.full_width) for item in self.fields),
                        blocks=tuple((item.title, item.text, item.collapsed) for item in self.blocks),
                        links=tuple((item.label, item.url) for item in self.links if item.label not in titles),
                        footer=self.footer or "",
                        block_links=tuple(urls.get(item.title, "") for item in self.blocks),
                    )

                def render(self, text_format):
                    """Telegram 预览使用与正式消息一致的 HTML，其他格式沿用宿主。"""
                    if getattr(text_format, "value", text_format) == "rich_html":
                        return self._card().telegram_html_source()
                    return super().render(text_format)

                def plain_text(self):
                    """纯文本保留逐部片名与详情地址，不集中输出片名链接。"""
                    card = self._card()
                    blocks = []
                    for index, block in enumerate(self.blocks):
                        url = card.block_links[index]
                        title = f"{block.title}：{url}" if url else block.title
                        blocks.append(NotificationBlock(title=title, text=block.text, collapsed=block.collapsed))
                    return NotificationContent(
                        fields=self.fields, blocks=blocks,
                        links=[NotificationLink(label, url) for label, url in card.links], footer=self.footer,
                    ).plain_text()

            content_type = BoardContent
            links += tuple((self.blocks[index][0], url) for index, url in enumerate(self.block_links) if url)
        return content_type(
            title=self.title,
            fields=[NotificationField(label, str(value), full_width=wide) for label, value, wide in self.fields],
            blocks=[NotificationBlock(title=title, text=text, collapsed=collapsed)
                    for title, text, collapsed in self.blocks],
            links=[NotificationLink(label=label, url=url) for label, url in links],
            footer=self.footer or None,
        )

    def rich_payload(self):
        """从同一个内容对象生成纯文本和富文本，清洗独立模板变量。"""
        content = self.content()
        payload = {
            "title": self.title, "text": content.plain_text(), "rich_content": content,
            "notice_type": self.notice_type, "template_vars": sanitize_template_vars(self.variables),
        }
        if self.notice_type in {"board_selection", "board_summary"}:
            # 原生结构化链接集中在字段表；这两类通知用显式 HTML 保持片名与推荐语相邻。
            payload.update(rich_content=None, rich_message=self.telegram_html_source(), rich_message_format="html")
        return payload

    def telegram_html_source(self):
        """普通字号的片名链接独立显示，每部推荐和简介保留在自己的说明框。"""
        def escaped(value):
            """转义普通文本与换行，不接收预先拼接的动态 HTML。"""
            return html.escape(str(value), quote=False).replace("\n", "<br>")

        parts = [f"<h3>{escaped(self.title)}</h3>"]
        rows = []
        for label, value, wide in self.fields:
            cell = f"<td>{escaped(label)}</td><td><b>{escaped(value)}</b></td>"
            if not wide and rows and len(rows[-1]) == 1:
                rows[-1].append(cell)
            else:
                rows.append([cell])
        if rows:
            parts.append("<table bordered striped compact><tbody>" + "".join(
                "<tr>" + "".join(row) + "</tr>" for row in rows
            ) + "</tbody></table>")
        for index, (title, body, collapsed) in enumerate(self.blocks):
            url = self.block_links[index] if index < len(self.block_links) else ""
            heading = escaped(title)
            if url and _links(url):
                heading = f'<a href="{html.escape(url, quote=True)}">{heading}</a>'
            if index < len(self.block_links):
                block = f"<p><b>{heading}</b></p><blockquote>{escaped(body)}</blockquote>"
            elif collapsed:
                block = f"<blockquote expandable><b>{heading}</b><br>{escaped(body)}</blockquote>"
            else:
                block = f"<h3>{heading}</h3><p>{escaped(body)}</p>"
            if utf16_length("".join([*parts, block])) > 3700:
                parts.append("<p>其余内容请查看插件详情。</p>")
                break
            parts.append(block)
        for label, url in self.links:
            if _links(url):
                parts.append(f'<p><a href="{html.escape(url, quote=True)}">{escaped(label)}</a></p>')
        if self.footer:
            parts.append(f"<footer>{escaped(self.footer)}</footer>")
        return "".join(parts)

    def telegram_edit_source(self):
        """宿主编辑接口使用 Markdown，以相同字段和段落重建原消息。"""
        def escaped(value):
            """转义单个单元格或文本行，隔离动态链接、表格和标题语法。"""
            return re.sub(r"([\\`*_{}\[\]()#+.!~|\-])", r"\\\1", html.escape(str(value), quote=False))

        parts = [f"### {escaped(self.title)}"]
        rows = []
        previous = None
        for label, value, wide in self.fields:
            cells = [escaped(label), f"**{escaped(value)}**"]
            if previous is not None and not wide:
                previous.extend(cells)
                previous = None
            else:
                rows.append(cells)
                previous = None if wide else cells
        if rows:
            width = max(map(len, rows))
            rows.insert(1, ["---"] * width)
            parts.append("\n".join("| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in rows))
        for title, body, collapsed in self.blocks:
            prefix = "> " if collapsed else ""
            lines = [prefix + escaped(line) for line in body.splitlines()]
            block = f"**{escaped(title)}**\n\n" + "  \n".join(lines)
            if utf16_length("\n\n".join([*parts, block])) > 3700:
                parts.append("其余内容请查看插件详情。")
                break
            parts.append(block)
        return "\n\n".join(parts)

    def edit_payload(self, *, wait=True):
        """为原地编辑准备富文本和有界 HTML 回退，单独传递标题。"""
        metadata = {"telegram_rich_message": self.telegram_edit_source()}
        if wait:
            metadata["telegram_wait_for_edit_interval"] = True
        return {"title": self.title, "text": self.render(html_mode=True, include_title=False),
                "parse_mode": "HTML", "metadata": metadata}

    def render(self, html_mode=False, *, include_title=True):
        """按完整行保守控长，预留页脚和省略提示，绝不截断 HTML 实体。"""
        def show(value, limit=240):
            """先限制原文再转义，标题与页脚共同预算不会溢出。"""
            text = field(value, limit)
            return html.escape(text, quote=True) if html_mode else text

        heading = show(self.title, 120)
        lines = [f"<b>{heading}</b>" if html_mode else heading] if include_title else []
        footer = show(self.footer) if self.footer else ""
        marker = "其余内容请查看插件详情"

        def rows():
            """逐行生成展示内容，链接只输出允许的协议并完整转义属性。"""
            for label, value, _wide in self.fields:
                yield f"{show(label, 80)}：{show(value)}"
            for index, (title, text, _collapsed) in enumerate(self.blocks):
                url = self.block_links[index] if index < len(self.block_links) else ""
                heading = show(title)
                if url and _links(url):
                    heading = (f'<a href="{html.escape(url, quote=True)}">{heading}</a>'
                               if html_mode else f"{heading}：{url}")
                yield f"<b>{heading}</b>" if html_mode else heading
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


def _tmdb_link(item, index, title):
    """把有效 TMDB 身份转换为独立片名链接，避免链接语法进入内容块。"""
    def value(key):
        """统一读取领域对象与脱敏字典中的媒体身份。"""
        return item.get(key) if isinstance(item, Mapping) else getattr(item, key, None)

    source_ids = value("source_ids")
    source_ids = dict(source_ids) if isinstance(source_ids, Mapping) else {}
    for key in ("tmdb", "tmdb_id", "tmdbid", "themoviedb", "themoviedb_id"):
        raw_id = str(source_ids.get(key) or "").strip()
        if re.fullmatch(r"[1-9][0-9]{0,19}", raw_id):
            source_ids["tmdb"] = raw_id
            break
    source, tmdb_id = infer_media_identity({
        "media_source": value("media_source"), "media_id": value("media_id"),
        "candidate_id": value("candidate_id"), "source_ids": source_ids,
    })
    if source != "themoviedb":
        tmdb_id = str(source_ids.get("tmdb") or "")
    if not re.fullmatch(r"[1-9][0-9]{0,19}", tmdb_id):
        return None
    typed = re.fullmatch(r"tmdb:(movie|tv):[1-9][0-9]{0,19}", str(value("candidate_id") or ""))
    media_path = typed.group(1) if typed else canonical_media_type(value("media_type"), value("mp_media_type"))
    if media_path is None:
        return None
    return f"{index:02d}　{title}", f"https://www.themoviedb.org/{media_path}/{tmdb_id}"


def _board_blocks(items, selected=()):
    """片名与链接一一对应，推荐和简介留在每部作品自己的说明段落中。"""
    blocks = []
    links = []
    selected_count = 0
    for index, item in enumerate(items, 1):
        def value(key, item=item):
            """兼容静态样本与榜单对象。"""
            return item.get(key) if isinstance(item, dict) else getattr(item, key, None)

        title = _text(value("title"), 64) or "未命名条目"
        year = _text(value("year"), 8)
        title_link = _tmdb_link(item, index, title)
        heading = f"{index:02d}　{title}"
        heading += f" · {year}" if year else ""
        links.append(title_link[1] if title_link else "")
        if str(value("candidate_id") or "").strip() in selected:
            heading += "　✓"
            selected_count += 1
        summary = _text(value("summary"), 160)
        reason = _text(value("reason"), 160) or summary or "暂无推荐理由"
        body = f"推荐：{reason}"
        if summary:
            body += f"\n简介：{summary}"
        blocks.append((heading, body, False))
    return tuple(blocks), selected_count, tuple(links)


def build_board_summary_card(*, agent_name, count, items, run_id="", link=""):
    """非交互榜单提供手动订阅入口，保留原模板变量。"""
    total = _text(count, 12)
    blocks, _, title_links = _board_blocks(islice(items or (), 5))
    return Card(
        notice_title("board_summary"), "board_summary",
        fields=(("生成状态", "已完成", False), ("推荐数量", f"{total} 部", False)),
        blocks=blocks, links=_links(link, "查看榜单"), block_links=title_links,
        variables={"agent_name": _text(agent_name, 64), "count": total, "run_id": _text(run_id, 64)},
        footer="请前往榜单中心手动订阅。",
    )


def build_board_selection_card(*, title, selected_ids, items, link="", notice=""):
    """按选片按钮的编号显示勾选状态，只有必要提示才占用额外一行。"""
    selected = {str(value or "").strip() for value in (selected_ids or ())}
    selected.discard("")
    ranked = list(islice(items or (), 5))
    blocks, count, title_links = _board_blocks(ranked, selected)
    if detail := _text(notice, 100):
        blocks += (("操作提示", detail, False),)
    return Card(
        _text(title, 120) or BOARD_SELECTION_TITLE, "board_selection",
        fields=(("推荐数量", f"{len(ranked)} 部", False), ("已选数量", f"{count} 部", False)),
        blocks=blocks, links=_links(link), block_links=title_links,
        variables={"selected_count": str(count), "total": str(len(ranked))},
    )


def build_subscription_receipt_card(results):
    """按原选择顺序汇总创建、已存在和失败，失败原因始终可见。"""
    details = []
    failures = []
    created = existing = 0
    for title, outcome, reason in islice(results, 5):
        name = _text(title, 56) or "未命名条目"
        if outcome == "created":
            created += 1
            details.append(f"✅ {name} · 已创建")
        elif outcome == "existing":
            existing += 1
            details.append(f"☑️ {name} · 已存在")
        else:
            details.append(f"❌ {name} · 创建失败")
            failures.append(f"{name} · {_text(reason, 96) or '订阅失败'}")
    total = len(details)
    failed = len(failures)
    status = "全部完成"
    if failed:
        status = "部分完成" if failed < total else "全部失败"
    fields = [("处理状态", status, False)]
    if existing or failed:
        fields.append(("选择数量", f"{total} 部", False))
    fields.append(("新增订阅", f"{created} 部", False))
    if existing or failed:
        fields.append(("已有订阅", f"{existing} 部", False))
    if created == total:
        details = [line.removesuffix(" · 已创建") for line in details]
    blocks = [("订阅明细", "\n".join(details), False)]
    if failures:
        fields.append(("订阅失败", f"{failed} 部", False))
        blocks.append(("失败原因", "\n".join(failures), False))
    return Card(
        notice_title("subscription_receipt"), "subscription_receipt", fields=tuple(fields), blocks=tuple(blocks),
        variables={"status": status, "total": total, "created": created, "existing": existing, "failed": failed},
    )


CONFIG_ERRORS = frozenset({"configuration_error", "permission_error", "playback_reporting"})


def failure_stage(status, label):
    """只依据已知失败代码显示对应阶段，未知情况保留业务名称。"""
    if status in {"playback_unavailable", "emby_unavailable", "permission_error", "playback_reporting"}:
        return "播放采集"
    if status == "sample_insufficient":
        return "播放采集"
    if status == "candidate_insufficient":
        return "候选筛选"
    if status.startswith("profile_"):
        return "用户画像"
    if status.startswith("candidate_"):
        return "候选筛选" if status == "candidate_filter_failed" else "候选采集"
    if status.startswith("ranking_"):
        return "榜单保存" if status == "ranking_save_failed" else "智能排序"
    return label or "运行异常"


def build_run_failure_card(*, agent_name, status, status_label, run_id, message, old_board_preserved,
                           can_retry=False):
    """展示可核验的异常阶段、原榜单状态与实际处理方式。"""
    name, state, label = _text(agent_name, 64), _text(status, 64), _text(status_label, 80)
    run, detail = _text(run_id, 64), _text(message, 600) or "未知异常"
    preserved = bool(old_board_preserved)
    action = "可重试" if can_retry else "查看详情"
    if state in CONFIG_ERRORS:
        action = "检查配置"
    return Card(
        notice_title("run_failure"), "run_failure",
        fields=(("运行状态", "执行失败", False), ("异常阶段", failure_stage(state, label), False),
                ("原有榜单", "已保留" if preserved else "暂无榜单", False), ("后续处理", action, False)),
        blocks=(("异常原因", detail, False),),
        variables={"agent_name": name, "status": state, "status_label": label,
                   "run_id": run, "detail": detail, "old_board_preserved": preserved},
    )


def build_run_retry_card(*, agent_name, stage_status, status_label, run_id="", stage_message="",
                         summary_lines=(), old_board_preserved=None, stage="", count=None, can_retry=False):
    """重试状态与实际阶段成对展示，成功名单折叠，异常直接展开。"""
    name, state, label = _text(agent_name, 64), _text(stage_status, 64), _text(status_label, 80)
    run, detail = _text(run_id, 64), _text(stage_message, 400)
    fields = [("运行状态", label, False)]
    blocks = []
    summaries = [_text(line, 200) for line in islice(summary_lines or (), 8)]
    if state in {"completed", "recommendation_incomplete"}:
        if count is not None:
            fields.append(("推荐数量", f"{_text(count, 8)} 部", False))
        if detail:
            summaries = [detail, *summaries[:7]]
        if summaries:
            blocks.append(("本轮榜单", "\n".join(summaries), True))
    else:
        if stage:
            fields.append(("当前阶段" if state == "retrying" else "异常阶段", _text(stage, 48), False))
        if old_board_preserved is not None:
            fields.append(("原有榜单", "已保留" if old_board_preserved else "暂无榜单", False))
        if can_retry:
            fields.append(("后续处理", "等待结束" if state == "running" else "可重试", False))
        if detail or summaries:
            heading = "异常原因" if state == "failed" else "处理进度" if state == "retrying" else "操作提示"
            blocks.append((heading, "\n".join(filter(None, [detail, *summaries])), False))
    return Card(
        notice_title("run_retry"), "run_retry", fields=tuple(fields), blocks=tuple(blocks),
        variables={"agent_name": name, "status": state, "status_label": label,
                   "run_id": run, "detail": detail, "summary_lines": summaries,
                   "old_board_preserved": old_board_preserved is True if old_board_preserved is not None else None},
    )


def build_pending_notice_card(*, agent_name, item_type, type_label, summary, requires_superuser=False,
                              allow_custom_answer=False, link="", terminal_message="", terminal_status=""):
    """按待办种类展示问题、处理权限和实际结果。"""
    name, kind, label = _text(agent_name, 64), _text(item_type, 24), _text(type_label, 64)
    detail, terminal = _text(summary, 600), _text(terminal_message, 400)
    heading = {"proposal": "偏好建议", "question": "偏好问询", "command": "操作内容"}.get(kind, "事项内容")
    status = "待回答" if kind == "question" else "待确认"
    blocks = [(heading, detail, False)]
    if terminal:
        status = _text(terminal_status, 32) or "已处理"
        blocks.append(("处理结果", terminal, False))
    else:
        hints = []
        if kind == "proposal":
            hints.append("确认采纳后才会写入长期画像。")
        if requires_superuser:
            hints.append("此操作需要管理员在插件详情页确认。")
        if allow_custom_answer:
            hints.append("自定义回答请在插件详情页填写。")
        if hints:
            blocks.append(("操作提示", "\n".join(hints), False))
    return Card(
        notice_title("pending_notice"), "pending_notice",
        fields=(("事项类型", label, False), ("处理状态", status, False)),
        blocks=tuple(blocks), links=_links(link),
        variables={"agent_name": name, "item_type": kind, "type_label": label, "status": status,
                   "summary": detail, "requires_superuser": bool(requires_superuser),
                   "allow_custom_answer": bool(allow_custom_answer), "terminal_message": terminal},
    )
