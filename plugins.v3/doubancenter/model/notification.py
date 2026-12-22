"""通知纯数据、能力探测与有界渲染；不访问配置或外部服务。"""

import html
import keyword
import math
import re
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as data_field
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

RESERVED_TEMPLATE_NAMES = frozenset({
    'notice', 'message', 'meta', 'mediainfo', 'torrentinfo', 'transferinfo',
    'file_extension', 'episodes_info', 'include_raw_objects', 'aggregate_music_album', 'instance_name',
})


def supports_rich_plugin_notice():
    """依据已加载 SDK 的真实能力选择结构化通知路径。"""
    return ContentType is not None and hasattr(ContentType, 'PluginMessage') and NotificationContent is not None


def sanitize_template_vars(variables):
    """复制合法公共变量，仅允许四层以内且浮点有限的纯 JSON 树。"""
    def valid(value, depth=0):
        """逐层验证 JSON 原生类型，深度上限同时阻断循环引用。"""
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
    return deepcopy({key: value for key, value in variables.items()
                     if type(key) is str and key.isidentifier() and not keyword.iskeyword(key)
                     and not key.startswith('_') and key not in RESERVED_TEMPLATE_NAMES and valid(value)})


def utf16_length(text):
    """按消息平台的 UTF-16 编码单元计算长度。"""
    return len(text.encode('utf-16-le', errors='replace')) // 2


def field(value, limit=120):
    """压平空白并按 UTF-16 安全截断，不拆开 emoji 或代理对。"""
    if limit <= 0:
        return ''
    text = ' '.join(str(value if value is not None else '').split())
    data = text.encode('utf-16-le', errors='replace')
    if len(data) <= 2 * limit:
        return data.decode('utf-16-le')
    return data[:2 * (limit - 1)].decode('utf-16-le', errors='ignore').rstrip() + '…'


def redact_credentials(value, secrets=()):
    """清除给定凭据及 Cookie 分值和常见令牌赋值，不读取配置。"""
    text = str(value or '')
    sensitive = set()
    for item in secrets:
        if item:
            raw = str(item)
            sensitive.add(raw)
            sensitive.update(part.split('=', 1)[1].strip().strip('"\'')
                             for part in raw.split(';') if '=' in part)
    for secret in sorted(filter(None, sensitive), key=len, reverse=True):
        text = text.replace(secret, '[已隐藏]')
    text = re.sub(r'(?i)\b(?:set-cookie|cookie)\s*[:=][^\r\n]*', '凭据：[已隐藏]', text)
    return re.sub(
        r'''(?ix)\b(dbcl2|ck|bid|sessionid|session|token|apikey|api_key|authorization)
            \s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s;,&<>]+)''',
        r'\1=[已隐藏]', text,
    )


def notification_title(name):
    """统一通知名称前缀，并兼容传入旧版品牌前缀。"""
    value = field(name)
    for prefix in ('豆瓣中心·', '豆瓣中心 ·', '豆瓣 '):
        if value.startswith(prefix):
            value = value[len(prefix):].strip()
            break
    return f'豆瓣中心·{field(value)}'


@dataclass(frozen=True)
class Card:
    """保存通知原文快照，结构化输出交由宿主渲染，HTML 仅在编辑出口转义。"""

    title: str
    notice_type: str
    fields: tuple = ()
    blocks: tuple = ()
    links: tuple = ()
    variables: dict = data_field(default_factory=dict)
    footer: str = ''

    def content(self):
        """每次生成独立的宿主内容对象，不与模板样本共享可变字段。"""
        return NotificationContent(
            title=self.title,
            fields=[NotificationField(label, str(value), full_width=wide) for label, value, wide in self.fields],
            blocks=[NotificationBlock(title=title, text=text, collapsed=collapsed)
                    for title, text, collapsed in self.blocks],
            links=[NotificationLink(label=label, url=url) for label, url in self.links],
            footer=self.footer or None,
        )

    def rich_payload(self):
        """生成结构化内容、对应纯文本与清洗后的模板变量。"""
        content = self.content()
        return {'title': self.title, 'text': content.plain_text(), 'rich_content': content,
                'notice_type': self.notice_type, 'template_vars': sanitize_template_vars(self.variables)}

    def render(self, html_mode=False):
        """在完整行边界控制编辑长度，HTML 模式转义所有动态文本和链接。"""
        def show(value):
            """限制单行原文后再转义，避免切断 HTML 实体。"""
            text = field(value, 400)
            return html.escape(text, quote=True) if html_mode else text

        heading = show(self.title)
        lines = [f'<b>{heading}</b>' if html_mode else heading]
        rows = [f'{show(label)}：{show(value)}' for label, value, _wide in self.fields]
        for title, text, _collapsed in self.blocks:
            rows.append(f'<b>{show(title)}</b>' if html_mode else show(title))
            rows.extend(show(row) for row in str(text).splitlines())
        for label, url in self.links:
            if urlsplit(url).scheme in ('http', 'https'):
                rows.append(f'<a href="{html.escape(url, quote=True)}">{show(label)}</a>'
                            if html_mode else f'{show(label)}：{url}')
        footer = show(self.footer) if self.footer else ''
        for row in rows:
            candidate = [*lines, row, footer] if footer else [*lines, row]
            if utf16_length('\n'.join(candidate)) > 3500:
                lines.append('其余内容请查看插件详情')
                break
            lines.append(row)
        if footer:
            lines.append(footer)
        return '\n'.join(lines)


