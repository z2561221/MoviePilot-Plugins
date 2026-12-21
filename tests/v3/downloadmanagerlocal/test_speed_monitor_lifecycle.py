from __future__ import annotations

import importlib
import os
import sys
import threading
import types
from pathlib import Path
from types import SimpleNamespace

PLUGIN_DIR = Path(
    os.environ.get("DOWNLOADMANAGERLOCAL_PLUGIN_DIR")
    or Path(__file__).resolve().parents[1]
)


def _prepare_imports() -> None:
    """安装不执行插件入口的 downloadmanagerlocal 包壳。"""
    for name in list(sys.modules):
        if name == "downloadmanagerlocal" or name.startswith("downloadmanagerlocal."):
            sys.modules.pop(name)
    package = types.ModuleType("downloadmanagerlocal")
    package.__path__ = [str(PLUGIN_DIR)]
    sys.modules["downloadmanagerlocal"] = package


def _load(module_name: str):
    """加载指定下载中心纯 Python 模块。"""
    _prepare_imports()
    return importlib.import_module(f"downloadmanagerlocal.{module_name}")


def _load_scheduler_events():
    """用最小 SDK 与服务桩隔离加载延迟转种事件模块。"""
    _prepare_imports()
    app_sdk = types.ModuleType("app.sdk")
    app_sdk.__path__ = []
    app_sdk_config = types.ModuleType("app.sdk.config")
    app_sdk_config.settings = SimpleNamespace(TZ="Asia/Shanghai")
    app_sdk_logging = types.ModuleType("app.sdk.logging")
    app_sdk_logging.logger = SimpleNamespace(info=lambda *_args, **_kwargs: None)
    sys.modules.update({
        "app.sdk": app_sdk,
        "app.sdk.config": app_sdk_config,
        "app.sdk.logging": app_sdk_logging,
    })

    dependency_functions = {
        "downloadmanagerlocal.service.site_tag": {
            "cleanup_temporary_tags_for_event": lambda *_args, **_kwargs: {},
        },
        "downloadmanagerlocal.service.speed_monitor": {
            "handle_download_added_event": lambda *_args, **_kwargs: {},
        },
        "downloadmanagerlocal.service.speed_worker": {
            "start_speed_monitor_worker": lambda *_args, **_kwargs: False,
        },
        "downloadmanagerlocal.service.upload_limit_worker": {
            "wake_upload_limit_worker": lambda *_args, **_kwargs: None,
        },
    }
    for module_name, functions in dependency_functions.items():
        module = types.ModuleType(module_name)
        for name, function in functions.items():
            setattr(module, name, function)
        sys.modules[module_name] = module
    return importlib.import_module("downloadmanagerlocal.service.events")


class FakeDownloader:
    """提供可重复轮询结果的下载器替身。"""

    def __init__(self, response):
        """保存预设下载器响应。"""
        self.response = response

    def get_torrents(self, ids=None):
        """返回预设下载器响应。"""
        return self.response


class FakePlugin:
    """提供多下载器监控所需最小插件接口。"""

    _enabled = True
    _transfer_enabled = False
    _fromdownloader = ""
    _todownloader = ""
    _fromtorrentpath = ""
    _iyuu_enabled = False
    _iyuu_token = ""
    _speed_monitor_enabled = True

    def __init__(self, services):
        """保存按名称索引的 fake 下载器服务。"""
        self._iyuu_downloaders = []
        self._speed_monitor_downloaders = ["qb-main", "tr-backup"]
        self.services = services
        self.data = {}
        self._speed_monitor_runtime = None
        self._speed_monitor_interval_seconds = 30
        self._speed_monitor_thread = None
        self._speed_monitor_stop_event = None
        self._speed_monitor_worker_lock = None

    def service_info(self, name):
        """按名称返回 fake 下载器服务。"""
        return self.services.get(name)

    def get_data(self, key):
        """读取内存插件数据。"""
        return self.data.get(key)

    def save_data(self, key, value):
        """保存内存插件数据。"""
        self.data[key] = value


