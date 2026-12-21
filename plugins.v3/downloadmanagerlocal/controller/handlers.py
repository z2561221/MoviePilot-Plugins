"""下载管理插件 - API 路由实现"""

import re
from datetime import datetime
from typing import Literal, TypeVar

from app import schemas
from app.sdk.logging import logger
from fastapi import HTTPException
from pydantic import BaseModel

from ..adapter.moviepilot import get_downloader_service, list_builtin_sites
from ..model.api import (
    ApiBusinessModel,
    DiagnosticsResult,
    EmptyRequest,
    HashActionResult,
    OverviewResult,
    RenamePageResult,
    ResetBaselineRequest,
    ResetBaselineResult,
    RetryRenamesResult,
    SelectionItem,
    TagCleanupExecuteRequest,
    TagCleanupExecuteResult,
    TagCleanupScanRequest,
    TagCleanupScanResult,
    TagCompletionCancelRequest,
    TagCompletionExecuteRequest,
    TagCompletionResultResponse,
    TagCompletionScanRequest,
    TagCompletionTaskResult,
    UploadLimitDisableResult,
    UploadLimitReallocateResult,
    UploadLimitRulesRequest,
    UploadLimitRulesResult,
    UploadLimitSiteTagsRequest,
    UploadLimitSiteTagsResult,
    UploadLimitStatusResult,
)
from ..model.state import (
    RENAME_RECORDS_KEY,
    RENAME_RETRY_STATE_KEY,
    load_iyuu_stats,
    load_pieces_stats,
    load_transfer_stats,
)
from ..service.archive import serialized_rename_state
from ..service.overview import build_module_overview
from ..service.site_tag import (
    execute_tag_cleanup,
    scan_and_clean_tags,
)
from ..service.speed_baseline import suggest_thresholds
from ..service.speed_decision import resolve_reference_speed
from ..service.speed_monitor import (
    SESSION_ACTIVE,
    load_speed_monitor_runtime_snapshot,
    reset_speed_monitor_baseline,
)
from ..service.tag_completion import (
    cancel_tag_completion_task,
    get_tag_completion_result,
    get_tag_completion_status,
    submit_tag_completion_execute,
    submit_tag_completion_scan,
)
from ..service.transfer import submit_transfer_once, transfer_status
from ..service.upload_limit_worker import stop_upload_limit_worker
from ..service.upload_limiter import (
    get_upload_limit_status,
    persist_upload_limit_site_rules,
    restore_upload_limits,
    run_upload_limit_cycle,
    scan_upload_limit_site_tags,
)
from ..storage.rename_history import page as rename_page
from ..storage.rename_history import save_records
from ..utils.config import is_iyuu_active, is_speed_monitor_active
from ..utils.operation_errors import OPERATION_ERRORS
from ..utils.sensitive import sanitize_error

