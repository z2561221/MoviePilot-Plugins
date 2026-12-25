"""单次转移只受理已保存配置，下载器和调度器均使用隔离替身。"""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal import DownloadManagerLocal
from app.plugins.downloadmanagerlocal.controller.handlers import TransferStatusResult
from app.plugins.downloadmanagerlocal.service import transfer
from app.plugins.downloadmanagerlocal.service.coordination import operation_lock
from app.sdk import scheduler
from app.sdk.security import verify_token
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def manual(tmp_path, monkeypatch):
    """只绑定内存下载器和 mock 一次性调度，不创建真实后台服务。"""
    plugin = object.__new__(DownloadManagerLocal)
    plugin._enabled = True
    plugin._transfer_enabled = True
    plugin._fromdownloader = "source"
    plugin._todownloader = "target"
    plugin._fromtorrentpath = str(tmp_path)
    plugin._event = threading.Event()
    plugin._transfer_stop_generation = 7
    plugin._transfer_schedule_lock = threading.RLock()
    plugin._transfer_running_generation = None
    source = SimpleNamespace(name="source", type="qbittorrent", instance=Mock())
    target = SimpleNamespace(name="target", type="qbittorrent", instance=Mock())
    source.instance.get_completed_torrents.return_value = []
    plugin.service_info = Mock(side_effect=lambda name: {"source": source, "target": target}.get(name))
    plugin.transfer = Mock()
    plugin.get_config = Mock(side_effect=AssertionError("不得重新保存配置"))
    plugin.update_config = Mock(side_effect=AssertionError("不得保存其他模块草稿"))
    plugin.get_data = Mock(return_value={})
    plugin.systemmessage = Mock()
    jobs = []
    add_job = Mock(side_effect=lambda *args, **kwargs: jobs.append((args, kwargs)) or True)
    remove_job = Mock()
    monkeypatch.setattr(scheduler, "add_plugin_once_job", add_job)
    monkeypatch.setattr(scheduler, "remove_plugin_once_job", remove_job)
    return SimpleNamespace(plugin=plugin, source=source, target=target, jobs=jobs,
                           add_job=add_job, remove_job=remove_job)


def http_client(manual, admin=True):
    """使用实际动态路由和身份依赖验证权限及响应模型。"""
    app = FastAPI()

    def identity():
        """在本地测试中模拟已登录管理员或拒绝认证。"""
        if admin is None:
            raise HTTPException(401, "未登录")
        return SimpleNamespace(super_user=admin)

    app.dependency_overrides[verify_token] = identity
    for route in manual.plugin.get_api():
        if route["path"].startswith("/transfer/"):
            assert route["auth"] == "bear"
            values = {key: value for key, value in route.items() if key != "auth"}
            values["dependencies"] = [*values.get("dependencies", []), Depends(verify_token)]
            app.add_api_route(**values)
    return TestClient(app)


@pytest.mark.parametrize("admin,expected", [(False, 403), (None, 401)])
def test_run_rejects_before_any_service_call(manual, admin, expected):
    """管理授权失败不能触及配置校验、调度或下载器。"""
    with http_client(manual, admin) as client:
        assert client.post("/transfer/run", json={}).status_code == expected
    manual.plugin.service_info.assert_not_called()
    manual.add_job.assert_not_called()
    manual.plugin.transfer.assert_not_called()