def test_speed_monitor_is_independent_from_transfer_and_iyuu_state():
    """转移与 IYUU 全关闭时速度监控仍能独立启用插件。"""
    config = _load("utils.config")
    plugin = FakePlugin({})

    assert config.is_speed_monitor_active(plugin) is True
    assert config.is_plugin_active(plugin) is True

    plugin._speed_monitor_enabled = False
    assert config.is_speed_monitor_active(plugin) is False
    assert config.is_plugin_active(plugin) is False


def test_speed_monitor_category_exclusion_config_normalizes_keywords():
    """分类排除配置应支持中英文逗号、去重并保持大小写匹配语义。"""
    config = _load("utils.config")

    normalized = config.normalize_speed_monitor_config({
        "speed_monitor_exclude_categories": "  动画,电影，动画, 4K  ",
    })

    assert normalized["speed_monitor_exclude_categories"] == "动画,电影,4K"
    plugin = SimpleNamespace(_speed_monitor_exclude_categories=normalized["speed_monitor_exclude_categories"])
    assert config.is_speed_monitor_category_excluded(plugin, "电影 4K") is True
    assert config.is_speed_monitor_category_excluded(plugin, "纪录片") is False

    plugin._speed_monitor_enabled = True
    plugin._speed_monitor_downloaders = []
    assert config.is_speed_monitor_active(plugin) is False
    assert config.is_plugin_active(plugin) is False


def test_qb_tr_multi_downloader_scan_creates_sessions_from_first_observation():
    """qB/TR 多下载器首次扫描应按实例建会话且不回填历史时长。"""
    monitor = _load("service.speed_monitor")
    services = {
        "qb-main": SimpleNamespace(
            type="qbittorrent",
            instance=FakeDownloader(([{
                "hash": "QB-HASH",
                "name": "QB Task",
                "total_size": 1000,
                "downloaded": 200,
                "added_on": 1,
                "state": "downloading",
                "dlspeed": 10,
            }], None)),
        ),
        "tr-backup": SimpleNamespace(
            type="transmission",
            instance=FakeDownloader(([SimpleNamespace(
                hashString="TR-HASH",
                name="TR Task",
                totalSize=2000,
                downloadedEver=500,
                dateAdded=2,
                status="downloading",
                rateDownload=20,
            )], None)),
        ),
    }
    plugin = FakePlugin(services)

    first = monitor.scan_speed_monitor(plugin, now=500)
    second = monitor.scan_speed_monitor(plugin, now=600)
    runtime = plugin._speed_monitor_runtime

    assert first == {
        "scanned_downloaders": 2,
        "created_sessions": 2,
        "active_sessions": 2,
        "errors": {},
    }
    assert second["created_sessions"] == 0
    assert set(runtime.downloader_locks) == {"qb-main", "tr-backup"}
    assert set(runtime.sessions) == {"qb-main:qb-hash", "tr-backup:tr-hash"}
    qb_session = runtime.sessions["qb-main:qb-hash"]
    tr_session = runtime.sessions["tr-backup:tr-hash"]
    assert qb_session.first_observed_at == 500
    assert qb_session.last_observed_at == 600
    assert qb_session.start_downloaded_bytes == 200
    assert qb_session.start_remaining_bytes == 800
    assert tr_session.first_observed_at == 500
    assert tr_session.start_downloaded_bytes == 500
    assert tr_session.start_remaining_bytes == 1500
    assert not runtime.session_locks  # 无持有者或等待者的会话锁应立即释放。


def test_disabled_monitor_does_not_poll_or_create_runtime():
    """监控关闭时不得轮询下载器或创建运行态。"""
    monitor = _load("service.speed_monitor")
    plugin = FakePlugin({})
    plugin._speed_monitor_enabled = False

    assert monitor.scan_speed_monitor(plugin, now=500) == {
        "scanned_downloaders": 0,
        "created_sessions": 0,
        "active_sessions": 0,
        "errors": {},
    }
    assert plugin._speed_monitor_runtime is None


