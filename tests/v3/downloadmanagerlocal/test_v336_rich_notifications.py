"""新版 SDK 独立替身与真实旧宿主回归，禁止真实通知。"""

import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal import DownloadManagerLocal
from app.plugins.downloadmanagerlocal.service import (
    auto_delete,
    notification_types,
    reseed,
    reseed_notification,
    speed_actions,
    sync_delete,
    transfer,
    upload_limiter,
)
from app.plugins.downloadmanagerlocal.service import (
    notification_format as fmt,
)
from app.schemas.message import Message, MessageResponse
from app.schemas.types import MessageType, NotificationChannel
from app.sdk.services import ServiceConfigHelper

from .test_speed_alert_recovery import REF, confirm_event
from .test_speed_alert_recovery import rig as speed_rig

rig = speed_rig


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
class NotificationContent:
    title: str = None
    fields: list = field(default_factory=list)
    blocks: list = field(default_factory=list)
    links: list = field(default_factory=list)
    footer: str = None

    def plain_text(self):
        lines = [f'{item.label}：{item.value}' for item in self.fields]
        lines.extend((item.title or '') + chr(10) + (item.text or '') for item in self.blocks)
        return chr(10).join([*lines, self.footer or ''])


@dataclass
class PluginNotificationSample:
    title: str
    text: str = None
    content: NotificationContent = None
    variables: dict = field(default_factory=dict)


@dataclass
class PluginNotificationType:
    type: str
    name: str
    description: str = None
    sample: PluginNotificationSample = None

    def __post_init__(self):
        assert re.fullmatch('[a-z][a-z0-9_]{0,31}', self.type)
        assert self.name


@pytest.fixture
def rich(monkeypatch):
    sdk = ModuleType('app.sdk.notification')
    sdk.ContentType = SimpleNamespace(PluginMessage='pluginMessage')
    for name in ('NotificationField', 'NotificationBlock', 'NotificationContent',
                 'PluginNotificationSample', 'PluginNotificationType'):
        setattr(sdk, name, globals()[name])
    sdk.NotificationLink = SimpleNamespace
    monkeypatch.setitem(sys.modules, 'app.sdk.notification', sdk)
    spec = importlib.util.spec_from_file_location('rich_sdk_probe', Path(fmt.__file__))
    probe = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, probe)
    spec.loader.exec_module(probe)
    for name in vars(sdk):
        if not name.startswith('_'):
            monkeypatch.setattr(fmt, name, getattr(sdk, name))
    monkeypatch.setattr(fmt.time, 'sleep', lambda _: None)

    class RichMessage(Message):
        rich_content: object = None
        ctype: object = None
        plugin_notice: object = None

    monkeypatch.setattr('app.schemas.message.Message', RichMessage)
    monkeypatch.setattr('app.schemas.message.PluginNoticeRef', SimpleNamespace, raising=False)
    assert probe.supports_rich_plugin_notice()
    return sdk


def assert_rich(payload, notice_type):
    assert payload['mtype'] == MessageType.Plugin
    assert payload['notice_type'] == notice_type
    assert isinstance(payload['rich_content'], NotificationContent)
    assert payload['text'] == payload['rich_content'].plain_text()
    assert payload['rich_content'].footer is None
    assert '来源：下载中心' not in payload['text']
    assert not any(tag in payload['text'] for tag in ('<b>', '<h3>', '<table', '<blockquote', '<footer>'))
    assert payload['template_vars'] == fmt.sanitize_template_vars(payload['template_vars'])
    json.dumps(payload['template_vars'], allow_nan=False)


def test_old_host_has_no_declarations_or_new_parameters(monkeypatch):
    for name in ('ContentType', 'NotificationContent', 'PluginNotificationType'):
        monkeypatch.setattr(fmt, name, None)
    assert not fmt.supports_rich_plugin_notice()
    assert DownloadManagerLocal.get_notification_types(object()) == []
    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', list)
    calls = []
    fmt.send_card(SimpleNamespace(post_message=lambda **kw: calls.append(kw)),
                  fmt.Card('结果', ('完成',), notice_type='transfer'))
    assert len(calls) == 1
    assert not {'rich_content', 'notice_type', 'template_vars'} & calls[0].keys()


