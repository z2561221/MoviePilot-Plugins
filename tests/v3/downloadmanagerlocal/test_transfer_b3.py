"""B3 的延迟代次、独立辅种请求与共用操作锁回归。"""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins import downloadmanagerlocal as plugin_module
from app.plugins.downloadmanagerlocal import DownloadManagerLocal
from app.plugins.downloadmanagerlocal.service import transfer
from app.plugins.downloadmanagerlocal.service.coordination import operation_lock


def test_delayed_entry_preserves_the_generation_captured_by_scheduler(monkeypatch):
    """旧延迟入口不得在重载后自行取得新 generation。"""
    plugin = SimpleNamespace(_event=threading.Event(), _transfer_stop_generation=9)
    execute = Mock()
    monkeypatch.setattr(transfer, "transfer", execute)
    transfer.delayed_transfer(plugin, stop_generation=8)
    execute.assert_not_called()
    transfer.delayed_transfer(plugin, stop_generation=9)
    execute.assert_called_once_with(plugin, trigger_source="事件驱动", stop_generation=9)


def test_original_name_recovery_holds_shared_operation_lock(monkeypatch):
    """恢复原名通过实际插件入口取得转种共用锁。"""
    plugin = object.__new__(DownloadManagerLocal)
    plugin._event = threading.Event()
    plugin._transfer_stop_generation = 0
    lock = operation_lock(plugin)
    observed = []

    def recover(current, torrent_hash):
        """检查下载器写入边界处的锁拥有者。"""
        observed.append((current, torrent_hash, lock._is_owned()))
        return {"code": 0}

    monkeypatch.setattr(plugin_module, "_api_recovery_torrent", recover)
    assert plugin.api_recovery_torrent("a" * 40) == {"code": 0}
    assert observed == [(plugin, "a" * 40, True)]


def test_dedicated_reseed_route_uses_saved_runtime_without_config_put(monkeypatch):
    """专用 POST 仅登记辅种任务，沿用管理员依赖与请求模型。"""
    from app.plugins.downloadmanagerlocal.model.api import EmptyRequest
    from app.plugins.downloadmanagerlocal.service import reseed

    plugin = object.__new__(DownloadManagerLocal)
    plugin.get_config = Mock(side_effect=AssertionError("不能回写整份配置"))
    plugin.update_config = Mock(side_effect=AssertionError("不能回写整份配置"))
    start = Mock(return_value={"status": "queued", "task_id": "mock-task"})
    monkeypatch.setattr(reseed, "start", start)
    routes = [route for route in plugin.get_api() if route["path"] == "/reseed/run"]
    assert len(routes) == 1
    assert routes[0]["methods"] == ["POST"]
    assert routes[0]["dependencies"]
    response = routes[0]["endpoint"](EmptyRequest())
    assert response.success is True
    assert response.data.status == "queued"
    start.assert_called_once_with(plugin)
    plugin.update_config.assert_not_called()


@pytest.mark.parametrize("successful,failed,code", [(2, 0, 0), (1, 1, 2), (0, 2, 1)])
def test_retry_response_success_requires_all_items_successful(monkeypatch, successful, failed, code):
    """部分失败保留数量和明细，但不标成全成功。"""
    service = SimpleNamespace(instance=object())
    plugin = SimpleNamespace(
        _event=threading.Event(), _transfer_stop_generation=0, _todownloader="QB",
        service_info=lambda _name: service,
        _retry_failed_renames=lambda _service: {"success": successful, "failed": failed,
                                              "errors": ["mock failure"] if failed else []},
    )
    monkeypatch.setattr(transfer, "retry_dirty_torrent_names", lambda *_args: {})
    result = transfer.retry_pending_renames(plugin)
    assert result["code"] == code
    assert result["success"] is (code == 0)
    assert result["total"] == successful
    assert result["failed"] == failed
    assert result["errors"] == (["mock failure"] if failed else [])
