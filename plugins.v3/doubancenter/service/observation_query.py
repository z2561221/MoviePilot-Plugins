"""观察队列聚合、展示投影、溢出归档与日志查询。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

import datetime
from collections.abc import Callable

DETAIL_SECTION_LIMIT = 5

def pending_observations(
    plugin, *, ranks: list, rank_history_reader: Callable[[object, str], list],
    item_existing_subscription_checker: Callable[[dict], bool],
    observed_subscription_exists_checker: Callable[..., bool],
    archive_record_callback: Callable[..., dict | None], now: datetime.datetime | None=None,
    limit: int=DETAIL_SECTION_LIMIT, read_only: bool=False, _api,
) -> dict:
    """获取观察期内等待自动订阅的榜单条目；只读模式不识别或写入。"""
    observe_days = int(getattr(plugin, "_observe_days", 0) or 0)
    if observe_days <= 0:
        return {"data": []}
    now = now or _api.datetime.datetime.now()
    now_text = now.strftime("%Y-%m-%d %H:%M:%S")
    items = []
    histories = {}
    changed_rank_keys = set()
    for rank in ranks or []:
        if not isinstance(rank, dict):
            continue
        rank_key = str(rank.get("key") or "")
        if not rank_key:
            continue
        history = rank_history_reader(plugin, rank_key)
        histories[rank_key] = history
        changed = _collect_rank_pending(
            history, rank, rank_key, observe_days, now, now_text, items,
            item_existing_subscription_checker, observed_subscription_exists_checker, read_only, _api=_api,
        )
        if changed:
            changed_rank_keys.add(rank_key)
    items.sort(key=lambda item: item.get("first_seen") or item.get("time") or "", reverse=True)
    if limit and len(items) > limit:
        overflow = items[limit:]
        items = items[:limit]
        if not read_only:
            _archive_pending_overflow(
                plugin, overflow, histories, changed_rank_keys, now_text, archive_record_callback, _api=_api,
            )
    if not read_only:
        for rank_key in changed_rank_keys:
            if rank_key:
                _api.storage.save_rank_history(plugin, rank_key, histories.get(rank_key, []))
    return {"data": items}


def delete_anti_cheat_log(
    plugin, *, time: str='', title: str='', reason: str='',
    archive_record_callback: Callable[..., dict | None], _api,
) -> dict:
    """删除一条观察日志记录并写入归档。"""
    if not (time or title or reason):
        return {"success": False, "message": "缺少观察日志标识"}
    logs = _api.storage.read_anti_cheat_logs(plugin)
    normalized_reason = _api.normalize_log_reason(reason)
    removed = []
    kept = []
    for item in logs:
        if not isinstance(item, dict):
            kept.append(item)
            continue
        copied = _api.normalize_log_record(item)
        matched = (
            (not time or copied.get("time") == time)
            and (not title or copied.get("title") == title)
            and (not normalized_reason or copied.get("reason") == normalized_reason)
        )
        if matched:
            removed.append(copied)
        else:
            kept.append(copied)
    if not removed:
        return {"success": False, "message": "未找到观察日志"}
    archive = None
    for item in removed:
        archive = archive_record_callback(plugin, "anti_cheat_log", item, "观察日志") or archive
    _api.storage.save_anti_cheat_logs(plugin, kept)
    return {"success": True, "message": "已归档观察日志", "archive_id": archive.get("id") if archive else ""}


def archived_completion_titles(plugin, *, _api) -> set[str]:
    """收集已经归档的观察完成日志标题。"""
    titles = set()
    archives = _api.storage.read_archive_records(plugin)
    if not isinstance(archives, list):
        return titles
    for archive in archives:
        if not isinstance(archive, dict):
            continue
        record = archive.get("record") or {}
        if archive.get("source") == "anti_cheat_log" and _api.normalize_log_reason(record.get("reason") or "") == _api.OBSERVE_DONE_REASON:
            titles.add(str(record.get("title") or archive.get("title") or ""))
    return titles


def list_anti_cheat_logs(
    plugin, *, ranks: list, existing_subscription_checker: Callable[[dict], bool],
    limit: int=DETAIL_SECTION_LIMIT, read_only: bool=False, _api,
) -> dict:
    """返回观察日志列表；只读模式仅在内存中修正、去重和截断。"""
    if not read_only:
        _api.archive_service.remove_legacy_observation_completed_archives(plugin)
    logs = _api.storage.read_anti_cheat_logs(plugin)
    logs, changed = _api.reconcile_anti_cheat_logs(
        logs,
        subscribe_records=_api.storage.read_subscribe_records(plugin),
        ranks=ranks,
        archived_completion_titles=_api.archived_completion_titles(plugin),
        existing_subscription_checker=existing_subscription_checker,
    )
    if read_only:
        return {"data": _api._limit_anti_cheat_logs_for_display(logs, limit)}
    logs, overflow_changed = _api.archive_service.archive_anti_cheat_overflow(plugin, logs, limit)
    if changed or overflow_changed:
        _api.storage.save_anti_cheat_logs(plugin, logs)
    return {"data": logs}


def _limit_anti_cheat_logs_for_display(logs: list, limit: int, *, _api) -> list:
    """按黑名与观察两类分别保留最新展示记录，不修改持久化数据。"""
    if not isinstance(logs, list):
        return []
    valid_logs = [log for log in logs if isinstance(log, dict)]
    if not limit or limit <= 0:
        return valid_logs

    blacklist_indexes = []
    observe_indexes = []
    for index, log in enumerate(valid_logs):
        if _api.normalize_log_reason(log.get("reason") or "") == _api.BLACKLIST_REASON:
            blacklist_indexes.append(index)
        else:
            observe_indexes.append(index)

    keep_indexes = set()
    for indexes in (blacklist_indexes, observe_indexes):
        ordered = sorted(
            indexes,
            key=lambda item_index: (_api.archive_service.detail_record_time(valid_logs[item_index]), item_index),
            reverse=True,
        )
        keep_indexes.update(ordered[:limit])
    return [log for index, log in enumerate(valid_logs) if index in keep_indexes]


def _collect_rank_pending(
    history, rank, rank_key, observe_days, now, now_text, items, item_existing_subscription_checker,
    observed_subscription_exists_checker, read_only, *, _api,
):
    """聚合一个榜单的有效观察条目，并标记已存在订阅。"""
    changed = False
    for item in history:
        if not isinstance(item, dict) or not item.get("observing"):
            continue
        if (
            item.get("observe_deleted")
            or item.get("subscribed")
            or item.get("subscribed_at")
            or item_existing_subscription_checker(item)
        ):
            continue
        if not read_only and observed_subscription_exists_checker(item, rank_key=rank_key):
            item["observing"] = False
            item["existing"] = True
            item["existing_at"] = now_text
            item["existing_reason"] = "subscribe"
            changed = True
            continue
        first_seen = item.get("first_seen") or item.get("time") or ""
        elapsed_days = 0
        if first_seen:
            try:
                first_seen_at = _api.datetime.datetime.strptime(first_seen, "%Y-%m-%d %H:%M:%S")
                elapsed_days = max((now - first_seen_at).days, 0)
            except Exception:
                elapsed_days = 0
        pending = dict(item)
        pending.update({
            "rank_key": rank_key,
            "rank_name": rank.get("name") or rank_key,
            "observe_days": observe_days,
            "elapsed_days": elapsed_days,
            "remaining_days": max(observe_days - elapsed_days, 0),
        })
        pending.update(_trend_fields(item, rank_key, elapsed_days, observe_days))
        items.append(pending)
    return changed


def _positive_int(value):
    """只接受正整数及其文本形式，拒绝布尔值和小数截断。"""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _trend_fields(item, rank_key, elapsed_days, observe_days):
    """仅从真实首榜和刷新次数生成观察趋势，旧记录保留未知。"""
    order = _positive_int(item.get("rank_order"))
    first_order = _positive_int(item.get("first_rank_order"))
    seen = _positive_int(item.get("seen_count"))
    delta = None
    if order is not None and first_order is not None:
        if first_order != order or (seen is not None and seen >= 2):
            delta = first_order - order
    wish, first_wish = item.get("wish_count"), item.get("first_wish_count")
    wish_delta = wish - first_wish if rank_key == "coming" and type(wish) is int and type(first_wish) is int else None
    label = ""
    if delta is not None and delta > 0:
        label = f"名次上升 {delta} 位"
    elif delta is not None and delta < 0:
        label = f"名次下降 {abs(delta)} 位"
    elif wish_delta is not None and wish_delta > 0:
        label = f"想看 +{wish_delta}"
    elif seen is not None and seen >= 2:
        label = f"连续在榜 {seen} 轮"
    return {
        "rank_order": order, "rank_delta": delta, "wish_delta": wish_delta, "seen_count": seen,
        "progress_ratio": round(min(1.0, elapsed_days / observe_days), 4) if observe_days > 0 else 0.0,
        "trend_label": label,
    }


def _archive_pending_overflow(
    plugin, overflow, histories, changed_rank_keys, now_text, archive_record_callback, *, _api,
):
    """归档超出展示上限的观察项，并更新关联历史状态。"""
    for pending in overflow:
        if not isinstance(pending, dict):
            continue
        rank_key = pending.get("rank_key") or ""
        history = histories.get(rank_key, [])
        target_unique = pending.get("unique")
        target_title = pending.get("title")
        for item in history:
            if not isinstance(item, dict):
                continue
            same_unique = target_unique and item.get("unique") == target_unique
            same_title = not target_unique and target_title and item.get("title") == target_title
            if not (same_unique or same_title):
                continue
            item["observing"] = False
            item["observe_deleted"] = True
            item["observe_deleted_at"] = now_text
            item["observe_deleted_reason"] = _api.DETAIL_OVERFLOW_REASON
            changed_rank_keys.add(rank_key)
            break
        record = dict(pending)
        record["reason"] = _api.DETAIL_OVERFLOW_REASON
        archive_record_callback(plugin, _api.OBSERVATION_SOURCE, record, _api.OBSERVATION_SOURCE_NAME, dedupe=True)
