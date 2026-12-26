"""结构化通知的 SDK 替身、旧宿主回退及观察操作安全回归。"""

import ast
import copy
import importlib.util
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit

import pytest
from app.plugins.doubancenter import DoubanCenter
from app.plugins.doubancenter.adapter import notification as adapter
from app.plugins.doubancenter.model import notification as fmt
from app.plugins.doubancenter.model.notification_types import build_notification_types
from app.plugins.doubancenter.service import folio_account, lifecycle
from app.plugins.doubancenter.service import observation_actions as actions
from app.plugins.doubancenter.service import rank_notifications as notices
from app.schemas.types import MessageType, NotificationChannel

from .test_observation_notifications import (
    RANK,
    ROUTE,
    callback,
    create_observation,
    plugin,
    send_notice,
    session_for,
)


@dataclass
class NotificationField:
    label: str
    value: str
    full_width: bool = False


@dataclass
class NotificationBlock:
    title: str = None
    text: str = None
    collapsed: bool = False


@dataclass
class NotificationLink:
    label: str
    url: str

    def __post_init__(self):
        """用宿主 NotificationLink 契约拒绝无效地址，防止插件漏做边界校验。"""
        if (not self.url or self.url != self.url.strip()
                or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in self.url)):
            raise ValueError('invalid URL whitespace or control character')
        parsed = urlsplit(self.url)
        _ = parsed.port
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            raise ValueError('invalid notification URL')


@dataclass
class NotificationContent:
    title: str = None
    fields: list = field(default_factory=list)
    blocks: list = field(default_factory=list)
    links: list = field(default_factory=list)
    footer: str = None

    def plain_text(self):
        parts = [
            *[f'{item.label}：{item.value}' for item in self.fields],
            *[f'{item.label}：{item.url}' for item in self.links],
            *['\n'.join(part for part in (item.title, item.text) if part) for item in self.blocks],
        ]
        if self.footer:
            parts.append(self.footer)
        return '\n'.join(parts)


@dataclass
class PluginNotificationSample:
    title: str
    text: str = None
    image: str = None
    content: NotificationContent = None
    variables: dict = field(default_factory=dict)


@dataclass
class PluginNotificationType:
    type: str
    name: str
    description: str = None
    sample: PluginNotificationSample = None


def load_probe(monkeypatch, name):
    qualified = f'{fmt.__package__}.{name}'
    spec = importlib.util.spec_from_file_location(qualified, fmt.__file__)
    probe = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, qualified, probe)
    spec.loader.exec_module(probe)
    return probe


@pytest.fixture
def rich(monkeypatch):
    sdk = ModuleType('app.sdk.notification')
    sdk.ContentType = SimpleNamespace(PluginMessage='pluginMessage')
    for name in ('NotificationField', 'NotificationBlock', 'NotificationLink', 'NotificationContent',
                 'PluginNotificationSample', 'PluginNotificationType'):
        setattr(sdk, name, globals()[name])
    monkeypatch.setitem(sys.modules, sdk.__name__, sdk)
    probe = load_probe(monkeypatch, 'douban_rich_notification_probe')
    assert probe.supports_rich_plugin_notice()
    for name in vars(sdk):
        if not name.startswith('_'):
            monkeypatch.setattr(fmt, name, getattr(sdk, name))
    return sdk


def assert_rich(payload, kind):
    assert payload['notice_type'] == kind
    assert isinstance(payload['rich_content'], NotificationContent)
    assert payload['title'] == payload['rich_content'].title
    assert payload['text'] == payload['rich_content'].plain_text()
    assert payload['rich_content'].footer is None
    assert '来源：豆瓣中心' not in payload['text']
    assert payload['template_vars'] == fmt.sanitize_template_vars(payload['template_vars'])
    json.dumps(payload['template_vars'], allow_nan=False)
    assert payload['mtype'] in (MessageType.Plugin, MessageType.Subscribe)


def test_old_host_import_and_static_declarations(monkeypatch):
    monkeypatch.setitem(sys.modules, 'app.sdk.notification', None)
    probe = load_probe(monkeypatch, 'douban_legacy_notification_probe')
    assert not probe.supports_rich_plugin_notice()
    monkeypatch.setattr(fmt, 'ContentType', None)
    assert DoubanCenter.get_notification_types() == []


@pytest.mark.parametrize('missing', ['ContentType', 'PluginMessage', 'NotificationContent'])
def test_capability_checks_actual_exports(rich, monkeypatch, missing):
    if missing == 'PluginMessage':
        monkeypatch.setattr(fmt, 'ContentType', SimpleNamespace())
    else:
        monkeypatch.setattr(fmt, missing, None)
    assert not fmt.supports_rich_plugin_notice()
    assert build_notification_types() == []