def test_status_is_read_only_and_run_has_exact_typed_envelope(manual):
    """普通用户可只读状态，管理员 POST 返回受理而非完成。"""
    with http_client(manual, False) as client:
        response = client.get("/transfer/status")
        assert response.status_code == 200
        before = TransferStatusResult.model_validate(response.json())
        assert before.state == "idle" and before.ready
    with http_client(manual) as client:
        response = client.post("/transfer/run", json={})
        assert response.status_code == 200
        envelope = response.json()
        assert set(envelope) == {"success", "message", "data"}
        assert envelope["success"] is True
        assert "已受理" in envelope["message"] and "完成" not in envelope["message"]
        task = TransferStatusResult.model_validate(envelope["data"])
        assert task.state == "queued" and task.task_id
        assert client.get("/transfer/status").json() == task.model_dump()
    manual.plugin.get_config.assert_not_called()
    manual.plugin.update_config.assert_not_called()
    manual.source.instance.get_completed_torrents.assert_not_called()
    manual.plugin.systemmessage.put.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("_enabled", False), ("_transfer_enabled", False), ("_fromdownloader", ""),
    ("_todownloader", "source"), ("_fromtorrentpath", ""), ("_fromtorrentpath", "missing-directory"),
])
def test_invalid_saved_configuration_is_not_scheduled(manual, field, value):
    """总开关、转移开关、下载器及本地目录缺项均拒绝单次操作。"""
    setattr(manual.plugin, field, value)
    with http_client(manual) as client:
        response = client.post("/transfer/run", json={})
        assert response.status_code == 422
        assert client.get("/transfer/status").json()["ready"] is False
    manual.add_job.assert_not_called()
    manual.plugin.transfer.assert_not_called()


def test_unknown_body_and_missing_downloader_are_rejected(manual):
    """接口不接收草稿配置，不把缺失下载器绑定当作可执行。"""
    with http_client(manual) as client:
        assert client.post("/transfer/run", json={"enabled": True}).status_code == 422
        manual.plugin.service_info.return_value = None
        manual.plugin.service_info.side_effect = None
        assert client.post("/transfer/run", json={}).status_code == 422
    manual.add_job.assert_not_called()


def test_duplicate_queued_and_running_requests_do_not_replace_job(manual):
    """同实例排队和执行中重复点击不能替换既有宿主任务。"""
    task = transfer.submit_transfer_once(manual.plugin)
    with pytest.raises(RuntimeError, match="重复提交"):
        transfer.submit_transfer_once(manual.plugin)

    def running(**kwargs):
        """在原执行器内部核对真实进行中状态和重入门禁。"""
        assert kwargs == {"trigger_source": "手动运行一次", "stop_generation": 7}
        assert transfer.transfer_status(manual.plugin)["state"] == "running"
        with pytest.raises(RuntimeError, match="重复提交"):
            transfer.submit_transfer_once(manual.plugin)

    manual.plugin.transfer.side_effect = running
    manual.plugin._run_transfer_once(task["task_id"], 7)
    status = transfer.transfer_status(manual.plugin)
    assert status["state"] == "idle" and "结果以转移记录为准" in status["message"]
    assert len(manual.jobs) == 1
    args, kwargs = manual.jobs[0]
    assert args[:2] == ("DownloadManagerLocal", "transfer-manual")
    assert args[2].__self__ is manual.plugin
    assert kwargs == {"delay_seconds": 0, "func_kwargs": {"task_id": task["task_id"], "stop_generation": 7}}


@pytest.mark.parametrize("failure", [False, RuntimeError("offline")])
def test_scheduler_failure_is_503_and_retryable(manual, failure):
    """未运行或异常的宿主调度不能虚报受理，且不留下永久 busy。"""
    manual.add_job.side_effect = failure if isinstance(failure, Exception) else None
    manual.add_job.return_value = failure
    with http_client(manual) as client:
        assert client.post("/transfer/run", json={}).status_code == 503
        assert client.get("/transfer/status").json()["state"] == "failed"
    manual.add_job.side_effect = None
    manual.add_job.return_value = True
    assert transfer.submit_transfer_once(manual.plugin)["state"] == "queued"


def test_missing_sdk_fails_closed(manual, monkeypatch):
    """旧宿主缺少取消能力时不自建第二套调度器。"""
    monkeypatch.setattr(scheduler, "remove_plugin_once_job", None)
    with http_client(manual) as client:
        assert client.post("/transfer/run", json={}).status_code == 503
    manual.add_job.assert_not_called()


