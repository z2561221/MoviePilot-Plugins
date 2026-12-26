"""通知纯数据、能力探测与有界渲染；不访问配置或外部服务。"""

import html
import keyword
import math
import re
import unicodedata
from copy import deepcopy
from dataclasses import dataclass, replace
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

_NETWORK_NAMES = {
    'iQiyi': '爱奇艺', 'Tencent Video': '腾讯视频', 'Youku': '优酷',
    'Mango TV': '芒果TV', 'MGTV': '芒果TV', 'bilibili': 'B站', 'Bilibili': 'B站',
    'YouTube': '油管', 'Netflix': '网飞', 'Disney+': '迪士尼+', 'Apple TV+': '苹果TV+',
    'Amazon Prime Video': '亚马逊', 'Prime Video': '亚马逊',
    'CCTV-1': '央视一套', 'CCTV-8': '央视八套',
    'Hunan Television': '湖南卫视', 'Hunan TV': '湖南卫视', 'Guizhou TV': '贵州卫视',
    'Zhejiang TV': '浙江卫视', 'Zhejiang Television': '浙江卫视', 'Dragon TV': '东方卫视',
    'Jiangsu TV': '江苏卫视', 'Jiangsu Television': '江苏卫视',
    'Beijing TV': '北京卫视', 'Beijing Television': '北京卫视', 'TVB': '无线电视',
    'Fuji TV': '富士台', 'Nippon TV': '日本台', 'TV Tokyo': '东京台',
    'Kansai TV': '关西台', 'Gunma TV': '群马台',
}

_GENRE_NAMES = {
    'Sci-Fi & Fantasy': '科幻奇幻', 'Action & Adventure': '动作冒险', 'War & Politics': '战争政治',
    'Science Fiction': '科幻', 'Action': '动作', 'Adventure': '冒险', 'Animation': '动画',
    'Comedy': '喜剧', 'Crime': '犯罪', 'Documentary': '纪录片', 'Drama': '剧情',
    'Family': '家庭', 'Fantasy': '奇幻', 'History': '历史', 'Horror': '恐怖',
    'Music': '音乐', 'Mystery': '悬疑', 'Romance': '爱情', 'Thriller': '惊悚',
    'TV Movie': '电视电影', 'War': '战争', 'Western': '西部', 'Reality': '真人秀', 'Talk': '脱口秀',
}

_DOUBAN_ID_RE = re.compile(r'(?:subject|dispatch/movie)/([1-9]\d{4,12})(?:[/?#]|$)')
_IMDB_ID_RE = re.compile(r'tt\d{5,12}', re.IGNORECASE)
_HTML_TAG_RE = re.compile(r'<[^>]+>')
_YEAR_SUFFIX_RE = re.compile(r'[（(](?:19|20)\d{2}[）)]\s*$')
_CJK_RE = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff]')


def is_safe_http_url(value) -> bool:
    """对齐宿主链接校验，拒绝异常端口、凭据、控制字符及首尾空白。"""
    raw = str(value or '')
    if not raw or raw != raw.strip() or any(
        ch.isspace() or ch == '\\' or unicodedata.category(ch) == 'Cc' for ch in raw
    ):
        return False
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return False
    return (parsed.scheme in ('http', 'https') and bool(hostname)
            and parsed.username is None and parsed.password is None)


def is_hotlink_protected_image(value) -> bool:
    """识别带防盗链限制的豆瓣图床域名，避免 Telegram 服务端拉图失败。"""
    host = (urlsplit(str(value or '').strip()).hostname or '').lower()
    return host == 'doubanio.com' or host.endswith('.doubanio.com')


def extract_douban_id(value) -> str:
    """从纯数字标识或豆瓣条目/移动端跳转链接中提取标准豆瓣 ID。"""
    text = str(value or '').strip()
    if not text:
        return ''
    if re.fullmatch(r'[1-9]\d{4,12}', text):
        return text
    match = _DOUBAN_ID_RE.search(text)
    return match.group(1) if match else ''


def extract_numeric_id(value) -> str:
    """校验并返回正整数媒体编号字符串，非法值返回空串。"""
    text = str(value or '').strip()
    return text if re.fullmatch(r'[1-9]\d{0,15}', text) else ''