def test_scheduler_and_lifecycle_use_on_demand_monitor_worker():
    """宿主调度器不得常驻轮询，生命周期只恢复活跃会话 worker。"""
    scheduler_source = (PLUGIN_DIR / "service" / "scheduler.py").read_text(encoding="utf-8")
    lifecycle_source = (PLUGIN_DIR / "service" / "lifecycle.py").read_text(encoding="utf-8")
    events_source = (PLUGIN_DIR / "service" / "events.py").read_text(encoding="utf-8")
    entry_source = (PLUGIN_DIR / "__init__.py").read_text(encoding="utf-8")

    assert '"id": "DownloadSpeedMonitor"' not in scheduler_source
    assert '"name": "下载速度异常监控"' not in scheduler_source
    assert "if is_speed_monitor_active(plugin):" in lifecycle_source
    assert "ensure_speed_monitor_runtime(plugin)" in lifecycle_source
    assert "start_speed_monitor_worker_if_needed(plugin, runtime)" in lifecycle_source
    assert '("速度监控线程", stop_speed_monitor_worker)' in lifecycle_source
    assert lifecycle_source.index('("速度监控线程", stop_speed_monitor_worker)') < lifecycle_source.index(
        '_stop_component(plugin, "速度监控状态", stop_speed_monitor_runtime)'
    )
    assert "def _scan_download_speed(self):" in entry_source
    assert "EventType.DownloadAdded" in entry_source
    assert "def on_download_added(self, event: Event):" in entry_source
    assert "return _handle_download_added_event_impl(self, event)" in entry_source
    assert "cleanup_temporary_tags_for_event(plugin, event)" in events_source
    assert "start_speed_monitor_worker(plugin)" in events_source


class FakeScheduler:
    """记录延迟转种 scheduler 的启动次数。"""

    def __init__(self, timezone=None, running: bool = False):
        """保存时区与初始运行状态。"""
        self.timezone = timezone
        self.running = running
        self.start_count = 0

    def start(self):
        """记录启动并切换为运行状态。"""
        self.start_count += 1
        self.running = True


def test_transfer_event_scheduler_is_created_and_started(monkeypatch):
    """没有 scheduler 时应创建并启动延迟转种调度器。"""
    events = _load_scheduler_events()
    scheduler = FakeScheduler()
    monkeypatch.setattr(events, "BackgroundScheduler", lambda timezone=None: scheduler)
    plugin = SimpleNamespace(_scheduler=None)

    events._ensure_scheduler(plugin)

    assert plugin._scheduler is scheduler
    assert scheduler.start_count == 1


def test_transfer_event_starts_existing_stopped_scheduler():
    """初始化阶段留下的停止 scheduler 必须在收到事件时启动。"""
    events = _load_scheduler_events()
    scheduler = FakeScheduler(running=False)
    plugin = SimpleNamespace(_scheduler=scheduler)

    events._ensure_scheduler(plugin)

    assert plugin._scheduler is scheduler
    assert scheduler.start_count == 1


def test_transfer_event_keeps_existing_running_scheduler():
    """已运行的 scheduler 不应被重复启动或替换。"""
    events = _load_scheduler_events()
    scheduler = FakeScheduler(running=True)
    plugin = SimpleNamespace(_scheduler=scheduler)

    events._ensure_scheduler(plugin)

    assert plugin._scheduler is scheduler
    assert scheduler.start_count == 0


def test_worker_starts_once_and_plugin_stop_signals_and_joins_it():
    """重复启动只能保留一个 worker，停止时必须唤醒并完成 join。"""
    worker = _load("service.speed_worker")
    plugin = FakePlugin({})
    plugin._speed_monitor_interval_seconds = 300
    plugin._scan_download_speed = lambda: {"active_sessions": 1}

    assert worker.start_speed_monitor_worker(plugin) is True
    first_thread = plugin._speed_monitor_thread
    assert first_thread is not None
    assert worker.is_speed_monitor_worker_running(plugin) is True
    assert worker.start_speed_monitor_worker(plugin) is False
    assert plugin._speed_monitor_thread is first_thread

    assert worker.stop_speed_monitor_worker(plugin) is True
    assert first_thread.is_alive() is False
    assert worker.is_speed_monitor_worker_running(plugin) is False