def test_five_static_samples_have_no_io_and_no_shared_state(rich, monkeypatch):
    def no_io(*_args, **_kwargs):
        pytest.fail('静态通知声明不得访问配置、存储或磁盘')

    from app.sdk.services import ServiceConfigHelper

    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', no_io)
    for name in ('get_config', 'get_data'):
        monkeypatch.setattr(DoubanCenter, name, no_io)
    monkeypatch.setattr('builtins.open', no_io)
    monkeypatch.setattr(Path, 'open', no_io)
    kinds = DoubanCenter.get_notification_types()
    assert {item.type for item in kinds} == {
        'observation_entry', 'observation_action', 'folio_sync', 'wish_sync', 'account_alert',
    }
    names = ['订阅待定', '待定回执', '观影同步', '想看同步', '账号告警']
    assert [item.name for item in kinds] == names
    assert kinds[0].sample.title == '⏳ 流浪地球3 (2027)｜豆瓣中心·订阅待定'
    assert [item.sample.title for item in kinds[1:]] == [f'豆瓣中心·{name}' for name in names[1:]]
    assert len({id(item.sample) for item in kinds}) == 5
    for item in kinds:
        assert isinstance(item, PluginNotificationType)
        assert item.name and item.description and item.sample.title
        assert item.sample.text == item.sample.content.plain_text()
        assert item.sample.content.footer is None
        assert '来源：豆瓣中心' not in item.sample.text
        assert item.sample.variables == fmt.sanitize_template_vars(item.sample.variables)
    for item in kinds[1:]:
        assert not any(row.full_width for row in item.sample.content.fields)
        assert all(block.title is None for block in item.sample.content.blocks)
    assert all(not item.sample.content.blocks for item in kinds[1:3])
    assert [(row.label, row.value, row.full_width) for row in kinds[0].sample.content.fields] == [
        ('类型', '电影 · 华语电影', False), ('评分', '⭐ 8.4/10', False),
        ('榜单', '即将上映', False), ('待定期', '2 天', False), ('到期', '2026-12-21 12:00', False),
        ('题材', '科幻 · 冒险 · 灾难', True), ('参演', '吴京 / 刘德华 / 李雪健', True),
    ]
    assert [(link.label, link.url) for link in kinds[0].sample.content.links] == [
        ('豆瓣:35295960', 'https://movie.douban.com/subject/35295960/'),
        ('TMDB:1079091', 'https://www.themoviedb.org/movie/1079091'),
        ('打开订阅待定区', 'https://moviepilot.example/#/plugins?tab=installed&id=DoubanCenter'),
    ]
    assert len(kinds[0].sample.content.blocks) == 1
    assert kinds[0].sample.content.blocks[0].title == '📖 剧情简介'
    assert kinds[0].sample.content.blocks[0].collapsed is True
    kinds[0].sample.variables['status'] = '污染'
    kinds[0].sample.content.fields[0].value = '污染'
    fresh = build_notification_types()
    assert fresh[0].sample.variables['status'] == 'observing'
    assert fresh[0].sample.content.fields[0].value != '污染'


def test_template_vars_are_bounded_pure_json_and_detached():
    class FakeInt(int):
        pass

    class FakeStr(str):
        pass

    cycle = []
    cycle.append(cycle)
    good = {'none': None, 'boolean': True, 'number': 2, 'finite': 0.5, 'text': '<&>',
            'nested': [{'level': [None, {'value': 2}]}]}
    bad = {**dict.fromkeys(fmt.RESERVED_TEMPLATE_NAMES, 'reserved'), '_private': 1, 'a-b': 1, 'for': 1,
           'nan': float('nan'), 'inf': float('inf'), 'negative_inf': -float('inf'), 'subclass': FakeInt(3),
           'subtext': FakeStr('bad'), 'cycle': cycle, 'deep': [[[[[]]]]], 'object': object(),
           'tuple': (1,), 'set': {1}, 'key_type': {1: 'bad'}, 123: 'bad'}
    assert fmt.sanitize_template_vars({**good, **bad}) == good
    assert fmt.sanitize_template_vars([]) == {}
    sanitized = fmt.sanitize_template_vars(good)
    sanitized['nested'][0]['level'].append(4)
    assert sanitized != good


@pytest.mark.parametrize('limit', [0, 1, 2, 3, 4, 5, 120])
def test_utf16_truncation_preserves_emoji_and_limit(limit):
    text = fmt.field(' 😀\n' * 200, limit)
    assert fmt.utf16_length(text) <= limit
    assert '\ufffd' not in text and '\n' not in text
    text.encode('utf-16-le').decode('utf-16-le')
    assert fmt.utf16_length('😀') == 2


@pytest.mark.parametrize('url', [
    'https://[broken/',
    'https://example.com:99999/',
    'https://example.com:abc/',
    'https://user@example.com/item',
    'https://example.com/item\nnext',
    ' https://example.com/item',
    'https://example.com/item ',
])
def test_host_notification_link_and_cover_url_contract_rejects_malformed_values(rich, url):
    assert not fmt.is_safe_http_url(url)
    with pytest.raises(ValueError):
        NotificationLink('bad', url)
    card = fmt.build_observation_entry_card(
        title='安全校验', rank_name='即将上映', days=3, deadline='2026-12-25',
        source_link=url, image=url,
    )
    assert card.image == ''
    assert all(link.url != url for link in card.links)