def extract_imdb_id(value) -> str:
    """校验并返回标准小写 IMDb 编号，非法值返回空串。"""
    match = _IMDB_ID_RE.fullmatch(str(value or '').strip())
    return match.group(0).lower() if match else ''


def has_cjk_text(value) -> bool:
    """判断文本是否包含中文字符，用于区分中英文题材。"""
    return bool(_CJK_RE.search(str(value or '')))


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
    image: str = ''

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


def _format_season_tag(season) -> str:
    """将原生季号格式化为与宿主一致的 S01/S02 标记，保留第零季。"""
    if season is None or isinstance(season, bool):
        return ''
    try:
        number = int(str(season).strip())
    except (TypeError, ValueError):
        return ''
    if number < 0:
        return ''
    return f'S{number:02d}'


def _format_title_year(title, year) -> str:
    """将片名与四位年份合成与宿主订阅卡一致的 title_year 标题。"""
    clean_title = field(title or '未命名条目', 160) or '未命名条目'
    year_match = re.search(r'(?:19|20)\d{2}', str(year or ''))
    clean_year = year_match.group(0) if year_match else ''
    if clean_year and not _YEAR_SUFFIX_RE.search(clean_title):
        return f'{clean_title} ({clean_year})'
    return clean_title


def _format_type_category(media_type, category) -> str:
    """将媒体类型与分类合并为简洁展示文案，去除重复的媒体类型前缀。"""
    kind = media_kind(media_type)
    base = {'movie': '电影', 'tv': '剧集'}.get(kind, '')
    clean_cat = field(category, 60)
    if clean_cat:
        for prefix in ('剧集/', '电视剧/', '电影/'):
            if clean_cat.startswith(prefix):
                clean_cat = clean_cat[len(prefix):].strip()
                break
        if clean_cat in (base, '电视剧' if base == '剧集' else ''):
            clean_cat = ''
    if base and clean_cat:
        return f'{base} · {clean_cat}'
    return base or clean_cat or '未知'


def _format_vote(vote_average) -> str:
    """将正数评分格式化为与宿主订阅卡一致的星标分值。"""
    if vote_average in (None, '') or isinstance(vote_average, bool):
        return ''
    try:
        score = float(vote_average)
    except (TypeError, ValueError):
        return ''
    if not math.isfinite(score) or score <= 0:
        return ''
    formatted = f'{score:.1f}'.rstrip('0').rstrip('.')
    return f'⭐ {formatted}/10'


def _normalize_list_items(values, limit) -> list[str]:
    """从列表或分隔字符串中去重提取有序文本条目。"""
    if isinstance(values, str):
        raw_items = re.split(r'[,/·、\n]+', values)
    elif isinstance(values, (list, tuple)):
        raw_items = values
    else:
        return []
    result = []
    seen = set()
    for item in raw_items:
        name = item.get('name') if isinstance(item, dict) else getattr(item, 'name', item)
        clean = field(name, 48)
        key = clean.casefold()
        if clean and key not in seen:
            seen.add(key)
            result.append(clean)
            if len(result) >= limit:
                break
    return result


def _format_networks(networks) -> str:
    """提取最多两个播出平台并按宿主习惯映射为中文简称。"""
    items = _normalize_list_items(networks, 2)
    mapped = []
    seen = set()
    for item in items:
        label = _NETWORK_NAMES.get(item, item)
        if label not in seen:
            seen.add(label)
            mapped.append(label)
    return ' · '.join(mapped)


def _format_genres(genres) -> str:
    """提取最多三个题材，英文题材按常见对照表翻译为中文。"""
    items = _normalize_list_items(genres, 3)
    mapped = []
    seen = set()
    for item in items:
        label = _GENRE_NAMES.get(item, item)
        if label not in seen:
            seen.add(label)
            mapped.append(label)
    return ' · '.join(mapped)


def _format_actors(actors) -> str:
    """提取最多五位参演人员并以斜杠分隔，避免与外文名间隔点混淆。"""
    return ' / '.join(_normalize_list_items(actors, 5))