def _media_title(title, season):
    """将作品名与原生季号合成有界展示标题，保留第零季。"""
    suffix = f' · 第 {field(season, 12)} 季' if season is not None else ''
    return field(title or '未命名条目', 160) + suffix


def build_observation_entry_card(*, title, rank_name, days, deadline, season=None, link=''):
    """构造真实入观察通知，说明尚未订阅及可用操作。"""
    media = _media_title(title, season)
    return Card(
        notification_title('订阅待定入队'), 'observation_entry',
        fields=(('作品', media, True), ('来源榜单', field(rank_name), False),
                ('待定期', f'{days} 天', False), ('预计到期', field(deadline), False),
                ('状态', '尚未订阅 · 待定中', True)),
        blocks=(('操作说明', '可立即订阅，或移除以忽略该榜单条目；也可打开插件订阅待定区处理。', False),),
        links=(('打开订阅待定区', link),) if link else (),
        variables={'title': media, 'rank_name': field(rank_name), 'days': days,
                   'deadline': field(deadline), 'status': 'observing'},
    )


def build_observation_action_card(*, status, message, title='', rank_name='', season=None, authorized=False, busy=False):
    """构造操作回执，仅在已授权且非忙碌时附带已核验的作品摘要。"""
    fields = [('处理状态', field(status), True)]
    variables = {'status': field(status), 'detail': field(message, 600)}
    if authorized and not busy:
        if title:
            fields.append(('作品', _media_title(title, season), True))
            variables['title'] = _media_title(title, season)
        if rank_name:
            fields.append(('来源榜单', field(rank_name), False))
            variables['rank_name'] = field(rank_name)
    return Card(notification_title('订阅待定'), 'observation_action', fields=tuple(fields),
                blocks=(('结果说明', field(message, 600), False),), variables=variables)


def build_folio_sync_card(*, success, message, time):
    """从已脱敏的同步结果构造观影档案成功或失败卡片。"""
    status = '成功' if success else '失败'
    detail = field(redact_credentials(message), 600)
    return Card(notification_title('观影档案同步'), 'folio_sync',
                fields=(('同步结果', status, False), ('时间', field(time), False)),
                blocks=(('同步明细', detail, False),),
                variables={'status': 'success' if success else 'failed', 'time': field(time), 'detail': detail})


def build_wish_sync_card(*, message, time):
    """从已脱敏的故障说明构造想看同步失败卡片。"""
    detail = field(redact_credentials(message), 600)
    return Card(notification_title('想看同步失败'), 'wish_sync',
                fields=(('同步状态', '失败', False), ('时间', field(time), False)),
                blocks=(('故障说明', detail, False),),
                variables={'status': 'failed', 'time': field(time), 'detail': detail})


def build_account_alert_card(*, title, message, time):
    """构造账号异常卡片，移除凭据赋值并附带登录与网络检查建议。"""
    title = notification_title(redact_credentials(title))
    detail = field(redact_credentials(message), 600)
    return Card(title, 'account_alert',
                fields=(('告警类型', title, True), ('时间', field(time), False)),
                blocks=(('异常说明', detail, False), ('处理建议', '请检查豆瓣登录状态和网络访问，必要时更新 Cookie。', False)),
                variables={'status': 'warning', 'alert_type': title, 'time': field(time), 'detail': detail})