def test_pending_card_stays_under_telegram_caption_limit_and_keeps_core_links(rich):
    card = fmt.build_observation_entry_card(
        title='作品' * 120, rank_name='榜单' * 80, days=365, deadline='期限' * 80,
        media_type='tv', season=3, year='2027', category='类型' * 60,
        vote_average=8.6, networks=['平台' * 80, '第二平台' * 40],
        genres=['题材' * 80, '第二题材' * 40], actors=['演员' * 60] * 5,
        overview='简介😀' * 300, image='https://image.example/poster.jpg',
        douban_id='35295960', tmdb_id='1079091', imdb_id='tt1234567', bangumi_id='12345',
    )
    content = card.content()
    rendered_units = fmt.utf16_length(card.title + content.plain_text())
    assert rendered_units <= 1024
    assert fmt.utf16_length(fmt.html.escape(card.title + content.plain_text(), quote=False)) + 128 <= 1024
    assert fmt.utf16_length(card.title + content.plain_text()) < 1024
    assert 'S03' in card.title and '2027' in card.title
    assert {link.label.split(':', 1)[0] for link in content.links} == {'豆瓣', 'TMDB', 'IMDb', 'Bangumi'}
    with pytest.raises(ValueError):
        NotificationLink('bad', 'https://example.com:99999/')


def test_telegram_host_default_link_is_the_only_plugin_details_entry(rich, plugin, monkeypatch):
    plugin_link = 'https://mp.test/#/plugins?tab=installed&id=DoubanCenter'
    monkeypatch.setattr(adapter, 'detail_link', lambda _plugin: plugin_link)

    def host_post_message(**payload):
        if payload.get('link') is None:
            payload['text'] += f'\n查看详情：{plugin_link}'
        plugin.messages.append(payload)

    monkeypatch.setattr(plugin, 'post_message', host_post_message)
    send_notice(plugin)
    payload = plugin.messages[-1]
    assert 'link' not in payload
    assert all('/#/plugins' not in item.url for item in payload['rich_content'].links)
    assert payload['text'].count(plugin_link) == 1
    assert 'https://www.themoviedb.org/tv/42' in payload['text']

    legacy_body = payload['rich_content'].plain_text() + '\n' + plugin_link
    assert legacy_body.count(plugin_link) == 1


def test_legacy_host_keeps_explicit_plugin_link_without_card_duplicate(rich, plugin, monkeypatch):
    plugin_link = 'https://mp.test/#/plugins?tab=installed&id=DoubanCenter'
    monkeypatch.setattr(fmt, 'ContentType', None)
    monkeypatch.setattr(adapter, 'detail_link', lambda _plugin: plugin_link)
    send_notice(plugin)
    payload = plugin.messages[-1]
    assert payload['link'] == plugin_link
    assert plugin_link not in payload['text']
    assert 'https://www.themoviedb.org/tv/42' in payload['text']


def test_send_pending_keeps_legacy_link_during_rich_capability_downgrade(rich, plugin, monkeypatch):
    plugin_link = 'https://mp.test/#/plugins?tab=installed&id=DoubanCenter'
    monkeypatch.setattr(fmt, 'ContentType', None)
    monkeypatch.setattr(adapter, 'detail_link', lambda _plugin: plugin_link)
    send_notice(plugin)
    assert plugin.messages[-1]['link'] == plugin_link


def test_pending_card_build_error_skips_bad_item_and_sends_later_item(rich, plugin, monkeypatch):
    create_observation(plugin, unique='dc2_coming:bad-card')
    create_observation(plugin, unique='dc2_coming:good-card')
    original_builder = notices.build_observation_card_for_item
    built = []

    def build(plugin_arg, item, **kwargs):
        built.append(item['unique'])
        if len(built) == 1:
            raise ValueError('invalid card field')
        return original_builder(plugin_arg, item, **kwargs)

    monkeypatch.setattr(notices, 'build_observation_card_for_item', build)
    notices._send_pending(plugin, RANK)
    assert len(built) == 2
    assert built[0] != built[1]
    assert len(plugin.messages) == 1


def test_cards_escape_only_at_edit_boundary_and_remain_frozen(rich):
    card = fmt.build_observation_action_card(
        title='<作品>&😀 | [文字](https://example.test)', season=0, rank_name='<榜单>&',
        media_type='tv', status='已订阅', message='', authorized=True, completed=True,
    )
    assert '<作品>&😀' in card.content().plain_text() and '第 0 季' in card.plain_text()
    rendered = card.telegram_edit_source()
    assert '&lt;作品&gt;&amp;😀' in rendered and '&lt;榜单&gt;&amp;' in rendered
    assert '<作品>' not in rendered and '&amp;lt;' not in rendered
    assert r'\|' in rendered and r'\[文字\]' in rendered
    with pytest.raises(FrozenInstanceError):
        card.title = '修改'


