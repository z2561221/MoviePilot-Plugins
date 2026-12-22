"""通知纯数据、能力探测与有界渲染；不访问配置或外部服务。"""

import html
import keyword
import math
import re
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field as data_field
from urllib.parse import urlsplit

from .folio_record import media_kind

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


NOTICE_NAMES = {
    'observation_entry': '订阅待定',
    'observation_action': '待定回执',
    'folio_sync': '观影同步',
    'wish_sync': '想看同步',
    'account_alert': '账号告警',
}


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

    def plain_text(self):
        """旧宿主沿用纯文本投递，但与富文本共享字段、原因和入口。"""
        rows = [f'{label}：{value}' for label, value, _wide in self.fields]
        rows.extend(f'{label}：{url}' for label, url in self.links)
        for title, text, _collapsed in self.blocks:
            rows.extend(part for part in (title, text) if part)
        if self.footer:
            rows.append(self.footer)
        return '\n'.join(rows)

    def telegram_edit_source(self):
        """按宿主编辑入口接受的 Markdown 编码表格；不向普通 HTML 正文塞表格标签。"""
        rows = []
        for label, value, wide in self.fields:
            cells = [_markdown_text(label), f'**{_markdown_text(value)}**']
            if not wide and rows and len(rows[-1][1]) == 2 and not rows[-1][0]:
                rows[-1] = (False, rows[-1][1] + cells)
            else:
                rows.append((wide, cells))
        width = max((len(cells) for _, cells in rows), default=2)
        table = ['| ' + ' | '.join(cells + [''] * (width - len(cells))) + ' |' for _, cells in rows]
        if table:
            table.insert(1, '| ' + ' | '.join(['---'] * width) + ' |')
        parts = [f'### {_markdown_text(self.title)}', '\n'.join(table)]
        parts.extend(_markdown_text(text) for _, text, _ in self.blocks if text)
        return '\n\n'.join(part for part in parts if part)


def _markdown_text(value):
    """转义动态内容，避免插入标题、表格、链接和 HTML 标记。"""
    return re.sub(r'([\\`*_{}\[\]()#+.!~|\-])', r'\\\1', html.escape(str(value), quote=False))


def _card(kind, fields, *, detail='', links=(), variables=None):
    """统一标题、表格与可选的无标题补充说明；缺失的值不展示空占位。"""
    return Card(
        title=f'豆瓣中心·{NOTICE_NAMES[kind]}', notice_type=kind,
        fields=tuple((label, field(value, 180), False) for label, value in fields if value not in (None, '')),
        blocks=((None, field(detail, 600), False),) if detail else (),
        links=links, variables=variables or {},
    )


def _media_title(title, season):
    """将作品名与原生季号合成有界展示标题，保留第零季。"""
    suffix = f' · 第 {field(season, 12)} 季' if season is not None else ''
    return field(title or '未命名条目', 160) + suffix


def _media_fields(media, media_type):
    """展示已确认的电影或剧集类型；不从片名猜测未知类型。"""
    kind = media_kind(media_type)
    return (('剧名' if kind == 'tv' else '片名' if kind == 'movie' else '作品', media),
            ('类型', {'movie': '电影', 'tv': '剧集'}.get(kind, '未知')))


def build_observation_entry_card(*, title, rank_name, days, deadline, media_type=None, season=None, link=''):
    """用片名、类型、当前状态和期限展示新待定条目。"""
    media = _media_title(title, season)
    return _card(
        'observation_entry', (*_media_fields(media, media_type), ('状态', '待定中'),
                              ('待定榜单', rank_name), ('待定期', f'{days} 天'), ('预计到期', deadline)),
        links=(('打开订阅待定区', link),) if urlsplit(link).scheme in ('http', 'https') else (),
        variables={'title': media, 'rank_name': field(rank_name), 'days': days,
                   'deadline': field(deadline), 'status': 'observing'},
    )


def build_observation_action_card(*, status, message, title='', rank_name='', media_type=None,
                                  season=None, authorized=False, busy=False, completed=False):
    """构造操作回执，仅在已授权且非忙碌时附带已核验的作品摘要。"""
    fields = []
    variables = {'status': field(status), 'detail': field(message, 600)}
    if authorized and not busy:
        if title:
            variables['title'] = _media_title(title, season)
            fields.extend(_media_fields(variables['title'], media_type))
        variables['rank_name'] = field(rank_name)
    fields.extend((('状态', status), ('待定榜单', variables.get('rank_name'))))
    return _card('observation_action', fields, detail='' if completed else message, variables=variables)


def build_folio_sync_card(*, success, title, media_type, watch_status, time):
    """从已脱敏的同步结果构造观影档案成功或失败卡片。"""
    status = '成功' if success else '失败'
    watch = {'do': '在看', 'collect': '看过'}.get(watch_status, '')
    media = field(redact_credentials(title), 160) or '未命名条目'
    detail = f'《{media}》已在豆瓣标记为「{watch}」。' if success and watch else (
        f'《{media}》已同步到豆瓣档案。' if success else '豆瓣未确认写入，已保留待同步记录。'
    )
    return _card(
        'folio_sync', (*_media_fields(media, media_type), ('同步结果', status),
                       ('观影状态' if success else '目标状态', watch),
                       ('同步至', '豆瓣档案'), ('同步时间', time)),
        detail='' if success else detail,
        variables={'status': 'success' if success else 'failed', 'time': field(time), 'detail': detail,
                   'title': media, 'media_type': media_kind(media_type), 'watch_status': watch_status},
    )


def build_wish_sync_card(*, message, time):
    """从已脱敏的故障说明构造想看同步失败卡片。"""
    detail = field(redact_credentials(message), 600)
    return _card('wish_sync', (('同步结果', '失败'), ('同步时间', time)), detail=detail,
                 variables={'status': 'failed', 'time': field(time), 'detail': detail})


def build_account_alert_card(*, title, message, time):
    """构造账号异常卡片，移除凭据赋值并附带登录与网络检查建议。"""
    reason = field(redact_credentials(title)).removeprefix('豆瓣中心·').removeprefix('豆瓣中心 ·').removeprefix('豆瓣 ').strip()
    detail = field(redact_credentials(message), 600)
    return _card('account_alert', (('状态', '异常'), ('时间', time), ('告警原因', reason)), detail=detail,
                 variables={'status': 'warning', 'alert_type': f'豆瓣中心·{reason}', 'time': field(time), 'detail': detail})