BusinessModelT = TypeVar("BusinessModelT", bound=ApiBusinessModel)
_TORRENT_HASH_RE = re.compile(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z")


def _normalize_torrent_hash(value: str) -> str:
    """只接受十六进制 BT v1/v2 hash，并统一为小写。"""
    hash_text = str(value or "").strip()
    if not _TORRENT_HASH_RE.fullmatch(hash_text):
        raise HTTPException(status_code=422, detail="hash 必须是 40 或 64 位十六进制字符串")
    return hash_text.lower()


class TransferStatusResult(BaseModel):
    """单次转移任务与当前生效配置的只读投影，不表示成功转移数量。"""

    state: Literal["idle", "queued", "running", "stopping", "stopped", "failed", "disabled", "blocked"]
    task_id: str
    plugin_enabled: bool
    transfer_enabled: bool
    ready: bool
    message: str


def api_transfer_status(plugin) -> TransferStatusResult:
    """读取本实例转移状态，不扫描或操作真实下载器。"""
    return TransferStatusResult.model_validate(transfer_status(plugin))


def api_transfer_run(plugin, payload: EmptyRequest) -> schemas.Response[TransferStatusResult]:
    """管理权限由路由依赖核验；受理单次任务但不保存任何配置。"""
    try:
        status = TransferStatusResult.model_validate(submit_transfer_once(plugin))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return schemas.Response[TransferStatusResult](success=True, message=status.message, data=status)


def _request_dict(payload: BaseModel | dict | None) -> dict:
    """把具体 Pydantic 请求模型转换为领域服务使用的普通字典。"""
    if isinstance(payload, BaseModel):
        return payload.model_dump()
    return dict(payload) if isinstance(payload, dict) else {}


def _operation_response(
    payload: dict,
    model_type: type[BusinessModelT],
) -> schemas.Response[BusinessModelT]:
    """把旧版 code 结果转换为单层 MoviePilot V3 业务响应。"""
    data = model_type.model_validate(payload)
    code = int(getattr(data, "code", 0) or 0)
    message = str(getattr(data, "msg", "") or "")
    return schemas.Response[model_type](
        success=code == 0,
        message=message,
        data=data,
    )


def _raise_query_error(summary: str, error: Exception) -> None:
    """把查询端点异常转换为明确的 HTTP 500。"""
    message = sanitize_error(error)
    logger.error(f"{summary}: {message}")
    raise HTTPException(status_code=500, detail=message) from None


def _scan_result(result: dict, *success_fields: str) -> dict:
    """保留已生效结果，将每台下载器错误规范为结构化记录。"""
    payload = dict(result)
    payload["errors"] = [
        {"downloader": str(error.get("downloader") or ""),
         "message": sanitize_error(error.get("message") or "未知错误")}
        if isinstance(error, dict) else {"downloader": "", "message": sanitize_error(error)}
        for error in result.get("errors") or []
    ]
    if payload["errors"]:
        if any(payload.get(key) for key in success_fields):
            payload["code"] = 2
            payload["msg"] = "部分下载器失败，已保留成功结果"
        else:
            payload["code"] = 1
            payload["msg"] = "所选下载器均未能完成扫描"
    return payload


def _speed_monitor_overview(plugin):
    """根据持久化运行态生成速度监控总览。"""
    runtime = load_speed_monitor_runtime_snapshot(plugin)
    mode = str(getattr(plugin, "_speed_monitor_mode", "auto") or "auto")
    selected = list(getattr(plugin, "_speed_monitor_downloaders", []) or [])
    manual_speeds = getattr(plugin, "_speed_monitor_manual_speed_bps", {}) or {}
    floor_speeds = getattr(plugin, "_speed_monitor_floor_speed_bps", {}) or {}
    baselines = []
    for downloader_id in selected:
        baseline = runtime.baselines.get(downloader_id, {})
        reference_speed, reference_source = resolve_reference_speed(
            mode=mode,
            downloader_id=downloader_id,
            baseline=baseline,
            manual_speeds=manual_speeds,
            floor_speeds=floor_speeds,
        )
        baselines.append({
            "downloader_id": downloader_id,
            "status": str(baseline.get("status") or "provisional"),
            "sample_count": int(baseline.get("sample_count") or 0),
            "min_samples": int(
                baseline.get("min_samples")
                or getattr(plugin, "_speed_monitor_min_samples", 5)
                or 5
            ),
            "provisional_speed_bps": float(
                baseline.get("provisional_speed_bps") or 0
            ),
            "trusted_speed_bps": float(baseline.get("trusted_speed_bps") or 0),
            "floor_speed_bps": float(floor_speeds.get(downloader_id) or 0),
            "reference_speed_bps": float(reference_speed or 0),
            "reference_source": reference_source,
            "relative_only": bool(baseline.get("relative_only", not bool(
                floor_speeds.get(downloader_id)
            ))),
            "threshold_suggestion": suggest_thresholds(
                baseline.get("samples") or [],
                trusted_speed_bps=baseline.get("trusted_speed_bps") or 0,
                min_samples=baseline.get("min_samples")
                or getattr(plugin, "_speed_monitor_min_samples", 5)
                or 5,
            ),
        })

    alert_counts = {"pending": 0, "notified": 0, "confirming": 0}
    dispositions = []
    for alert in runtime.alerts.values():
        if not isinstance(alert, dict):
            continue
        status = str(alert.get("status") or "")
        if status in alert_counts:
            alert_counts[status] += 1
        if alert.get("last_action") or alert.get("handled_at"):
            timestamp = max(
                float(alert.get("handled_at") or 0),
                float(alert.get("updated_at") or 0),
                float(alert.get("notified_at") or 0),
            )
            dispositions.append((timestamp, alert))
    last_disposition = None
    if dispositions:
        timestamp, alert = max(dispositions, key=lambda item: item[0])
        deletion_result = alert.get("deletion_result") or {}
        last_disposition = {
            "downloader_id": str(alert.get("downloader_id") or ""),
            "torrent_hash": str(alert.get("torrent_hash") or ""),
            "name": str(alert.get("name") or ""),
            "status": str(alert.get("status") or ""),
            "action": str(alert.get("last_action") or alert.get("status") or ""),
            "success": deletion_result.get("success"),
            "error": str(deletion_result.get("error") or ""),
            "updated_at": timestamp,
        }

    state_error = str(runtime.state_error or getattr(
        plugin, "_speed_monitor_state_error", ""
    ) or "")
    active_sessions = sum(
        session.status == SESSION_ACTIVE for session in runtime.sessions.values()
    )
    configured = bool(is_speed_monitor_active(plugin) and not state_error)
    active = bool(configured and active_sessions > 0)
    if state_error:
        service_status = "error"
    elif not configured:
        service_status = "disabled"
    elif active:
        service_status = "running"
    else:
        service_status = "idle"
    return {
        "enabled": bool(getattr(plugin, "_speed_monitor_enabled", False)),
        "active": active,
        "service_status": service_status,
        "state_error": state_error,
        "mode": mode,
        "selected_downloaders": selected,
        "active_sessions": active_sessions,
        "pending_alerts": sum(alert_counts.values()),
        "alert_counts": alert_counts,
        "baselines": baselines,
        "last_disposition": last_disposition,
    }


def api_retry_renames(plugin):
    """手动触发失败历史和脏名称种子的批量补刮。"""
    try:
        return _operation_response(plugin._retry_pending_renames(), RetryRenamesResult)
    except OPERATION_ERRORS as e:
        logger.error(f"一键补刀失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"补刀失败: {sanitize_error(e)}", "history": 0, "dirty": 0, "total": 0},
            RetryRenamesResult,
        )


def api_retry_rename(plugin, hash: str = ""):
    """对指定种子 hash 手动重试重命名和站点标签。"""
    hash = _normalize_torrent_hash(hash)
    try:
        return _operation_response(plugin._retry_rename(hash), HashActionResult)
    except OPERATION_ERRORS as e:
        logger.error(f"单条补刀失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"补刀失败: {sanitize_error(e)}", "hash": hash or ""},
            HashActionResult,
        )


def api_diagnostics(plugin):
    """返回详情页使用的只读诊断摘要。"""
    try:
        return DiagnosticsResult.model_validate(plugin._diagnostics())
    except OPERATION_ERRORS as e:
        _raise_query_error("诊断信息生成失败", e)


def api_overview(plugin):
    """返回详情页总览数据。"""
    try:
        diagnostics = plugin._diagnostics()
        archive = diagnostics.get("rename_archive") if isinstance(diagnostics, dict) else None
        if not isinstance(archive, dict):
            archive = plugin.rename_archive_stats()
        upload_limit = get_upload_limit_status(plugin)
        transfer_stats = load_transfer_stats(plugin)
        iyuu_stats = load_iyuu_stats(plugin)
        pieces_stats = load_pieces_stats(plugin)
        pieces_configured = bool((getattr(plugin, "_pieces_site_keys", "") or "").strip())
        rename_history = diagnostics.get("rename_history", {}) if isinstance(diagnostics, dict) else {}
        payload = {
            "code": 0,
            "plugin": diagnostics.get("plugin", {}) if isinstance(diagnostics, dict) else {},
            "config": diagnostics.get("config", {}) if isinstance(diagnostics, dict) else {},
            "downloaders": diagnostics.get("downloaders", {}) if isinstance(diagnostics, dict) else {},
            "rename_history": rename_history,
            "archive": archive,
            "speed_monitor": _speed_monitor_overview(plugin),
            "upload_limit": upload_limit,
            "cards": {
                "upload_limit": {
                    "enabled": bool(getattr(plugin, "_upload_limit_enabled", False)),
                    "active": bool(upload_limit.get("active")),
                    "managed": int(upload_limit.get("managed_torrents") or 0),
                    "grace": int(upload_limit.get("grace_torrents") or 0),
                },
                "transfer": {
                    "enabled": bool(getattr(plugin, "_transfer_enabled", False)),
                    "active": bool(getattr(plugin, "_transfer_active", False)),
                    "fallback_enabled": bool(getattr(plugin, "_transfer_fallback_enabled", False)),
                    "success_total": int(transfer_stats["success_total"]),
                    "fallback_success": int(transfer_stats["fallback_success"]),
                    "today_success": int(transfer_stats["today_success"]),
                    "today_fallback": int(transfer_stats["today_fallback"]),
                },
                "iyuu": {
                    "enabled": bool(getattr(plugin, "_iyuu_enabled", False)),
                    "success": int(getattr(plugin, "_iyuu_success", 0) or 0),
                    "fail": int(getattr(plugin, "_iyuu_fail", 0) or 0),
                    "cached": int(getattr(plugin, "_iyuu_cached", 0) or 0),
                    "success_total": int(iyuu_stats["success_total"]),
                    "fail_total": int(iyuu_stats["fail_total"]),
                    "today_success": int(iyuu_stats["today_success"]),
                    "today_fail": int(iyuu_stats["today_fail"]),
                },
                "pieces": {
                    "configured": pieces_configured,
                    "enabled": pieces_configured and is_iyuu_active(plugin),
                    "today_success": pieces_stats["today_success"],
                    "today_fail": pieces_stats["today_fail"],
                    "success_total": pieces_stats["success_total"],
                },
                "rename": {
                    "enabled": bool(getattr(plugin, "_rename_enabled", False)),
                    "failed": int(rename_history.get("failed", 0) or 0),
                    "dirty": int(rename_history.get("dirty", 0) or 0),
                    "archived": int(archive.get("archived", 0) or 0),
                },
                "seed": {
                    "autostart": bool(getattr(plugin, "_seed_autostart", False)),
                    "skipverify": bool(getattr(plugin, "_seed_skipverify", False)),
                },
            },
        }
        payload["modules"], payload["auto_delete"] = build_module_overview(
            plugin, diagnostics, payload["cards"], payload["speed_monitor"], upload_limit,
        )
        return OverviewResult.model_validate(payload)
    except OPERATION_ERRORS as e:
        _raise_query_error("总览信息生成失败", e)


def api_reset_speed_monitor_baseline(plugin, payload: ResetBaselineRequest):
    """显式重置一个下载器的自动速度基准。"""
    try:
        request = _request_dict(payload)
        result = reset_speed_monitor_baseline(
            plugin, request.get("downloader_id") or ""
        )
        return _operation_response(
            {
                "code": 0 if result.get("success") else 1,
                "msg": "速度基准已重置" if result.get("success") else result.get("error", "重置失败"),
                **result,
            },
            ResetBaselineResult,
        )
    except OPERATION_ERRORS as e:
        logger.error(f"速度基准重置失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"重置失败: {sanitize_error(e)}", "success": False},
            ResetBaselineResult,
        )


def api_upload_limit_status(plugin):
    """返回上传限速配置页状态。"""
    try:
        return UploadLimitStatusResult.model_validate(
            {"code": 0, **get_upload_limit_status(plugin)}
        )
    except OPERATION_ERRORS as e:
        _raise_query_error("上传限速状态读取失败", e)


def api_upload_limit_reallocate(plugin, payload: EmptyRequest | None = None):
    """立即执行一轮上传额度重新分配。"""
    try:
        result = run_upload_limit_cycle(plugin, reason="manual")
        errors = result.get("errors") or []
        applied = bool(result.get("active")) or any(
            not item.get("error") for item in result.get("downloaders") or []
        )
        code = (2 if applied else 1) if errors else int(result.get("code") or 0)
        return _operation_response(
            {**result, "code": code, "msg": "上传额度已重新分配" if code == 0 else "上传额度分配部分失败" if code == 2 else "上传额度分配失败"},
            UploadLimitReallocateResult,
        )
    except OPERATION_ERRORS as e:
        logger.error(f"上传额度重新分配失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"重新分配失败: {sanitize_error(e)}"},
            UploadLimitReallocateResult,
        )


def api_upload_limit_site_tags(plugin, payload: UploadLimitSiteTagsRequest):
    """扫描指定下载器中的站点前缀标签。"""
    try:
        request = _request_dict(payload)
        result = scan_upload_limit_site_tags(
            plugin, request.get("downloaders")
        )
        result = _scan_result(result, "items")
        # 先核对响应，避免模型不匹配时写入规则后又返回通用失败。
        UploadLimitSiteTagsResult.model_validate(result)
        request_rules = request.get("rules")
        rules = dict(
            request_rules
            if isinstance(request_rules, dict)
            else (getattr(plugin, "_upload_limit_site_rules", {}) or {})
        )
        for item in result.get("items") or []:
            name = str(item.get("name") or "").strip()
            if name:
                rules.setdefault(name, {"limit_kib": 0})
        result["rules"] = persist_upload_limit_site_rules(plugin, rules)
        result["msg"] = "站点标签扫描完成，策略已立即生效" if result.get("code") == 0 else result.get("msg")
        return _operation_response(result, UploadLimitSiteTagsResult)
    except OPERATION_ERRORS as e:
        logger.error(f"上传限速站点标签扫描失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"扫描失败: {sanitize_error(e)}", "items": [], "errors": [], "rules": {}},
            UploadLimitSiteTagsResult,
        )


def api_upload_limit_site_rules_update(plugin, payload: UploadLimitRulesRequest):
    """立即保存上传限速站点策略，不触发重新分配。"""
    try:
        request = _request_dict(payload)
        rules = persist_upload_limit_site_rules(plugin, request.get("rules"))
        return _operation_response(
            {
                "code": 0,
                "msg": "站点策略已清空并立即生效" if not rules else "站点策略已立即生效",
                "rules": rules,
            },
            UploadLimitRulesResult,
        )
    except OPERATION_ERRORS as e:
        logger.error(f"上传限速站点策略保存失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"站点策略保存失败: {sanitize_error(e)}", "rules": {}},
            UploadLimitRulesResult,
        )


def api_upload_limit_disable_restore(plugin, payload: EmptyRequest | None = None):
    """停用上传限速、停止协调 worker 并恢复接管前设置。"""
    try:
        config = plugin.get_config()
        if not isinstance(config, dict):
            raise TypeError("读取插件配置失败，未停用上传限速")
        config = dict(config)
        config["upload_limit_enabled"] = False
        if plugin.update_config(config=config) is False:
            raise RuntimeError("保存停用配置失败，未停用上传限速")
        plugin._upload_limit_enabled = False
        stop_upload_limit_worker(plugin)
        result = restore_upload_limits(plugin)
        return _operation_response(result, UploadLimitDisableResult)
    except OPERATION_ERRORS as e:
        logger.error(f"停用并恢复上传限速失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"停用恢复失败: {sanitize_error(e)}", "errors": [sanitize_error(e)]},
            UploadLimitDisableResult,
        )


def api_downloaders(plugin):
    """返回可用下载器列表"""
    try:
        services = plugin.downloader_helper.get_services()
        result = []
        if services:
            for name, info in services.items():
                result.append({
                    "title": name,
                    "value": name,
                    "type": info.type,
                })
        return [SelectionItem.model_validate(item) for item in result]
    except OPERATION_ERRORS as e:
        _raise_query_error("获取下载器列表失败", e)


def api_sites(plugin):
    """返回 V3 站点数据库中的可用站点列表。"""
    try:
        custom_sites = plugin._custom_sites()
        result = [{"title": site.name, "value": site.id}
                  for site in list_builtin_sites()]
        result += [{"title": site.get("name"), "value": site.get("id")}
                   for site in custom_sites]
        return [SelectionItem.model_validate(item) for item in result]
    except OPERATION_ERRORS as e:
        _raise_query_error("获取站点列表失败", e)


def api_tag_cleanup_scan(plugin, payload: TagCleanupScanRequest):
    """扫描所选 QB/TR 下载器并自动清理明确的临时标签。"""
    try:
        request = _request_dict(payload)
        result = _scan_result(scan_and_clean_tags(plugin, request.get("downloaders") or []),
                              "downloaders", "auto_removed")
        return _operation_response(result, TagCleanupScanResult)
    except OPERATION_ERRORS as e:
        logger.error(f"标签清理扫描失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"扫描失败: {sanitize_error(e)}", "downloaders": [], "auto_removed": [], "errors": []},
            TagCleanupScanResult,
        )


def api_tag_cleanup_execute(plugin, payload: TagCleanupExecuteRequest):
    """按用户确认的扫描快照清理其余标签。"""
    try:
        request = _request_dict(payload)
        result = execute_tag_cleanup(plugin, request.get("removals") or [])
        return _operation_response(result, TagCleanupExecuteResult)
    except OPERATION_ERRORS as e:
        logger.error(f"标签清理执行失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": f"清理失败: {sanitize_error(e)}", "removed": [], "failed": []},
            TagCleanupExecuteResult,
        )


