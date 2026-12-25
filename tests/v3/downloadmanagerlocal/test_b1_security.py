"""管理错误、诊断和归档分页的安全边界回归。"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.controller import handlers
from app.plugins.downloadmanagerlocal.service import archive, diagnostics, rename
from app.plugins.downloadmanagerlocal.utils import sensitive
from fastapi import HTTPException

PRIVATE_ERROR = (
    'connection failed http://192.0.2.42:9091/path?token=fixture-token '
    'Cookie: session=fixture-cookie; passkey=fixture-passkey'
)


def assert_redacted(value):
    text = str(value)
    for private in ('192.0.2.42', 'fixture-token', 'fixture-cookie', 'fixture-passkey'):
        assert private not in text
    assert 'connection failed' in text


@pytest.mark.parametrize('key', ['cookie', 'Cookie', 'session', 'sessionid', 'access_token'])
def test_sensitive_query_keys_are_redacted_without_losing_public_id(key):
    result = sensitive.mask_sensitive_url(f'https://tracker.invalid/download?id=7&{key}=fixture-secret')
    assert 'fixture-secret' not in result
    assert 'id=7' in result
    assert f'{key}=***' in result


def test_downloader_diagnostics_redact_exception_in_response_and_log(monkeypatch):
    log = Mock()
    monkeypatch.setattr(diagnostics.logger, 'warning', log)
    plugin = SimpleNamespace(service_info=Mock(side_effect=RuntimeError(PRIVATE_ERROR)))
    result = diagnostics._service_status(plugin, 'fixture-downloader')
    assert result['available'] is False
    assert_redacted(result['message'])
    assert_redacted(log.call_args)


def test_diagnostics_redact_legacy_rename_failure_without_rewriting_history():
    record = {'hash': 'a' * 40, 'success': False, 'reason': PRIVATE_ERROR, 'time': '2026-12-20'}
    plugin = SimpleNamespace(get_data=lambda _: {'record': record})
    summary = diagnostics._rename_history_stats(plugin)
    assert_redacted(summary['recent_failures'][0]['reason'])
    assert record['reason'] == PRIVATE_ERROR


def test_query_error_redacts_http_detail_and_log(monkeypatch):
    log = Mock()
    monkeypatch.setattr(handlers.logger, 'error', log)
    with pytest.raises(HTTPException) as failure:
        handlers._raise_query_error('读取失败', RuntimeError(PRIVATE_ERROR))
    assert failure.value.status_code == 500
    assert_redacted(failure.value.detail)
    assert_redacted(log.call_args)


def test_rename_exception_redacts_persisted_failure_and_log(monkeypatch):
    log, save = Mock(), Mock()
    monkeypatch.setattr(rename.logger, 'error', log)
    monkeypatch.setattr(rename, 'save_rename_record', save)
    monkeypatch.setattr(rename, 'get_download_history_by_hash', Mock(side_effect=RuntimeError(PRIVATE_ERROR)))
    plugin = SimpleNamespace(_rename_exclude_dirs='', _transfer_stop_generation=0)
    assert rename.rename_torrent(plugin, object(), 'qbittorrent', 'a' * 40, 'Fixture', '/fixture') is False
    assert_redacted(log.call_args)
    assert_redacted(save.call_args.args[-1])


@pytest.mark.parametrize('size,expected', [(10**9, 100), (-1, 1), (0, 15), (23, 23)])
def test_archive_service_bounds_page_size(size, expected):
    records = {str(n): {'archived': True, 'archived_at': f'{n:04}'} for n in range(240)}
    plugin = SimpleNamespace(get_data=lambda _: records)
    result = archive.list_rename_archive(plugin, 1, size)
    assert result['page_size'] == expected
    assert len(result['items']) == expected
    assert result['total'] == 240


def test_archive_handler_bounds_request_before_calling_service():
    query = Mock(return_value={'total': 0, 'page': 1, 'page_size': 100, 'total_pages': 1, 'items': []})
    handlers.api_rename_archive(SimpleNamespace(list_rename_archive=query), -5, 10**9)
    query.assert_called_once_with(1, 100)


def test_retry_rename_exception_redacts_failure_record_and_response():
    plugin = SimpleNamespace(
        _rename_enabled=True,
        _tag_enabled=False,
        _transfer_stop_generation=0,
        record_rename_failure=Mock(),
    )
    service = SimpleNamespace(
        type='qbittorrent',
        instance=SimpleNamespace(get_torrents=Mock(side_effect=RuntimeError(PRIVATE_ERROR))),
    )
    result = rename.retry_rename_by_hash(plugin, service, 'a' * 40)
    assert_redacted(plugin.record_rename_failure.call_args)
    assert_redacted(result['msg'])