def test_declarations_are_pure_static_complete_and_independent(rich, monkeypatch):
    def no_io(*args, **kwargs):
        pytest.fail('声明不得访问运行态或 I/O')

    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', no_io)
    monkeypatch.setattr('builtins.open', no_io)
    monkeypatch.setattr(Path, 'open', no_io)
    for name in ('get_config', 'get_data', 'service_info'):
        monkeypatch.setattr(DownloadManagerLocal, name, no_io)
    items = DownloadManagerLocal.get_notification_types(object())
    assert {item.type for item in items} == {'transfer', 'reseed', 'auto_delete', 'sync_delete', 'upload_limit', 'speed_monitor'}
    for item in items:
        assert isinstance(item, PluginNotificationType)
        assert re.fullmatch('[a-z][a-z0-9_]{0,31}', item.type)
        assert item.sample.title and item.sample.text and item.sample.content and item.sample.variables
        assert item.sample.text == item.sample.content.plain_text()
        assert item.sample.variables == fmt.sanitize_template_vars(item.sample.variables)
        json.dumps(item.sample.variables, allow_nan=False)
    items[0].sample.variables['success'] = -1
    assert notification_types.build_notification_types()[0].sample.variables['success'] == 3
    reseed_sample = next(item.sample for item in items if item.type == 'reseed')
    assert reseed_sample.variables['pending'] == 0
    assert reseed_sample.variables['cause_counts'] == {'success': 2, 'already_present': 5}
    reseed_sample.variables['cause_counts']['success'] = -1
    fresh = next(item.sample for item in notification_types.build_notification_types() if item.type == 'reseed')
    assert fresh.variables['cause_counts'] == {'success': 2, 'already_present': 5}


def test_sanitizer_rejects_invalid_types_reserved_keys_cycles_and_depth():
    class FakeInt(int):
        pass

    cycle = []
    cycle.append(cycle)
    good = {'nullable': None, 'flag': True, 'number': 4, 'finite': 0.5, 'text': '原文<&>',
            'nested': [{'level': [None, {'value': 2}]}]}
    bad = {**dict.fromkeys(fmt.RESERVED_TEMPLATE_NAMES, 'reserved'), '_private': 1, 'a-b': 1,
           'for': 1, 'badfloat': float('nan'), 'inf': float('inf'), 'object': object(),
           'subclass': FakeInt(3), 'tuple': (1,), 'key_type': {1: 'bad'}, 'cycle': cycle,
           'deep': [[[[[1]]]]], 123: 'bad'}
    assert fmt.sanitize_template_vars({**good, **bad}) == good
    assert fmt.sanitize_template_vars([]) == {}


def test_jinja_literals_and_globals_cannot_shadow_host_template_names():
    reserved = ['self', 'range', 'dict', 'lipsum', 'cycler', 'joiner', 'namespace', 'true', 'false', 'none']
    assert fmt.sanitize_template_vars(dict.fromkeys(reserved, 'x')) == {}


@pytest.mark.parametrize('key', ['pluginMessage', 'pluginMessage:DownloadManagerLocal'])
def test_custom_template_uses_sdk_once_instead_of_unrendered_direct_send(rig, rich, key):
    rig.plugin.systemconfig = SimpleNamespace(get=lambda _: {key: {'title': '自定义'}})
    rig.plugin.plugin_source_id = 'DownloadManagerLocal'
    rig.scan(21)
    rig.chain.send_direct_message.assert_not_called()
    telegram = [item for item in rig.posts if item.get('source') == 'bot']
    assert len(telegram) == 1
    assert_rich(telegram[0], 'speed_monitor')
    assert telegram[0]['private_delivery'] and telegram[0]['buttons']
    assert telegram[0]['channel'] == NotificationChannel.Telegram and telegram[0]['userid'] == '7'


def test_private_speed_alert_attaches_buttons_to_confirmed_message(rig, rich):
    """宿主私聊发送会清空原消息定位，挂按钮必须走回执绑定的编辑。"""
    def send(message):
        assert message.private_delivery and message.channel == NotificationChannel.Telegram
        assert (message.source, message.userid) == ('bot', '7')
        assert not message.buttons
        return MessageResponse(**REF, success=True)

    def edit(message, **context):
        assert context == {'_strict_delivery': True}
        assert not message.private_delivery and not message.save_history
        assert (message.source, message.original_chat_id, message.original_message_id) == ('bot', '12', 34)
        assert [button['text'] for button in message.buttons[0]] == ['关闭', '删除种子及全部数据']
        return True

    rig.chain.send_direct_message.side_effect = send
    rig.chain.post_message.side_effect = edit
    rig.scan(21)
    assert rig.alert()['status'] == 'notified' and rig.alert()['telegram_messages'] == [REF]
    assert rig.chain.send_direct_message.call_count == rig.chain.post_message.call_count == 1
    rig.chain.run_module.assert_not_called()