def api_tag_completion_scan(plugin, payload: TagCompletionScanRequest):
    """提交所选下载器的标签补全扫描任务。"""
    try:
        request = _request_dict(payload)
        result = submit_tag_completion_scan(
            plugin,
            request.get("downloaders") or [],
            request.get("request_id") or "",
            torrent_hashes=request.get("torrent_hashes") or [],
        )
        return _operation_response(result, TagCompletionTaskResult)
    except OPERATION_ERRORS as e:
        logger.error(f"标签补全扫描任务提交失败: {type(e).__name__}")
        return _operation_response(
            {"code": 1, "msg": "扫描任务提交失败", "found": False},
            TagCompletionTaskResult,
        )


def api_tag_completion_execute(plugin, payload: TagCompletionExecuteRequest):
    """登记按用户确认的服务端扫描快照执行的任务。"""
    try:
        request = _request_dict(payload)
        result = submit_tag_completion_execute(
            plugin,
            request.get("scan_task_id") or "",
            request.get("repairs") or [],
            request.get("request_id") or "",
        )
        return _operation_response(result, TagCompletionTaskResult)
    except OPERATION_ERRORS as e:
        logger.error(f"标签补全执行任务提交失败: {type(e).__name__}")
        return _operation_response(
            {"code": 1, "msg": "补全任务提交失败", "found": False},
            TagCompletionTaskResult,
        )