@pytest.mark.parametrize('authorized,busy', [(False, False), (False, True), (True, True)])
def test_action_builder_omits_private_summary_without_permission(rich, authorized, busy):
    card = fmt.build_observation_action_card(
        status='处理中', message='请稍后', title='私有作品', rank_name='私有榜单', season=2,
        authorized=authorized, busy=busy,
    )
    assert '私有' not in repr(card.rich_payload()) + card.telegram_edit_source()
    assert 'title' not in card.variables and 'rank_name' not in card.variables


@pytest.mark.parametrize('rich_host', [False, True])
def test_post_card_preserves_routes_and_plain_text_fallback(rich, monkeypatch, rich_host):
    if not rich_host:
        monkeypatch.setattr(fmt, 'ContentType', None)
    target = SimpleNamespace(post_message=Mock())
    card = fmt.build_wish_sync_card(message='<故障>&', time='固定时间')
    route = {'source': 'source-1', 'channel': NotificationChannel.Telegram, 'userid': '123456',
             'targets': {'telegram_userid': '123456'}, 'buttons': [[{'text': '操作'}]], 'link': 'https://mp.test/'}
    adapter.post_card(target, mtype=MessageType.Subscribe, card=card, **route)
    payload = target.post_message.call_args.kwargs
    assert all(payload[key] == value for key, value in route.items())
    if rich_host:
        assert_rich(payload, 'wish_sync')
    else:
        assert payload == {'mtype': MessageType.Subscribe, **route, 'title': '豆瓣中心·想看同步',
                           'text': '同步结果：失败\n同步时间：固定时间\n<故障>&', 'parse_mode': 'plain'}


def test_all_five_business_notifications_reach_rich_host(rich, plugin, monkeypatch):
    plugin._notification_type = 'Subscribe'
    send_notice(plugin)
    entry = plugin.messages[0]
    assert_rich(entry, 'observation_entry')
    assert entry['title'] == '⏳ 同名剧集 (2026) S02｜豆瓣中心·订阅待定'
    assert '类型：剧集' in entry['text'] and '季号：S02' in entry['text'] and '待定期：3 天' in entry['text']
    assert entry['rich_content'].blocks == []
    assert entry['source'] == ROUTE['name'] and entry['userid'] == '123456'
    assert [(item.label, item.url) for item in entry['rich_content'].links] == [
        ('TMDB:42', 'https://www.themoviedb.org/tv/42'),
    ]
    assert 'link' not in entry
    edit_calls = []

    def fail_edit(name, **payload):
        edit_calls.append(name)
        return False

    monkeypatch.setattr(plugin.chain, 'run_module', fail_edit)
    assert actions.handle_callback(plugin, callback(plugin, 'r'))
    assert edit_calls == ['edit_message'] and plugin.deletes == []
    assert_rich(plugin.messages[-1], 'observation_action')
    assert '状态：已移出' in plugin.messages[-1]['text']
    assert not plugin.messages[-1]['rich_content'].blocks
    plugin._folio_notify = plugin._wish_notify = True
    plugin._folio_cookie = 'dbcl2=private-value; ck=private-ck'
    for success, media_type, watch_status, type_label in (
        (True, 'MOV', 'collect', '电影'), (True, 'TV', 'do', '剧集'), (False, 'TV', 'collect', '剧集'),
    ):
        folio_account._send_folio_notification(plugin, success, title='示例作品', media_type=media_type,
                                              watch_status=watch_status)
        assert_rich(plugin.messages[-1], 'folio_sync')
        payload = plugin.messages[-1]
        assert payload['template_vars']['status'] == ('success' if success else 'failed')
        assert payload['title'] == '豆瓣中心·观影同步'
        fields = {item.label: item.value for item in payload['rich_content'].fields}
        assert fields['类型'] == type_label
        if success:
            assert fields['观影状态'] == ('看过' if watch_status == 'collect' else '在看')
            assert not payload['rich_content'].blocks
        else:
            assert '观影状态' not in fields and fields['目标状态'] == '看过'
            assert '待同步记录' in payload['rich_content'].blocks[0].text
    folio_account._send_wish_notification(plugin, '想看同步故障')
    assert_rich(plugin.messages[-1], 'wish_sync')
    plugin._folio_notify = plugin._wish_notify = plugin._notify = False
    from app.plugins.doubancenter.adapter import douban_account

    monkeypatch.setattr(douban_account.DoubanApi, '_request_utils', staticmethod(
        lambda **_kwargs: SimpleNamespace(get_res=lambda _url: None)))
    assert not folio_account._create_douban_api(plugin).ck
    assert_rich(plugin.messages[-1], 'account_alert')
    assert plugin.messages[-1]['title'] == '豆瓣中心·账号告警'
    assert '告警原因：CK 请求失败' in plugin.messages[-1]['text']
    assert 'private-value' not in repr(plugin.messages) and 'private-ck' not in repr(plugin.messages)


