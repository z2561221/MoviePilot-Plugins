"""下载中心插件生命周期初始化服务。"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from time import monotonic

import pytz
from app.sdk.config import settings
from app.sdk.logging import logger
from apscheduler.schedulers import SchedulerNotRunningError
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.exc import SQLAlchemyError

from ..iyuu_helper import IyuuHelper
from ..storage.rename_history import ensure_index as ensure_rename_history_index
from ..utils.config import (
    is_iyuu_active,
    is_speed_monitor_active,
    is_upload_limit_active,
)
from ..utils.operation_errors import STORAGE_ERRORS
from . import reseed
from .auto_delete import initialize_runtime as initialize_auto_delete
from .auto_delete import stop_runtime as stop_auto_delete
from .config import initialize_runtime_config
from .events import clear_transfer_schedule, restore_transfer_schedule
from .recheck import (
    ensure_seed_recheck_worker,
    load_seed_recheck_queue,
    stop_seed_recheck_worker,
)
from .speed_monitor import ensure_speed_monitor_runtime, stop_speed_monitor_runtime
from .speed_worker import (
    start_speed_monitor_worker_if_needed,
    stop_speed_monitor_worker,
)
from .sync_delete import start_runtime as start_sync_delete
from .sync_delete import stop_runtime as stop_sync_delete
from .tag_completion import recover_tag_completion_task, stop_tag_completion_task
from .transfer import validate_config
from .upload_limit_worker import (
    start_upload_limit_worker,
    stop_upload_limit_worker,
)
from .upload_limiter import load_upload_limit_state, restore_upload_limits


def initialize_plugin(plugin, config: dict | None = None) -> None:
    """初始化插件运行时配置，并按当前配置登记一次性后台任务。"""
    previous = getattr(plugin, '_auto_delete_runtime', None)
    retained_samples = None
    try:
        if (previous is not None and getattr(plugin, '_enabled', False) and previous.settings.enabled
                and not previous.stop.is_set() and previous.run_lock.acquire(blocking=False)):
            try:
                previous.stop.set()
                retained_samples = deepcopy(previous.samples)
            finally:
                previous.run_lock.release()
    finally:
        plugin.stop_service()
    try:
        _initialize_runtime_after_stop(plugin, config, retained_samples)
    except Exception:
        plugin.stop_service()
        raise


def _initialize_runtime_after_stop(plugin, config, retained_samples) -> None:
    """只在旧资源退出后初始化新周期，失败由调用方统一释放新资源。"""
    recover_tag_completion_task(plugin)
    reseed.recover(plugin)
    config = initialize_runtime_config(plugin, config)
    event = getattr(plugin, "_event", None)
    if event is not None:
        event.clear()
    initialize_auto_delete(plugin, config, retained_samples=retained_samples)

    if is_speed_monitor_active(plugin):
        runtime = ensure_speed_monitor_runtime(plugin)
        start_speed_monitor_worker_if_needed(plugin, runtime)

    upload_state = load_upload_limit_state(plugin)
    if is_upload_limit_active(plugin):
        start_upload_limit_worker(plugin)
    elif upload_state.get("management_active") or upload_state.get("downloaders"):
        restore_upload_limits(plugin)

    if plugin._transfer_active or plugin._onlyonce:
        if not validate_config(plugin):
            _disable_invalid_transfer_config(plugin, config)
        else:
            plugin._scheduler = BackgroundScheduler(timezone=settings.TZ)
            restore_transfer_schedule(plugin)
            _schedule_transfer_once(plugin, config)
            _start_scheduler_if_needed(plugin, print_jobs=True)

    token = getattr(plugin, "_iyuu_token", "")
    plugin.iyuu_helper = IyuuHelper(token=token) if token else None
    if is_iyuu_active(plugin):
        if not plugin._scheduler:
            plugin._scheduler = BackgroundScheduler(timezone=settings.TZ)

        _schedule_iyuu_once(plugin, config)
        _start_scheduler_if_needed(plugin)

    if getattr(plugin, "_enabled", False) and load_seed_recheck_queue(plugin):
        ensure_seed_recheck_worker(plugin)
    start_sync_delete(plugin)
    if callable(getattr(plugin, "get_data", None)) and callable(getattr(plugin, "save_data", None)):
        try:
            ensure_rename_history_index(plugin)
        except (OSError, ValueError, TypeError, RuntimeError, SQLAlchemyError) as error:
            logger.warning(f"历史分页索引未就绪，保留原记录读取（{type(error).__name__}）")


def _disable_invalid_transfer_config(plugin, config: dict) -> None:
    """转移配置无效只关闭该能力，保留其它能力及总开关。"""
    plugin._transfer_enabled = False
    plugin._onlyonce = False
    config["transfer_enabled"] = plugin._transfer_enabled
    config["onlyonce"] = plugin._onlyonce
    plugin.update_config(config=config)


def _schedule_transfer_once(plugin, config: dict) -> None:
    """根据 onlyonce 配置登记立即执行一次的转移做种任务。"""
    if not plugin._onlyonce:
        return
    logger.info("转移做种服务启动，立即运行一次")
    plugin._scheduler.add_job(
        plugin.transfer,
        "date",
        run_date=datetime.now(tz=pytz.timezone(settings.TZ)) + timedelta(seconds=3),
        kwargs={"stop_generation": int(getattr(plugin, "_transfer_stop_generation", 0) or 0)},
    )
    plugin._onlyonce = False
    config["onlyonce"] = plugin._onlyonce
    plugin.update_config(config=config)


def _schedule_iyuu_once(plugin, config: dict) -> None:
    """根据 iyuu_onlyonce 配置登记立即执行一次的 IYUU 辅种任务。"""
    if not plugin._iyuu_onlyonce:
        return
    logger.info("IYUU辅种服务启动，立即运行一次")
    plugin._scheduler.add_job(
        plugin.iyuu_auto_seed,
        "date",
        run_date=datetime.now(tz=pytz.timezone(settings.TZ)) + timedelta(seconds=5),
        kwargs={"stop_generation": int(getattr(plugin, "_transfer_stop_generation", 0) or 0)},
    )
    plugin._iyuu_onlyonce = False
    config["iyuu_onlyonce"] = plugin._iyuu_onlyonce
    plugin.update_config(config=config)


def _start_scheduler_if_needed(plugin, print_jobs: bool = False) -> None:
    """在 scheduler 已有任务且尚未运行时启动后台调度器。"""
    if not plugin._scheduler.get_jobs():
        return
    if print_jobs:
        plugin._scheduler.print_jobs()
    if not plugin._scheduler.running:
        plugin._scheduler.start()


def stop_plugin_service(plugin) -> None:
    """发出退出信号并停止后台调度器，旧批次通过代次识别停止。"""
    plugin._transfer_stop_generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) + 1
    deadline = monotonic() + 10.0
    workers = (
        ("同步删除", stop_sync_delete),
        ("做种校验", stop_seed_recheck_worker),
        ("上传限速", stop_upload_limit_worker),
        ("速度监控线程", stop_speed_monitor_worker),
    )
    event = getattr(plugin, "_event", None)
    if event is not None:
        event.set()
    for name, cleanup in workers:
        _stop_component(plugin, name, lambda owner, stop=cleanup: stop(owner, join_timeout=0))
    for name, cleanup in (
        ("标签补全", stop_tag_completion_task),
        ("IYUU 辅种", reseed.stop),
        ("自动删除", stop_auto_delete),
        ("延迟转种", clear_transfer_schedule),
    ):
        _stop_component(plugin, name, cleanup)
    scheduler = getattr(plugin, "_scheduler", None)
    try:
        if scheduler is not None:
            try:
                scheduler.remove_all_jobs()
            finally:
                if scheduler.running:
                    scheduler.shutdown(wait=False)
                if getattr(plugin, "_scheduler", None) is scheduler:
                    plugin._scheduler = None
    except (*STORAGE_ERRORS, SchedulerNotRunningError, AttributeError) as error:
        logger.error(f"停止调度器失败：{type(error).__name__}")
    finally:
        for name, cleanup in workers:
            remaining = max(0.0, deadline - monotonic())
            _stop_component(plugin, name, lambda owner, stop=cleanup, timeout=remaining: stop(owner, join_timeout=timeout))
        _stop_component(plugin, "速度监控状态", stop_speed_monitor_runtime)


def _stop_component(plugin, name, cleanup) -> None:
    """独立尝试各项清理，存储故障不阻断其它后台资源退出。"""
    try:
        cleanup(plugin)
    except (*STORAGE_ERRORS, SchedulerNotRunningError, AttributeError) as error:
        logger.error(f"停止{name}失败：{type(error).__name__}")


__all__ = ("initialize_plugin", "stop_plugin_service")