def _format_overview(overview, limit=160) -> str:
    """清理剧情简介中的 HTML 标签与多余换行，并按宿主长度上限安全截断。"""
    cleaned = _HTML_TAG_RE.sub('', str(overview or ''))
    return field(cleaned, limit)


def _observation_links(*, media_type, douban_id='', tmdb_id='', imdb_id='', bangumi_id='',
                       source_link='', detail_link='') -> tuple[tuple[str, str], ...]:
    """构造豆瓣优先的多源条目跳转链接及可选插件待定区入口。"""
    links = []
    seen_urls = set()

    def add(label, url):
        """校验安全地址并去重后加入链接元组。"""
        if label and len(str(url or '')) <= 180 and is_safe_http_url(url) and url not in seen_urls:
            seen_urls.add(url)
            links.append((label, url))

    clean_douban = extract_douban_id(douban_id) or extract_douban_id(source_link)
    if clean_douban:
        add(f'豆瓣:{clean_douban}', f'https://movie.douban.com/subject/{clean_douban}/')
    else:
        source_host = (urlsplit(source_link).hostname or '').lower() if is_safe_http_url(source_link) else ''
        if source_host == 'douban.com' or source_host.endswith('.douban.com'):
            add('豆瓣', source_link)

    clean_tmdb = extract_numeric_id(tmdb_id)
    if clean_tmdb:
        tmdb_kind = 'movie' if media_kind(media_type) == 'movie' else 'tv'
        add(f'TMDB:{clean_tmdb}', f'https://www.themoviedb.org/{tmdb_kind}/{clean_tmdb}')

    clean_imdb = extract_imdb_id(imdb_id)
    if clean_imdb:
        add(f'IMDb:{clean_imdb}', f'https://www.imdb.com/title/{clean_imdb}/')

    clean_bangumi = extract_numeric_id(bangumi_id)
    if clean_bangumi:
        add(f'Bangumi:{clean_bangumi}', f'https://bgm.tv/subject/{clean_bangumi}')

    if not links and is_safe_http_url(source_link):
        add('条目详情', source_link)

    if is_safe_http_url(detail_link):
        add('打开订阅待定区', detail_link)
    return tuple(links)


def build_observation_entry_card(*, title, rank_name, days, deadline, media_type=None, season=None, link='',
                                 year='', category='', vote_average=None,
                                 networks=(), genres=(), actors=(), overview='', image='',
                                 douban_id='', tmdb_id='', imdb_id='', bangumi_id='', source_link=''):
    """对齐宿主添加订阅富文本卡片样式，保留插件来源标识、剧集季号与豆瓣跳转链接。"""
    title_year = _format_title_year(title, year)
    year_match = re.search(r'\((?:19|20)\d{2}\)$', title_year)
    if year_match:
        year_suffix = year_match.group(0)
        title_year = field(title_year[:-len(year_suffix)], 120) + ' ' + year_suffix
    else:
        title_year = field(title_year, 128)
    explicit_season_tag = _format_season_tag(season)
    display_season_tag = explicit_season_tag or ('S01' if media_kind(media_type) == 'tv' else '')
    heading = f'{title_year} {explicit_season_tag}' if explicit_season_tag else title_year
    type_category = _format_type_category(media_type, category)
    vote_text = _format_vote(vote_average)
    networks_text = _format_networks(networks)
    genres_text = _format_genres(genres)
    actors_text = _format_actors(actors)
    overview_text = _format_overview(overview, 160)
    clean_rank = field(rank_name, 80)
    clean_deadline = field(deadline, 80)
    clean_douban = extract_douban_id(douban_id) or extract_douban_id(source_link)
    clean_tmdb = extract_numeric_id(tmdb_id)
    clean_imdb = extract_imdb_id(imdb_id)
    clean_bangumi = extract_numeric_id(bangumi_id)
    safe_image = str(image or '')
    if not (is_safe_http_url(safe_image) and not is_hotlink_protected_image(safe_image)):
        safe_image = ''

    short_rows = (
        ('类型', type_category),
        ('季号', display_season_tag),
        ('评分', vote_text),
        ('平台', networks_text),
        ('榜单', clean_rank),
        ('待定期', f'{days} 天' if days not in (None, '') else ''),
        ('到期', clean_deadline),
    )
    wide_rows = (
        ('题材', genres_text),
        ('参演', actors_text),
    )
    card_fields = tuple(
        (label, field(value, 180), False) for label, value in short_rows if value not in (None, '')
    ) + tuple(
        (label, field(value, 180), True) for label, value in wide_rows if value not in (None, '')
    )
    card_links = _observation_links(
        media_type=media_type, douban_id=clean_douban, tmdb_id=clean_tmdb,
        imdb_id=clean_imdb, bangumi_id=clean_bangumi, source_link=source_link, detail_link=link,
    )
    card_blocks = (('📖 剧情简介', overview_text, True),) if overview_text else ()
    douban_url = f'https://movie.douban.com/subject/{clean_douban}/' if clean_douban else ''
    variables = {
        'title': field(title or '未命名条目', 160),
        'year': field(year, 12),
        'title_year': title_year,
        'season': season if type(season) is int else None,
        'season_fmt': display_season_tag,
        'media_type': media_kind(media_type),
        'category': field(category, 60),
        'vote_average': float(vote_average) if isinstance(vote_average, (int, float))
        and not isinstance(vote_average, bool) and math.isfinite(vote_average) and vote_average > 0 else None,
        'networks': networks_text,
        'genres': genres_text,
        'actors': actors_text,
        'overview': overview_text,
        'image': safe_image,
        'douban_id': clean_douban,
        'douban_url': douban_url,
        'tmdb_id': clean_tmdb,
        'imdb_id': clean_imdb,
        'bangumi_id': clean_bangumi,
        'rank_name': clean_rank,
        'days': days,
        'deadline': clean_deadline,
        'status': 'observing',
    }
    return _bound_observation_card(Card(
        title=f'⏳ {heading}｜豆瓣中心·订阅待定',
        notice_type='observation_entry',
        fields=card_fields,
        blocks=card_blocks,
        links=card_links,
        variables=variables,
        image=safe_image,
    ))