def test_observation_entry_card_matches_host_subscribe_style_with_douban_link_and_cover(rich):
    card = fmt.build_observation_entry_card(
        title='明日乐园', year='2026', media_type='tv', category='剧集/国产剧', season=0,
        vote_average=8.2, networks=[{'name': 'Tencent Video'}, {'name': 'Netflix'}],
        genres=[{'name': '悬疑'}, {'name': '奇幻'}], actors=['演员甲', '演员乙', '演员丙'],
        overview='<b>第一行</b>\n第二行简介内容。',
        image='https://image.tmdb.org/t/p/original/cover.jpg',
        source_link='https://www.douban.com/doubanapp/dispatch/movie/36449422',
        tmdb_id='294484', imdb_id='TT37626996', rank_name='实时热门', days=2, deadline='2026-12-26 20:45',
    )
    assert card.title == '⏳ 明日乐园 (2026) S00｜豆瓣中心·订阅待定'
    assert card.image == 'https://image.tmdb.org/t/p/original/cover.jpg'
    content = card.content()
    assert [(f.label, f.value, f.full_width) for f in content.fields] == [
        ('类型', '剧集 · 国产剧', False), ('季号', 'S00', False),
        ('评分', '⭐ 8.2/10', False), ('平台', '腾讯视频 · 网飞', False),
        ('榜单', '实时热门', False), ('待定期', '2 天', False), ('到期', '2026-12-26 20:45', False),
        ('题材', '悬疑 · 奇幻', True), ('参演', '演员甲 / 演员乙 / 演员丙', True),
    ]
    assert '集数' not in {f.label for f in content.fields}
    assert [(l.label, l.url) for l in content.links] == [
        ('豆瓣:36449422', 'https://movie.douban.com/subject/36449422/'),
        ('TMDB:294484', 'https://www.themoviedb.org/tv/294484'),
        ('IMDb:tt37626996', 'https://www.imdb.com/title/tt37626996/'),
    ]
    assert len(content.blocks) == 1
    assert content.blocks[0].title == '📖 剧情简介'
    assert content.blocks[0].text == '第一行 第二行简介内容。'
    assert content.blocks[0].collapsed is True
    assert card.variables['douban_url'] == 'https://movie.douban.com/subject/36449422/'

    # 剧集未指定季号时卡片默认展示 S01，但底层 variables['season'] 仍忠实保留 None；电影不展示季号。
    default_tv = fmt.build_observation_entry_card(
        title='明日乐园', year='2026', media_type='tv', rank_name='实时热门', days=2, deadline='2026-12-26 20:45',
    )
    assert default_tv.title == '⏳ 明日乐园 (2026)｜豆瓣中心·订阅待定'
    assert dict((f.label, f.value) for f in default_tv.content().fields)['季号'] == 'S01'
    assert default_tv.variables['season'] is None and default_tv.variables['season_fmt'] == 'S01'

    # 豆瓣防盗链图床不得直接作为 Telegram 远程拉图封面。
    douban_cover = fmt.build_observation_entry_card(
        title='测试片', media_type='movie', rank_name='电影口碑', days=2, deadline='2026-12-26 20:45',
        image='https://img9.doubanio.com/view/photo/m_ratio_poster/public/p1.webp',
    )
    assert douban_cover.image == ''
    assert '季号' not in {f.label for f in douban_cover.content().fields}


@pytest.mark.parametrize(('source_link', 'expected_label'), [
    ('https://douban.com/item/without-id', '豆瓣'),
    ('https://www.douban.com/item/without-id', '豆瓣'),
    ('https://movie.douban.com/item/without-id', '豆瓣'),
    ('https://douban.com.attacker.example/item/without-id', '条目详情'),
    ('https://www.douban.com.attacker.example/item/without-id', '条目详情'),
])
def test_observation_source_link_only_trusts_douban_host_suffix(source_link, expected_label):
    links = fmt._observation_links(media_type='movie', source_link=source_link)
    assert links == ((expected_label, source_link),)