@pytest.mark.parametrize(('response', 'confirmed'), [(None, False), (True, True), (False, False)])
def test_editor_requires_explicit_acknowledgement(rig, rich, response, confirmed):
    rig.chain.post_message.return_value = response
    payload = fmt.Card('提醒', ('内容',), notice_type='speed_monitor').rich_payload()
    assert fmt.edit_rich_telegram(rig.plugin, REF, payload, [[{'text': '关闭'}]]) is confirmed
    rig.chain.send_direct_message.assert_not_called()
    assert not rig.posts


def test_custom_template_edit_forwards_source_and_variables(rig, rich):
    rig.plugin.systemconfig = SimpleNamespace(get=lambda _: {'pluginMessage': {'text': '自定义'}})
    rig.plugin.plugin_source_id = 'DownloadManagerLocal'
    rig.chain.post_message.return_value = True
    payload = fmt.Card('提醒', ('内容',), notice_type='speed_monitor', variables={'status': 'pending'}).rich_payload()
    assert fmt.edit_rich_telegram(rig.plugin, REF, payload, [[{'text': '关闭'}]])
    edit = rig.chain.post_message.call_args
    assert edit.kwargs['_plugin_template_vars'] == {'status': 'pending'}
    assert edit.args[0].plugin_notice.plugin_id == 'DownloadManagerLocal'
    assert edit.args[0].original_message_id == REF['message_id']
    assert edit.args[0].ctype == 'pluginMessage'


@pytest.mark.parametrize('notice_type', ['transfer', 'reseed', 'auto_delete', 'sync_delete', 'upload_limit', 'speed_monitor'])
def test_one_way_notices_use_one_host_call_without_enumerating_routes(rich, monkeypatch, notice_type):
    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', lambda: pytest.fail('常规通知禁止枚举'))
    sample = next(item.sample for item in notification_types.build_notification_types() if item.type == notice_type)
    calls = []
    plugin = SimpleNamespace(post_message=lambda **kw: calls.append(kw))
    fmt.send_card(plugin, fmt.Card(sample.title, (), notice_type=notice_type,
                                  fields=(('状态', '完成', False),), variables=sample.variables))
    assert len(calls) == 1
    assert_rich(calls[0], notice_type)


def test_notice_titles_and_status_are_shared_by_samples_and_delivery(rich):
    names = {'transfer': '转移做种', 'reseed': '辅种记录', 'auto_delete': '自动删除',
             'sync_delete': '同步删除', 'speed_monitor': '速度监控', 'upload_limit': '上传限速'}
    for definition in notification_types.build_notification_types():
        sample = definition.sample
        assert sample.title == sample.content.title == '下载中心·' + names[definition.type]
        assert definition.name == names[definition.type]
        assert sample.content.fields[0].label == '处理状态'
        assert all(item.value.strip() for item in sample.content.fields)
    original = {'counts': {'failed': 2}}
    card = fmt.Card('旧版标题', (), notice_type='upload_limit', variables={**original, 'status': 'recovered'},
                    fields=(('下载器', '  ', False), ('连续失败', 0, False)))
    payload = card.rich_payload()
    original['counts']['failed'] = 3
    assert payload['template_vars']['counts']['failed'] == 2
    assert payload['title'] == payload['rich_content'].title == '下载中心·上传限速'
    assert [(f.label, f.value) for f in payload['rich_content'].fields] == [('处理状态', '已恢复'), ('连续失败', '0')]