def api_tag_completion_task(plugin, task_id: str | None = None, request_id: str | None = None):
    """返回标签补全任务的轻量进度，不读取下载器。"""
    return _operation_response(
        get_tag_completion_status(plugin, task_id=task_id, request_id=request_id),
        TagCompletionTaskResult,
    )


def api_tag_completion_result(
    plugin,
    task_id: str,
    offset: int = 0,
    limit: int = 200,
):
    """读取指定标签补全任务的完整结果。"""
    return _operation_response(
        get_tag_completion_result(plugin, task_id, offset=offset, limit=limit),
        TagCompletionResultResponse,
    )


def api_tag_completion_cancel(plugin, payload: TagCompletionCancelRequest):
    """请求停止指定标签补全任务。"""
    request = _request_dict(payload)
    return _operation_response(
        cancel_tag_completion_task(plugin, request.get("task_id") or ""),
        TagCompletionTaskResult,
    )


@serialized_rename_state
def api_rename_history(plugin, page: int = 1, page_size: int = 15):
    """只从分页副本读取当前页；旧索引未就绪时保持兼容读取。"""
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 15)))
    retry_state = plugin.get_data(RENAME_RETRY_STATE_KEY) or {}
    return RenamePageResult.model_validate(rename_page(plugin, page, page_size, retry_state=retry_state))


