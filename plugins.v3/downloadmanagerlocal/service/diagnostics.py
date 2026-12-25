"""下载管理插件诊断服务实现。"""

from copy import deepcopy
from datetime import datetime
from pathlib import Path

from app.sdk.logging import logger

from ..model.state import RENAME_RECORDS_KEY
from ..utils.name_cleaner import is_dirty_renamed_torrent_name
from ..utils.operation_errors import DOWNLOADER_ERRORS
from ..utils.sensitive import sanitize_error


def _bool_text(value) -> str:
    """将布尔开关状态转换为详情页展示文本。"""
    return "已开启" if bool(value) else "未开启"


def _service_status(plugin, name: str) -> dict:
    """检查指定下载器配置和连接状态。"""
    result = {
        "name": name or "",
        "configured": bool(name),
        "available": False,
        "type": "",
        "message": "未配置",
    }
    if not name:
        return result
    try:
        service = plugin.service_info(name)
        if not service or not service.instance:
            result["message"] = "不可用"
            return result
        result.update({
            "available": True,
            "type": service.type or "",
            "message": "连接正常",
        })
        return result
    except DOWNLOADER_ERRORS as e:
        message = sanitize_error(e)
        logger.warning(f"诊断：检查下载器 {sanitize_error(name)} 失败: {message}")
        result["message"] = message
        return result


def _rename_history_stats(plugin) -> dict:
    """统计重命名历史中的成功、失败和脏名称记录。"""
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    cached = getattr(plugin, "_rename_history_summary_cache", None)
    if cached is not None and cached[0] == records:
        return deepcopy(cached[1])
    items = list(records.values())
    success_count = sum(1 for item in items if item.get("success"))
    failed_items = [item for item in items if not item.get("success")]
    dirty_count = sum(
        1
        for item in items
        if is_dirty_renamed_torrent_name(item.get("original_name"))
        or is_dirty_renamed_torrent_name(item.get("after_name"))
    )
    recent_failures = sorted(
        failed_items,
        key=lambda item: item.get("time", ""),
        reverse=True,
    )[:5]
    summary = {
        "total": len(items),
        "success": success_count,
        "failed": len(failed_items),
        "dirty": dirty_count,
        "recent_failures": [
            {
                "time": item.get("time", ""),
                "hash": item.get("hash", ""),
                "reason": sanitize_error(item.get("reason", "")) or "未知原因",
                "name": item.get("original_name", "") or item.get("after_name", ""),
            }
            for item in recent_failures
        ],
    }

    plugin._rename_history_summary_cache = (deepcopy(records), summary)
    return deepcopy(summary)


def _path_exists(path_text: str) -> bool:
    """安全判断配置路径是否存在。"""
    if not path_text:
        return False
    try:
        return Path(path_text).exists()
    except (OSError, ValueError, TypeError):
        return False


def _check(label: str, status: str, detail: str) -> dict:
    """构造详情页健康检查项。"""
    return {"label": label, "status": status, "detail": detail}


def build_diagnostics(plugin):
    """构建只读诊断摘要，供详情页展示。"""
    from_service = _service_status(plugin, plugin._fromdownloader)
    to_service = _service_status(plugin, plugin._todownloader)
    source_path_exists = _path_exists(plugin._fromtorrentpath)
    transfer_ready = bool(
        plugin._transfer_active and from_service["available"] and to_service["available"]
    )
    rename_history = _rename_history_stats(plugin)
    archive_stats = plugin.rename_archive_stats()

    checks = [
        _check(
            "源下载器",
            "ok" if from_service["available"] else "warn",
            from_service["message"],
        ),
        _check(
            "目标下载器",
            "ok" if to_service["available"] else "warn",
            to_service["message"],
        ),
        _check(
            "种子文件目录",
            "ok" if source_path_exists else "warn",
            "路径可访问" if source_path_exists else "未配置或路径不可访问",
        ),
        _check(
            "转移做种",
            "ok" if transfer_ready else ("off" if not plugin._transfer_enabled else "warn"),
            "配置完整" if transfer_ready else "未启用或配置不完整",
        ),
        _check(
            "种子重命名",
            "warn" if to_service.get("type") == "transmission" else ("ok" if plugin._rename_enabled else "off"),
            "不支持 Transmission" if to_service.get("type") == "transmission" else _bool_text(plugin._rename_enabled),
        ),
        _check("站点标签", "ok" if plugin._tag_enabled else "off", _bool_text(plugin._tag_enabled)),
        _check("IYUU辅种", "ok" if plugin._iyuu_enabled else "off", _bool_text(plugin._iyuu_enabled)),
        _check(
            "补刀归档",
            "warn" if archive_stats.get("archived") else "ok",
            f"已归档 {archive_stats.get('archived', 0)}，阈值 {archive_stats.get('threshold', 3)} 次",
        ),
    ]

    return {
        "code": 0,
        "time": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"),
        "plugin": {
            "name": plugin.plugin_name,
            "version": plugin.plugin_version,
            "state": bool(plugin.get_state()),
        },
        "downloaders": {
            "from": from_service,
            "to": to_service,
        },
        "config": {
            "enabled": bool(plugin._enabled),
            "transfer_enabled": bool(plugin._transfer_enabled),
            "transfer_active": bool(plugin._transfer_active),
            "transfer_fallback_enabled": bool(plugin._transfer_fallback_enabled),
            "rename_enabled": bool(plugin._rename_enabled),
            "tag_enabled": bool(plugin._tag_enabled),
            "iyuu_enabled": bool(plugin._iyuu_enabled),
            "seed_autostart": bool(plugin._seed_autostart),
            "seed_skipverify": bool(plugin._seed_skipverify),
        },
        "paths": {
            "frompath": plugin._frompath or "",
            "topath": plugin._topath or "",
            "fromtorrentpath": plugin._fromtorrentpath or "",
            "fromtorrentpath_exists": source_path_exists,
        },
        "rename_history": rename_history,
        "rename_archive": archive_stats,
        "checks": checks,
    }


__all__ = ("build_diagnostics",)