def test_observation_notice_supplements_tmdb_cover_and_douban_overview(rich, plugin):
    item = create_observation(plugin, season=None, unique='dc2_rank:https://www.douban.com/doubanapp/dispatch/movie/36449422')
    row = plugin.data['coming_history'][0]
    row.update(
        title='明日乐园', year='2026', media_source='themoviedb', media_id='294484',
        douban_id='36449422', link='https://www.douban.com/doubanapp/dispatch/movie/36449422',
    )
    calls = []

    def recognize_media(*, media_source=None, media_id=None, **_kwargs):
        calls.append((getattr(media_source, 'value', media_source), media_id))
        if media_id == '294484':
            return SimpleNamespace(
                tmdb_id=294484, imdb_id='tt37626996', category='剧集/国产剧', vote_average=0.0,
                number_of_episodes=1, backdrop_path='https://image.tmdb.org/t/p/original/bg.jpg',
                poster_path='https://image.tmdb.org/t/p/original/poster.jpg',
                networks=[{'name': 'Tencent Video'}], genres=[{'name': 'Sci-Fi & Fantasy'}],
                actors=[{'name': '钟楚曦'}, {'name': '尹昉'}], overview='',
            )
        if media_id == '36449422':
            return SimpleNamespace(
                douban_id='36449422', vote_average=7.9,
                backdrop_path='https://img3.doubanio.com/view/photo/l/public/p2938502237.webp',
                genres=[{'name': '悬疑'}, {'name': '奇幻'}],
                actors=[{'name': '钟楚曦'}, {'name': '尹昉'}],
                overview='在过分炎热的糟糕夏天，极端高温在全球爆发。',
            )
        return None

    plugin.chain.recognize_media = recognize_media
    notices.send_pending(plugin, RANK)
    assert ('themoviedb', '294484') in calls and ('douban', '36449422') in calls
    sent = plugin.messages[0]
    assert_rich(sent, 'observation_entry')
    assert sent['image'] == 'https://image.tmdb.org/t/p/original/bg.jpg'
    fields = {f.label: f.value for f in sent['rich_content'].fields}
    assert fields['类型'] == '剧集 · 国产剧'
    assert fields['季号'] == 'S01'
    assert '集数' not in fields
    assert fields['平台'] == '腾讯视频'
    assert fields['评分'] == '⭐ 7.9/10'
    assert fields['题材'] == '悬疑 · 奇幻'
    assert sent['rich_content'].links[0].label == '豆瓣:36449422'
    assert sent['rich_content'].links[0].url == 'https://movie.douban.com/subject/36449422/'
    assert sent['rich_content'].blocks[0].collapsed is True
    assert '极端高温' in sent['rich_content'].blocks[0].text

    # 外部补查故障时须安静降级，仍正常发出带豆瓣跳转链接的待定卡片。
    stored = plugin.data['coming_history'][0]
    stored['observation_notice']['state'] = 'pending'
    stored['observation_notice']['attempted'] = []
    plugin.chain.recognize_media = lambda **_kwargs: (_ for _ in ()).throw(RuntimeError('upstream down'))
    notices.send_pending(plugin, RANK)
    assert len(plugin.messages) == 2
    assert plugin.messages[-1]['rich_content'].links[0].url == 'https://movie.douban.com/subject/36449422/'
    del item


def test_new_host_routing_claim_order_ttl_and_no_duplicate_telegram(rich, plugin, monkeypatch):
    monkeypatch.setattr(adapter, 'destinations', lambda _mtype: [ROUTE, {'id': 'web', 'name': 'web', 'type': 'webpush'}])
    create_observation(plugin)
    original = plugin.post_message

    def check_claim(**payload):
        notice = plugin.data['coming_history'][0]['observation_notice']
        assert f"{ROUTE['id']}:{ROUTE['name']}" in notice['attempted']
        original(**payload)

    monkeypatch.setattr(plugin, 'post_message', check_claim)
    notices.send_pending(plugin, RANK)
    notices.send_pending(plugin, RANK)
    assert len(plugin.messages) == 2
    assert 'buttons' not in plugin.messages[1] and 'userid' not in plugin.messages[1]
    create_observation(plugin, unique='expired')
    plugin.data['coming_history'][1]['observation_notice']['created_at'] -= notices.NOTICE_TTL
    notices.send_pending(plugin, RANK)
    assert plugin.data['coming_history'][1]['observation_notice']['state'] == 'expired'
    assert len(plugin.messages) == 2


def test_terminal_action_edits_table_and_removes_buttons(rich, plugin, monkeypatch):
    item = create_observation(plugin)
    row = plugin.data['coming_history'][0]
    row.update(title='<作品>&😀', rank_name='<榜单>&')
    rank = {**RANK, 'name': '<榜单>&'}
    notices.send_pending(plugin, rank)
    event = callback(plugin)
    session = session_for(plugin, event)
    assert session['title'] == '<作品>&😀' and session['season'] == item['season']
    monkeypatch.setattr(actions, '_execute', lambda *_args: {'success': True, 'message': '完成 <OK>&'})
    assert actions.handle_callback(plugin, event)
    assert plugin.deletes == []
    edit = plugin.edits[-1]
    assert edit['parse_mode'] == 'plain' and edit['buttons'] is None
    assert edit['metadata']['telegram_wait_for_edit_interval'] is True
    assert edit['source'] == ROUTE['name'] and edit['message_id'] == 99 and edit['chat_id'] == '-1005678'
    rich_source = edit['metadata']['telegram_rich_message']
    assert rich_source.startswith('### 豆瓣中心·待定回执\n')
    assert '| 状态 | **已订阅** | 待定榜单 | **&lt;榜单&gt;&amp;** |' in rich_source
    assert '&lt;作品&gt;&amp;😀' in rich_source and '<作品>' not in rich_source
    assert '完成' not in rich_source and '结果说明' not in edit['text']
    assert len(plugin.messages) == 1