@serialized_rename_state
def api_delete_rename_history(plugin, hash: str = ""):
    """删除指定 hash 的重命名记录"""
    hash = _normalize_torrent_hash(hash)
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    if hash in records:
        del records[hash]
        save_records(plugin, records, {hash})
        return _operation_response(
            {"code": 0, "msg": "已删除", "hash": hash},
            HashActionResult,
        )
    return _operation_response(
        {"code": 1, "msg": "记录不存在", "hash": hash},
        HashActionResult,
    )


def api_rename_archive(plugin, page: int = 1, page_size: int = 15):
    """返回补刀归档记录（支持分页）。"""
    page = max(1, int(page or 1))
    page_size = min(100, max(1, int(page_size or 15)))
    return RenamePageResult.model_validate(plugin.list_rename_archive(page, page_size))


def api_restore_rename_archive(plugin, hash: str = ""):
    """恢复归档记录，使其继续参与补刀。"""
    hash = _normalize_torrent_hash(hash)
    return _operation_response(plugin.restore_rename_archive(hash), HashActionResult)


def api_delete_rename_archive(plugin, hash: str = ""):
    """删除归档状态记录。"""
    hash = _normalize_torrent_hash(hash)
    return _operation_response(plugin.delete_rename_archive(hash), HashActionResult)