def test_run_notification_counts_saved_rows_once_and_distinguishes_resume_from_retry(rich):
    task = {'task_id': 'round', 'mode': 'auto', 'status': 'partial', 'preview': False, 'scanned': 300,
            'matched': 799, 'added': 50, 'failed': 0, 'skipped': 0, 'pending': 0, 'scan_pending': True,
            'submission_count': 50, 'addition_limit': 50}
    calls = []
    plugin = SimpleNamespace(get_data=lambda key: task if key == 'reseed_task' else {}, save_data=Mock(),
                             _reseed_cancel=Event(), post_message=lambda **kw: calls.append(kw))
    run = reseed.ReseedRun(plugin, task)
    for _ in range(99):
        run.record('skipped', '本轮上限', reason_code='limit')
    run.record('failed', '暂不可用', retry_state='scheduled')
    run.record('failed', '需更新凭据', retry_state='configuration')
    run.flush()
    run.record('skipped', '资源已失效', retry_state='stopped')
    run.flush()
    reseed._notify_task(plugin, task, run)
    assert len(calls) == 1
    payload = calls[0]
    assert_rich(payload, 'reseed')
    assert payload['title'] == '下载中心·辅种记录'
    values = {item.label: item.value for item in payload['rich_content'].fields}
    assert values['扫描任务'] == '300 个源任务' and values['站点候选'] == '799 条'
    assert values['添加成功'] == '50 条' and values['添加失败'] == '2 条'
    assert values['下轮扫描'] == '本轮名额已满，下轮继续扫描'
    assert values['后续处理'] == '等待重试 1 条 · 等待配置更新 1 条 · 已停止重试 1 条'
    assert payload['template_vars']['retry_counts'] == {'scheduled': 1, 'configuration': 1, 'stopped': 1}
    assert payload['rich_content'].blocks[-1].collapsed


def test_rich_pending_status_and_sync_delete_confirmed_counts(rich):
    calls = []
    reseed_notification.notify_reseed_result(SimpleNamespace(post_message=lambda **kw: calls.append(kw)),
        status='completed', added=0, failed=0, skipped=0, pending=2, source='Pieces')
    assert calls[0]['template_vars']['status'] == 'partial'
    assert calls[0]['rich_content'].fields[0].value == '部分完成'
    card = sync_delete._result_card({'state': 'failed', 'event': {'name': '影片'}, 'error': '文件被引用',
                                    'download_records_done': ['one'],
                                    'plan': {'cloud_files': [{'status': 'absent', 'path': '/example'}]}})
    payload = card.rich_payload()
    assert payload['template_vars']['records_marked'] == 1 and payload['template_vars']['cloud_deleted'] == 0
    assert '下载记录标记：1' in payload['text'] and '网盘原已不存在 1' in payload['text']
    assert any(not b.collapsed and '文件被引用' in b.text for b in payload['rich_content'].blocks)
    assert any(b.collapsed and '/example' in b.text for b in payload['rich_content'].blocks)


def test_actual_result_modules_use_structured_fields_and_keep_silence(rich):
    calls = []
    plugin = SimpleNamespace(post_message=lambda **kw: calls.append(kw))
    auto_delete.send_notification(plugin, SimpleNamespace(reviewed=1, paused=0, removed=0),
                                  [{'name': '任务', 'state': 'review', 'error': '需核对', 'rule_name': '规则'}])
    assert_rich(calls.pop(), 'auto_delete')
    reseed_notification.notify_reseed_result(plugin, status='completed', added=2, failed=0, skipped=1, source='IYUU', scanned=8)
    assert_rich(calls.pop(), 'reseed')
    reseed_notification.notify_reseed_result(plugin, status='completed', added=0, failed=0, skipped=9, source='IYUU')
    assert calls == []
    fmt.send_card(plugin, sync_delete._result_card({'state': 'completed', 'event': {'name': '电影'}, 'plan': {}}))
    assert_rich(calls.pop(), 'sync_delete')


def test_upload_direct_rich_reference_and_recovery(rich, monkeypatch):
    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', lambda: [
        SimpleNamespace(name=name, type=kind, enabled=True, switchs=['插件'])
        for name, kind in [('bot', 'telegram'), ('other', 'wechat')]])
    plugin = SimpleNamespace(post_message=Mock(), chain=Mock(), save_data=Mock())
    plugin.chain.send_direct_message.return_value = MessageResponse(**REF, success=True)
    plugin.chain.delete_message.return_value = True
    state = {}
    for now in range(upload_limiter.UPLOAD_LIMIT_FAILURE_NOTIFY_THRESHOLD):
        upload_limiter._record_downloader_failure(plugin, state, 'QB', '连接超时', now)
    message = plugin.chain.send_direct_message.call_args.args[0]
    assert message.rich_content and message.text == message.rich_content.plain_text()
    assert message.mtype == MessageType.Plugin and not message.save_history
    assert state['failures']['QB']['tg_refs'] == [REF]
    posts = [call.kwargs for call in plugin.post_message.call_args_list]
    assert [item.get('source') for item in posts] == ['other', None]
    assert posts[-1]['channel'] == NotificationChannel.Web
    for item in posts:
        assert_rich(item, 'upload_limit')
    plugin.post_message.reset_mock()
    upload_limiter._clear_downloader_failure(plugin, state, 'QB')
    plugin.chain.delete_message.assert_called_once_with(**REF, channel=NotificationChannel.Telegram)
    assert plugin.post_message.call_count == 1
    assert_rich(plugin.post_message.call_args.kwargs, 'upload_limit')
    assert plugin.post_message.call_args.kwargs['template_vars']['status'] == 'recovered'


