"""铺种轮次归档；当前轮次仍使用旧键，读取不触发外部操作。"""

import re
import threading
import time
from copy import deepcopy

from app.sdk.logging import logger
from sqlalchemy.exc import SQLAlchemyError

INDEX_KEY = "reseed_history_index"
RETENTION_DAYS = 30
MAX_RUNS = 100
PAGE_SIZE = 100
_RECEIPT_LOCK = threading.RLock()
_STORAGE_ERRORS = (OSError, ValueError, TypeError, RuntimeError, KeyError, SQLAlchemyError)


def safe_text(value, limit=500):
    """持久化和返回前去掉 URL、认证字段及控制字符。"""
    text = str(value or "")
    text = re.sub(r"https?://[^\s<>\"']+", "[链接已隐藏]", text, flags=re.IGNORECASE)
    text = re.sub(r"(?i)\b(cookie|authorization)\b[\"']?\s*[:=][^\r\n]*", r"\1=[已隐藏]", text)
    text = re.sub(r"(?i)(passkey|api[_-]?key|access[_-]?token|token|password|secret)[\"']?\s*[:=]\s*[\"']?[^\s,，;\"'}]+",
                  r"\1=[已隐藏]", text)
    return re.sub(r"[\x00-\x1f\x7f]", " ", text)[:limit]


def page_key(task_id, page):
    """只允许宿主任务标识进入本模块键空间。"""
    if not re.fullmatch(r"[a-f0-9]{32}", task_id):
        raise ValueError("辅种轮次标识无效")
    return f"reseed_history_{task_id}_{int(page)}"


def index(plugin):
    """读取历史摘要，损坏时拒绝覆盖。"""
    payload = plugin.get_data(INDEX_KEY)
    if payload is None:
        return []
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise TypeError("辅种历史索引格式错误")
    return deepcopy(payload["items"])


def page_rows(plugin, task, page, archived=False):
    """读取并校验一页的独立副本，缺页不能解释为零条结果。"""
    count = int(task.get("result_count", 0))
    expected = min(PAGE_SIZE, count - page * PAGE_SIZE)
    if expected <= 0:
        return []
    key = page_key(task["task_id"], page) if archived else f"reseed_result_{page}"
    payload = plugin.get_data(key)
    if not isinstance(payload, dict) or payload.get("task_id") != task["task_id"]:
        raise ValueError("辅种记录缺失，请刷新后核对")
    items = payload.get("items")
    if not isinstance(items, list) or len(items) < expected:
        raise ValueError("辅种记录分页不完整")
    return deepcopy(items[:expected])


def rows(plugin, task, archived=False):
    """完整读取用于归档；普通页面由位置索引按需读取。"""
    result = []
    for page in range((int(task.get("result_count", 0)) + PAGE_SIZE - 1) // PAGE_SIZE):
        result.extend(page_rows(plugin, task, page, archived))
    return result


def archive(plugin, task, items):
    """先保存上一轮所有页，再发布索引；成功后方可开始新轮次。"""
    if not task.get("task_id"):
        return
    task_id = task["task_id"]
    existing = index(plugin)
    for page in range((len(items) + PAGE_SIZE - 1) // PAGE_SIZE):
        plugin.save_data(page_key(task_id, page), {
            "task_id": task_id, "items": items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE],
        })
    summaries = [deepcopy(task), *[item for item in existing if item["task_id"] != task_id]]
    cutoff = time.time() - RETENTION_DAYS * 86400
    kept = [item for item in summaries if float(item.get("updated_at", 0)) >= cutoff][:MAX_RUNS - 1]
    plugin.save_data(INDEX_KEY, {"items": kept})
    # 仅清理本模块已经退出索引的归档页；原有 pending、校验队列和种子历史不动。
    retained = {item["task_id"] for item in kept}
    for item in summaries:
        if item["task_id"] in retained:
            continue
        try:
            for page in range((item.get("result_count", 0) + PAGE_SIZE - 1) // PAGE_SIZE):
                plugin.del_data(page_key(item["task_id"], page))
            with _RECEIPT_LOCK:
                key = page_key(item["task_id"], 0) + "_receipts"
                if plugin.get_data(key) is not None:
                    plugin.del_data(key)
        except _STORAGE_ERRORS as error:
            logger.warning(f"辅种历史：过期归档页清理未完成，保留原数据（{type(error).__name__}）")


def clear_active_pages(plugin, task):
    """新轮次登记成功后，清理已安全归档轮次占用的旧活动页键。"""
    delete = getattr(plugin, "del_data", None)
    if not callable(delete):
        return
    count = int(task.get("result_count", 0))
    pages = (count + PAGE_SIZE - 1) // PAGE_SIZE
    for page in range(pages):
        try:
            delete(f"reseed_result_{page}")
        except _STORAGE_ERRORS as error:
            logger.warning(f"辅种历史：旧活动页清理未完成，已保留归档副本（{type(error).__name__}）")


def receipts(plugin, task_id):
    """后续回执与原轮次关联，不复用其他轮次相同 hash 的结果。"""
    with _RECEIPT_LOCK:
        payload = plugin.get_data(page_key(task_id, 0) + "_receipts")
        if payload is None:
            return {}
        if not isinstance(payload, dict):
            raise TypeError("辅种后续回执格式错误")
        return deepcopy(payload)


def record_receipt(plugin, item, state, message, stage, reason_code) -> bool:
    """回执已持久化或无需保存返回 True；存储读写失败返回 False。"""
    task_id = item.get("reseed_task_id")
    if not task_id:
        return True
    try:
        with _RECEIPT_LOCK:
            current = plugin.get_data("reseed_task") or {}
            if current.get("task_id") != task_id and not any(row["task_id"] == task_id for row in index(plugin)):
                return True
            payload = receipts(plugin, task_id)
            identity = f"{item['downloader']}::{item.get('expected_hash') or item['hash']}"
            if stage == "postprocess" and payload.get(identity, {}).get("stage") == "verification":
                return True
            payload[identity] = {"state": state, "message": safe_text(message), "stage": stage,
                                 "reason_code": reason_code, "updated_at": time.time()}
            plugin.save_data(page_key(task_id, 0) + "_receipts", payload)
            return True
    except _STORAGE_ERRORS as error:
        logger.warning(f"辅种记录：后续回执保存失败，保留原记录（{type(error).__name__}）")
        return False