@serialized_rename_state
def api_recovery_torrent(plugin, hash: str = ""):
    """恢复种子原始名称"""
    hash = _normalize_torrent_hash(hash)
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    record = records.get(hash)
    if not record or not record.get("success"):
        return _operation_response(
            {"code": 1, "msg": "未找到成功的重命名记录", "hash": hash},
            HashActionResult,
        )
    original_name = record.get("original_name")
    if not original_name:
        return _operation_response(
            {"code": 1, "msg": "原始名称为空", "hash": hash},
            HashActionResult,
        )

    # 在目标下载器中查找并恢复
    try:
        to_service = get_downloader_service(plugin._todownloader)
        if not to_service or not to_service.instance:
            return _operation_response(
                {"code": 1, "msg": f"下载器 {plugin._todownloader} 不存在", "hash": hash},
                HashActionResult,
            )
        dl = to_service.instance
        dl_type = to_service.type

        if dl_type == "qbittorrent":
            dl.qbc.torrents_rename(torrent_hash=hash, new_torrent_name=original_name)
        else:
            dl.rename_torrent(hash, original_name)

        # 更新记录
        record["after_name"] = original_name
        record["success"] = True
        record["time"] = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        records[hash] = record
        save_records(plugin, records, {hash})
        logger.info(f"种子恢复成功: {hash} → {original_name}")
        return _operation_response(
            {"code": 0, "msg": f"已恢复为: {original_name}", "hash": hash},
            HashActionResult,
        )
    except OPERATION_ERRORS as e:
        logger.error(f"种子恢复失败: {sanitize_error(e)}")
        return _operation_response(
            {"code": 1, "msg": sanitize_error(e), "hash": hash},
            HashActionResult,
        )