@pytest.mark.parametrize('failure', ['false', 'exception', 'missing'])
@pytest.mark.parametrize('retry_buttons', [False, True])
def test_edit_failure_posts_only_noninteractive_rich_receipt(rich, plugin, monkeypatch, failure, retry_buttons):
    send_notice(plugin)
    event = callback(plugin)
    calls = []

    def fail(name, **payload):
        calls.append((name, payload))
        if failure == 'exception':
            raise RuntimeError('Cookie: private-value')
        return False

    monkeypatch.setattr(plugin.chain, 'run_module', fail if failure != 'missing' else None)
    monkeypatch.setattr(actions, '_execute', lambda *_args: {'success': not retry_buttons, 'message': '处理结果'})
    assert actions.handle_callback(plugin, event)
    assert plugin.deletes == []
    assert len(plugin.messages) == 2
    reply = plugin.messages[-1]
    assert_rich(reply, 'observation_action')
    assert reply['buttons'] is None
    assert reply['targets'] == {'telegram_userid': '123456'}
    if calls:
        assert all(name == 'edit_message' for name, _payload in calls)
        assert bool(calls[0][1]['buttons']) is retry_buttons
        assert calls[0][1]['parse_mode'] == 'plain'
        assert 'telegram_rich_message' in calls[0][1]['metadata']
    assert 'private-value' not in repr(reply)
    assert len(plugin.data[actions.SESSIONS_KEY]) == 1


@pytest.mark.parametrize('changed', ['expired', 'season', 'identity', 'cycle', 'disabled', 'actor', 'source_id'])
def test_rich_stale_or_unauthorized_callbacks_never_expose_summary(rich, plugin, monkeypatch, changed):
    send_notice(plugin)
    event = callback(plugin)
    session = session_for(plugin, event)
    session.update(title='私有作品', rank_name='私有榜单')
    row = plugin.data['coming_history'][0]
    if changed == 'expired':
        session['expires_at'] = 0
    elif changed == 'season':
        row['season'] = 4
    elif changed == 'identity':
        row['media_id'] = '99'
    elif changed == 'cycle':
        row['observation_notice']['cycle'] = 'changed'
    elif changed == 'disabled':
        plugin._enabled = False
    elif changed == 'actor':
        monkeypatch.setattr(adapter, 'telegram_userid', lambda: '987')
    else:
        monkeypatch.setattr(adapter, 'destinations', lambda _mtype: [{**ROUTE, 'id': 'changed'}])
    before = copy.deepcopy(plugin.data)
    monkeypatch.setattr(actions, '_execute', lambda *_args: pytest.fail('失效通知不得执行业务'))
    actions.handle_callback(plugin, event)
    assert before == plugin.data
    assert plugin.deletes == []
    assert '私有' not in repr(plugin.edits) + repr(plugin.messages[1:])
    if changed in ('actor', 'source_id'):
        assert plugin.edits == [] and len(plugin.messages) == 1
    else:
        assert plugin.edits[-1]['buttons'] is None