def _bound_observation_card(card: Card) -> Card:
    """将带封面的待定卡控制在 Telegram caption 阈值内，保留标题、作品链接和按钮。"""
    # Telegram caption 上限为 1024 个 UTF-16 单元，按 HTML 转义后的正文计数并为宿主默认入口留余量。
    # post_message 不提供可依赖的分段消息 ID 集合，因此待定卡必须在发送前保持单条。
    limit = 760
    fields = list(card.fields)
    blocks = list(card.blocks)
    while utf16_length(html.escape(card.title + card.plain_text(), quote=False)) > limit:
        excess = utf16_length(html.escape(card.title + card.plain_text(), quote=False)) - limit
        if blocks:
            title, text, collapsed = blocks[0]
            escaped_length = utf16_length(html.escape(text, quote=False))
            shorter = field(text, max(0, utf16_length(text) - excess - 8 * max(1, escaped_length // max(1, utf16_length(text)))))
            blocks = [] if not shorter else [(title, shorter, collapsed), *blocks[1:]]
        elif any(label == '参演' for label, _value, _wide in fields):
            fields = [row for row in fields if row[0] != '参演']
        elif any(label == '题材' for label, _value, _wide in fields):
            fields = [row for row in fields if row[0] != '题材']
        elif any(label == '平台' for label, _value, _wide in fields):
            fields = [row for row in fields if row[0] != '平台']
        elif any(label == '到期' for label, _value, _wide in fields):
            fields = [row for row in fields if row[0] != '到期']
        elif any(label == '榜单' for label, _value, _wide in fields):
            fields = [row for row in fields if row[0] != '榜单']
        elif fields:
            index = max(range(len(fields)), key=lambda row_index: utf16_length(fields[row_index][1]))
            label, value, wide = fields[index]
            escaped_length = utf16_length(html.escape(value, quote=False))
            expansion = max(1, escaped_length // max(1, utf16_length(value)))
            shortened = field(value, max(0, utf16_length(value) - excess * expansion - 8 * expansion))
            if shortened == value:
                fields.pop(index)
            else:
                fields[index] = (label, shortened, wide)
        else:
            break
        card = replace(card, fields=tuple(fields), blocks=tuple(blocks))
    return card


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