def test_old_callback_cannot_write_new_task_after_stop(manual):
    """停止和重新初始化后，旧任务编号及代次不能执行或覆盖新任务。"""
    first = transfer.submit_transfer_once(manual.plugin)
    manual.plugin._transfer_stop_generation += 1
    manual.plugin._event.set()
    transfer.stop_transfer_once(manual.plugin)
    manual.remove_job.assert_called_once_with("DownloadManagerLocal", "transfer-manual")
    manual.plugin._event.clear()
    second = transfer.submit_transfer_once(manual.plugin)
    manual.plugin._run_transfer_once(first["task_id"], 7)
    assert transfer.transfer_status(manual.plugin)["task_id"] == second["task_id"]
    assert transfer.transfer_status(manual.plugin)["state"] == "queued"
    manual.plugin.transfer.assert_not_called()
    manual.plugin._run_transfer_once(second["task_id"], 8)
    manual.plugin.transfer.assert_called_once()


def test_running_task_stop_and_exception_release_guard(manual):
    """运行中的停止不伪造瞬时完成，异常结束后仍可重新受理。"""
    task = transfer.submit_transfer_once(manual.plugin)

    def stop_running(**kwargs):
        """模拟执行过程中收到停止，状态保持正在收口。"""
        manual.plugin._transfer_stop_generation += 1
        manual.plugin._event.set()
        transfer.stop_transfer_once(manual.plugin)
        assert transfer.transfer_status(manual.plugin)["state"] == "stopping"

    manual.plugin.transfer.side_effect = stop_running
    manual.plugin._run_transfer_once(task["task_id"], 7)
    assert transfer.transfer_status(manual.plugin)["state"] == "stopped"
    manual.plugin._event.clear()
    task = transfer.submit_transfer_once(manual.plugin)
    manual.plugin.transfer.side_effect = RuntimeError("mock failure")
    with pytest.raises(RuntimeError, match="mock failure"):
        manual.plugin._run_transfer_once(task["task_id"], 8)
    assert transfer.transfer_status(manual.plugin)["state"] == "failed"
    assert transfer.submit_transfer_once(manual.plugin)["state"] == "queued"


def test_existing_executor_keeps_shared_lock_and_protection(manual):
    """单次任务复用原执行器，等待共享锁期间停止后不会扫描下载器。"""
    manual.plugin.transfer = DownloadManagerLocal.transfer.__get__(manual.plugin)
    task = transfer.submit_transfer_once(manual.plugin)
    guard = operation_lock(manual.plugin)
    with guard:
        worker = threading.Thread(target=manual.plugin._run_transfer_once, args=(task["task_id"], 7))
        worker.start()
        manual.plugin._transfer_stop_generation += 1
        manual.plugin._event.set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    manual.source.instance.get_completed_torrents.assert_not_called()
    manual.plugin._event.clear()
    task = transfer.submit_transfer_once(manual.plugin)
    manual.plugin._run_transfer_once(task["task_id"], 8)
    manual.source.instance.get_completed_torrents.assert_called_once()
    assert manual.plugin.get_data.call_count >= 3


def test_legacy_onlyonce_and_periodic_services_remain_unchanged(manual):
    """旧配置一次性能力不被新按钮接管，手动受理也不重建周期服务。"""
    from app.plugins.downloadmanagerlocal.service.lifecycle import (
        _schedule_transfer_once,
    )

    manual.plugin._scheduler = Mock()
    manual.plugin._onlyonce = True
    manual.plugin._transfer_enabled = False
    manual.plugin.update_config = Mock()
    config = {"onlyonce": True, "other_draft": "keep"}
    _schedule_transfer_once(manual.plugin, config)
    assert manual.plugin._onlyonce is False
    manual.plugin._scheduler.add_job.assert_called_once()
    assert config == {"onlyonce": False, "other_draft": "keep"}
    manual.plugin._transfer_enabled = True
    manual.plugin._scheduler.reset_mock()
    transfer.submit_transfer_once(manual.plugin)
    manual.plugin._scheduler.assert_not_called()
    assert manual.plugin._scheduler.method_calls == []