def test_rich_busy_reply_preserves_original_card_and_hides_summary(rich, plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    session_for(plugin, event).update(title='私有作品', rank_name='私有榜单')
    before = copy.deepcopy(plugin.data)
    entered, release = threading.Event(), threading.Event()

    def hold():
        with plugin._rank_lock:
            entered.set()
            assert release.wait(3)

    monkeypatch.setattr(actions, '_execute', lambda *_args: pytest.fail('忙碌时不得执行业务'))
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(hold)
        try:
            assert entered.wait(3)
            assert actions.handle_callback(plugin, event)
        finally:
            release.set()
        future.result(timeout=3)
    assert plugin.data == before and plugin.edits == [] and plugin.deletes == []
    assert_rich(plugin.messages[-1], 'observation_action')
    assert plugin.messages[-1]['buttons'] is None
    assert '私有' not in repr(plugin.messages[-1])


def test_rich_uncertain_exception_is_not_retried_and_hides_exception(rich, plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin)
    attempts = []

    def uncertain(*_args):
        attempts.append(1)
        raise RuntimeError('Cookie: sensitive-value')

    monkeypatch.setattr(actions, '_execute', uncertain)
    assert actions.handle_callback(plugin, event)
    assert actions.handle_callback(plugin, event)
    assert attempts == [1] and session_for(plugin, event)['state'] == 'uncertain'
    assert all(edit['buttons'] is None for edit in plugin.edits)
    assert plugin.deletes == []
    assert 'sensitive-value' not in repr(plugin.edits)


def test_action_result_hides_cookie_values_in_html_and_fallback(rich, plugin, monkeypatch):
    plugin._folio_cookie = 'dbcl2=private-value; custom="private-custom"'
    send_notice(plugin)
    event = callback(plugin)
    monkeypatch.setattr(actions, '_execute', lambda *_args: {
        'success': False, 'message': 'private-value private-custom <完成>&; ck=another-secret',
    })

    def failed_edit(name, **payload):
        assert name == 'edit_message'
        plugin.edits.append(payload)
        return False

    monkeypatch.setattr(plugin.chain, 'run_module', failed_edit)
    assert actions.handle_callback(plugin, event)
    assert plugin.deletes == []
    assert_rich(plugin.messages[-1], 'observation_action')
    output = repr(plugin.edits) + repr(plugin.messages[1:])
    for secret in ('private-value', 'private-custom', 'another-secret'):
        assert secret not in output
    assert '&lt;完成&gt;&amp;' in plugin.edits[-1]['metadata']['telegram_rich_message']


def test_lifecycle_stop_during_edit_prevents_fallback_after_restart(rich, plugin, monkeypatch):
    send_notice(plugin)
    event = callback(plugin, 'r')

    def stop(*_args, **_kwargs):
        lifecycle.start(plugin)
        return False

    monkeypatch.setattr(plugin.chain, 'run_module', stop)
    actions.handle_callback(plugin, event)
    assert plugin.deletes == []
    assert len(plugin.messages) == 1
    assert session_for(plugin, event)['state'] == 'done'


@pytest.mark.parametrize('rich_host', [False, True])
def test_account_privacy_throttle_and_failure_retry(rich, monkeypatch, rich_host):
    if not rich_host:
        monkeypatch.setattr(fmt, 'ContentType', None)
    attempts, logs = [], []

    def post(**payload):
        attempts.append(payload)
        if len(attempts) == 1:
            raise RuntimeError('Cookie: log-secret')

    target = SimpleNamespace(_folio_cookie='dbcl2=raw-secret; ck=other-secret', plugin_name='豆瓣中心',
                             _notify=False, _folio_notify=False, _wish_notify=False, post_message=post)
    monkeypatch.setattr(folio_account, 'logger', SimpleNamespace(error=logs.append))
    message = 'raw-secret other-secret dbcl2=unknown-secret; ck=unknown-ck\nCookie: whole-secret'
    for _ in range(3):
        folio_account._send_failure_notification(target, '豆瓣 CK 请求失败', message, 'cookie_invalid')
    assert len(attempts) == 2
    assert attempts[0]['title'] == '豆瓣中心·账号告警'
    assert target._wish_notification_last_times['cookie_invalid'] > 0
    for secret in ('raw-secret', 'other-secret', 'unknown-secret', 'unknown-ck', 'whole-secret', 'log-secret'):
        assert secret not in repr(attempts) + repr(logs)
    target._wish_notification_last_times['cookie_invalid'] -= 6 * 60 * 60 + 1
    folio_account._send_failure_notification(target, '豆瓣 CK 请求失败', message, 'cookie_invalid')
    assert len(attempts) == 3
    folio_account._send_folio_notification(target, True, title='关闭通知', media_type='movie', watch_status='collect')
    folio_account._send_wish_notification(target, '关闭通知')
    assert len(attempts) == 3


@pytest.mark.parametrize('rich_host', [False, True])
def test_explicit_delivery_rejection_does_not_consume_throttle(rich, monkeypatch, rich_host):
    if not rich_host:
        monkeypatch.setattr(fmt, 'ContentType', None)
    target = SimpleNamespace(post_message=Mock(side_effect=[False, None]), plugin_name='豆瓣中心')
    folio_account._send_failure_notification(target, '豆瓣 CK 请求失败', '请检查登录状态', 'cookie_invalid')
    assert not getattr(target, '_wish_notification_last_times', {})
    folio_account._send_failure_notification(target, '豆瓣 CK 请求失败', '请检查登录状态', 'cookie_invalid')
    assert target.post_message.call_count == 2
    assert target._wish_notification_last_times['cookie_invalid'] > 0


def test_new_model_and_adapter_obey_layer_boundaries():
    root = Path(fmt.__file__).parents[1]
    for relative in ('model/notification.py', 'model/notification_types.py', 'adapter/notification.py'):
        tree = ast.parse((root / relative).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node)
                assert doc and any('\u4e00' <= char <= '\u9fff' for char in doc)
            if isinstance(node, ast.ImportFrom):
                assert not any(part in ('service', 'controller') for part in (node.module or '').split('.'))
                if relative.startswith('model/'):
                    assert not any(part in ('adapter', 'storage') for part in (node.module or '').split('.'))
            if relative.startswith('model/') and isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id not in ('open', 'get_config', 'get_data', 'save_data')
                if isinstance(node.func, ast.Attribute):
                    assert node.func.attr not in ('read_text', 'write_text', 'read_bytes', 'write_bytes',
                                                  'stat', 'resolve', 'is_file', 'is_dir', 'is_symlink')