def test_concurrent_worker_starts_create_only_one_thread():
    """并发下载新增触发也只能创建一个速度监控 worker。"""
    worker = _load("service.speed_worker")
    plugin = FakePlugin({})
    plugin._speed_monitor_interval_seconds = 300
    plugin._scan_download_speed = lambda: {"active_sessions": 1}
    barrier = threading.Barrier(8)
    results = []

    def start_after_barrier():
        """等待并发门闩后尝试启动同一插件 worker。"""
        barrier.wait()
        results.append(worker.start_speed_monitor_worker(plugin))

    starters = [threading.Thread(target=start_after_barrier) for _ in range(8)]
    for starter in starters:
        starter.start()
    for starter in starters:
        starter.join(timeout=2)

    assert results.count(True) == 1
    assert results.count(False) == 7
    assert worker.is_speed_monitor_worker_running(plugin) is True
    worker.stop_speed_monitor_worker(plugin)


def test_worker_scans_every_configured_seconds_and_exits_after_last_session():
    """worker 应按秒级间隔扫描，并在最后活跃会话结束后自行退出。"""
    worker = _load("service.speed_worker")
    plugin = FakePlugin({})
    waits = []
    scans = iter(({"active_sessions": 1}, {"active_sessions": 0}))

    class ControlledEvent:
        """记录等待间隔且不阻塞测试线程。"""

        def wait(self, timeout):
            """记录本轮等待秒数并允许继续扫描。"""
            waits.append(timeout)
            return False

        def is_set(self):
            """测试期间不触发外部停止。"""
            return False

        def set(self):
            """兼容停止事件接口。"""
            return

    stop_event = ControlledEvent()
    plugin._speed_monitor_worker_lock = threading.RLock()
    plugin._speed_monitor_stop_event = stop_event
    plugin._speed_monitor_thread = threading.current_thread()
    plugin._scan_download_speed = lambda: next(scans)

    worker._speed_monitor_loop(plugin, stop_event)

    assert waits == [30, 30]
    assert plugin._speed_monitor_thread is None
    assert plugin._speed_monitor_stop_event is None


def test_worker_retries_after_unexpected_scan_exception():
    """单轮扫描异常不得杀死 worker，应在下一间隔继续扫描。"""
    worker = _load("service.speed_worker")
    plugin = FakePlugin({})
    waits = []
    scan_calls = 0

    class ControlledEvent:
        """提供无阻塞等待的停止事件替身。"""

        def wait(self, timeout):
            """记录等待秒数并允许继续扫描。"""
            waits.append(timeout)
            return False

        def is_set(self):
            """测试期间不触发外部停止。"""
            return False

    def scan_once_failed():
        """首轮抛错，第二轮返回无活跃会话。"""
        nonlocal scan_calls
        scan_calls += 1
        if scan_calls == 1:
            raise RuntimeError("temporary failure")
        return {"active_sessions": 0}

    stop_event = ControlledEvent()
    plugin._speed_monitor_worker_lock = threading.RLock()
    plugin._speed_monitor_stop_event = stop_event
    plugin._speed_monitor_thread = threading.current_thread()
    plugin._scan_download_speed = scan_once_failed

    worker._speed_monitor_loop(plugin, stop_event)

    assert scan_calls == 2
    assert waits == [30, 30]


def test_reload_resumes_worker_only_for_persisted_active_sessions():
    """重载时只有持久化活跃会话存在才恢复监控 worker。"""
    worker = _load("service.speed_worker")
    plugin = FakePlugin({})
    plugin._speed_monitor_interval_seconds = 300
    plugin._scan_download_speed = lambda: {"active_sessions": 1}
    idle_runtime = SimpleNamespace(sessions={})

    assert worker.start_speed_monitor_worker_if_needed(plugin, idle_runtime) is False
    assert worker.is_speed_monitor_worker_running(plugin) is False

    active_runtime = SimpleNamespace(
        sessions={"qb-main:abc": SimpleNamespace(status="active")}
    )
    assert worker.start_speed_monitor_worker_if_needed(plugin, active_runtime) is True
    assert worker.is_speed_monitor_worker_running(plugin) is True
    worker.stop_speed_monitor_worker(plugin)