@pytest.mark.parametrize('terminal', ['recovered', 'completed'])
@pytest.mark.parametrize('expired', [False, True])
def test_speed_rich_buttons_confirmation_and_terminal_retraction(rig, rich, terminal, expired):
    rig.chain.post_message.return_value = None
    rig.scan(21)
    assert rig.alert()['telegram_messages'] == [REF]
    message = rig.chain.send_direct_message.call_args.args[0]
    assert message.rich_content and not message.buttons and message.text == message.rich_content.plain_text()
    assert {'任务体积', '允许时限', '有效时长'} <= {item.label for item in message.rich_content.fields}
    edit = rig.chain.post_message.call_args
    assert edit.kwargs == {'_strict_delivery': True}
    message = edit.args[0]
    assert message.rich_content and message.buttons and message.original_message_id == 34
    assert message.original_chat_id == '12' and not message.save_history
    assert_rich(rig.posts[0], 'speed_monitor')
    assert [post.get('source') for post in rig.posts] == ['other', None]
    speed_actions.process_speed_message_action(rig.plugin, confirm_event(rig), now=22)
    message = rig.chain.post_message.call_args.args[0]
    assert message.rich_content and message.buttons[0][0]['text'] == '确认删除全部数据'
    assert message.title == message.rich_content.title == '下载中心·速度监控'
    assert message.rich_content.fields[0].value == '待确认删除'
    assert any(not block.collapsed and '不可恢复' in block.text for block in message.rich_content.blocks)
    assert str(message.original_message_id) == '34'
    rig.posts.clear()
    rig.chain.post_message.reset_mock()
    rig.chain.run_module.reset_mock()
    if expired:
        rig.chain.delete_message.side_effect = RuntimeError('48h expired')
    if terminal == 'completed':
        rig.scan(200000, downloaded=1000, state='uploading')
    else:
        rig.plugin._speed_monitor_manual_speed_bps = {'QB': 10.0}
        rig.scan(31, dlspeed=15, downloaded=400)
    assert rig.alert()['status'] == terminal
    rig.chain.delete_message.assert_called_once()
    rig.chain.post_message.assert_not_called()
    if expired:
        call = rig.chain.run_module.call_args
        assert call.args == ('edit_message',)
        assert call.kwargs['buttons'] is None and call.kwargs['parse_mode'] == 'HTML'
        assert call.kwargs['metadata'] == {'telegram_wait_for_edit_interval': True}
    if terminal == 'completed':
        assert rig.posts == []
    else:
        assert len(rig.posts) == 1
        assert_rich(rig.posts[0], 'speed_monitor')
        assert rig.posts[0]['template_vars']['status'] == 'recovered'


@pytest.mark.parametrize('buttons', [None, [[{'text': '确认', 'callback_data': 'confirm'}]]])
def test_action_editor_falls_back_in_place_and_never_posts_terminal(rich, buttons):
    chain = Mock()
    chain.post_message.side_effect = RuntimeError('rich edit failed')
    chain.run_module.return_value = True
    plugin = SimpleNamespace(chain=chain, post_message=Mock())
    speed_actions._post_action_card(plugin, {'source': 'bot', 'original_chat_id': 12, 'original_message_id': 34},
                                    title='确认', text='操作状态', buttons=buttons, telegram_userid='7')
    plugin.post_message.assert_not_called()
    assert chain.post_message.call_count == int(bool(buttons))
    assert chain.run_module.call_args.kwargs['message_id'] == 34
    assert chain.run_module.call_args.kwargs['buttons'] == buttons


def test_actual_transfer_result_is_rich(rich, monkeypatch, tmp_path):
    calls = []
    plugin = SimpleNamespace(_event=Event(), _notify=True, _fromtorrentpath=str(tmp_path),
                             _retry_failed_renames=lambda _: None, post_message=lambda **kw: calls.append(kw))
    source = SimpleNamespace(name='QB', type='qbittorrent', instance=object())
    target = SimpleNamespace(name='TR', instance=object())
    rows = [{'hash': 'abc', 'torrent': {'name': '电影'}}]
    monkeypatch.setattr(transfer, 'validate_config', lambda _: True)
    monkeypatch.setattr(transfer, 'select_candidates', lambda *a, **kw: rows)
    monkeypatch.setattr(transfer, 'record_transfer_success', lambda *a, **kw: None)
    monkeypatch.setattr(transfer, '_execute_transfer_item', lambda *a: (1, '', 0, 0, False))
    transfer._transfer_snapshot.__wrapped__(plugin, rows, source, target, '手动', 0)
    assert len(calls) == 1
    assert_rich(calls[0], 'transfer')
    assert calls[0]['template_vars']['success'] == 1