def test_download_added_event_starts_session_before_interval_scan():
    """下载新增事件应立即建会话，短任务不能等下一轮五分钟扫描。"""
    monitor = _load("service.speed_monitor")
    downloader = FakeDownloader(([{
        "hash": "QB-HASH",
        "name": "Short QB Task",
        "total_size": 1000,
        "downloaded": 200,
        "added_on": 1,
        "state": "downloading",
        "dlspeed": 40,
    }], None))
    plugin = FakePlugin({
        "qb-main": SimpleNamespace(type="qbittorrent", instance=downloader),
    })
    plugin._speed_monitor_downloaders = ["qb-main"]
    event = SimpleNamespace(event_data={"hash": "QB-HASH", "downloader": "qb-main"})

    started = monitor.handle_download_added_event(plugin, event, now=500)

    assert started["handled"] is True
    assert started["created_sessions"] == 1
    session = plugin._speed_monitor_runtime.sessions["qb-main:qb-hash"]
    assert session.first_observed_at == 500
    assert session.status == "active"

    downloader.response = ([{
        "hash": "QB-HASH",
        "name": "Short QB Task",
        "total_size": 1000,
        "downloaded": 1000,
        "added_on": 1,
        "state": "uploading",
        "dlspeed": 0,
    }], None)
    monitor.scan_speed_monitor(plugin, now=520)

    assert session.status == "completed"


def test_category_keyword_excludes_scan_sessions_and_closes_existing_session():
    """分类命中排除关键词时不建会话，已存在会话应收束。"""
    monitor = _load("service.speed_monitor")
    downloader = FakeDownloader(([{
        "hash": "QB-HASH",
        "name": "Category Task",
        "category": "电影",
        "total_size": 1000,
        "downloaded": 200,
        "state": "downloading",
        "dlspeed": 40,
    }], None))
    plugin = FakePlugin({
        "qb-main": SimpleNamespace(type="qbittorrent", instance=downloader),
    })
    plugin._speed_monitor_downloaders = ["qb-main"]
    plugin._speed_monitor_exclude_categories = "动画，电影"

    first = monitor.scan_speed_monitor(plugin, now=500)
    assert first["created_sessions"] == 0
    assert plugin._speed_monitor_runtime.sessions == {}

    plugin._speed_monitor_exclude_categories = "动画"
    second = monitor.scan_speed_monitor(plugin, now=520)
    assert second["created_sessions"] == 1
    assert plugin._speed_monitor_runtime.sessions["qb-main:qb-hash"].status == "active"

    plugin._speed_monitor_exclude_categories = "动画，电影"
    third = monitor.scan_speed_monitor(plugin, now=540)
    session = plugin._speed_monitor_runtime.sessions["qb-main:qb-hash"]
    assert third["active_sessions"] == 0
    assert session.status == "category_excluded"


def test_category_keyword_excludes_download_added_event_before_session_creation():
    """下载新增事件命中分类排除关键词时不应立即创建监控会话。"""
    monitor = _load("service.speed_monitor")
    downloader = FakeDownloader(([{
        "hash": "QB-HASH",
        "name": "Category Event Task",
        "category": "动漫",
        "total_size": 1000,
        "downloaded": 200,
        "state": "downloading",
        "dlspeed": 40,
    }], None))
    plugin = FakePlugin({
        "qb-main": SimpleNamespace(type="qbittorrent", instance=downloader),
    })
    plugin._speed_monitor_downloaders = ["qb-main"]
    plugin._speed_monitor_exclude_categories = "动漫"
    event = SimpleNamespace(event_data={"hash": "QB-HASH", "downloader": "qb-main"})

    result = monitor.handle_download_added_event(plugin, event, now=500)

    assert result["handled"] is True
    assert result["created_sessions"] == 0
    assert result["active_sessions"] == 0