@pytest.mark.parametrize('state', ['skipped', 'retry_wait'])
def test_sync_delete_silent_states_on_new_host(rich, monkeypatch, state):
    plugin = SimpleNamespace(_sync_delete_notify=True, post_message=Mock(), get_data=lambda *a: {})
    runtime = sync_delete.DeleteRuntime(plugin, retry_delays=(), settle_delay=0)
    job = {'id': 'job', 'event': {}, 'plan': {}}
    monkeypatch.setattr(runtime.store, 'get', lambda _: job)
    monkeypatch.setattr(runtime, 'save', lambda _: None)
    monkeypatch.setattr(runtime, 'execute', lambda current: current.update(state=state))
    get = runtime.queue.get

    def next_job(*args, **kwargs):
        if runtime.queue.unfinished_tasks == 0:
            runtime.stop.set()
            raise sync_delete.Empty
        return get(*args, **kwargs)

    monkeypatch.setattr(runtime.queue, 'get', next_job)
    runtime.queue.put('job')
    runtime.run()
    plugin.post_message.assert_not_called()


@pytest.mark.parametrize('delete_ok', [True, False])
def test_button_failure_never_resends_and_keeps_live_reference(rich, monkeypatch, delete_ok):
    monkeypatch.setattr(ServiceConfigHelper, 'get_notification_configs', lambda: [
        SimpleNamespace(name='bot', type='telegram', enabled=True, switchs=['插件'])])
    chain = Mock()
    chain.send_direct_message.return_value = MessageResponse(**REF, success=True)
    chain.post_message.side_effect = [RuntimeError('edit failed'), None]
    chain.run_module.return_value = False
    chain.delete_message.return_value = delete_ok
    plugin = SimpleNamespace(chain=chain, post_message=Mock())
    refs = []

    def remember(ref, keep):
        if keep:
            refs.append(ref)
        else:
            refs.remove(ref)

    card = fmt.Card('告警', ('原文',), notice_type='speed_monitor')
    with pytest.raises(fmt.DeliveryError):
        fmt.send_card(plugin, card, buttons=[[{'text': '确认'}]], return_tg_refs=True, on_reference=remember)
    assert chain.send_direct_message.call_count == 1
    assert refs == ([] if delete_ok else [REF])
    assert all(call.kwargs.get('channel') == NotificationChannel.Web for call in plugin.post_message.call_args_list)


@pytest.mark.parametrize('action', ['close', 'cancel', 'confirm', 'failed'])
def test_speed_callback_result_uses_correct_editor(rig, rich, monkeypatch, action):
    rig.chain.post_message.return_value = None
    rig.scan(21)
    if action != 'close':
        speed_actions.process_speed_message_action(rig.plugin, confirm_event(rig), now=22)
    delete = Mock(side_effect=RuntimeError('synthetic rejection') if action == 'failed' else None)
    monkeypatch.setattr(speed_actions, '_current_delete_target', lambda *args: object())
    monkeypatch.setattr(speed_actions, 'delete_torrent_with_files', delete)
    event = confirm_event(rig)
    event['text'] = f"dmsm:{rig.alert()['token']}:{'confirm' if action == 'failed' else action}"
    if action != 'close':
        event['text'] += f".{rig.alert()['confirmation_nonce']}"
    rig.chain.post_message.reset_mock()
    rig.chain.run_module.reset_mock()
    rig.posts.clear()
    assert speed_actions.process_speed_message_action(rig.plugin, event, now=23)
    assert rig.posts == []
    if action in {'close', 'confirm'}:
        rig.chain.post_message.assert_not_called()
        payload = rig.chain.run_module.call_args.kwargs
        assert payload['buttons'] is None and payload['parse_mode'] == 'HTML'
        assert str(payload['message_id']) == '34'
    else:
        message = rig.chain.post_message.call_args.args[0]
        assert message.rich_content and message.buttons and str(message.original_message_id) == '34'
    assert delete.call_count == int(action in {'confirm', 'failed'})
