"""观察日志归一、去重、清理与完成事实协调。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

from collections.abc import Callable


def normalize_log_reason(reason: str='', *, _api) -> str:
    """将旧版观察日志状态归一为四字状态。"""
    reason = str(reason or "")
    return _api.LEGACY_REASON_MAP.get(reason, reason)


def normalize_log_record(record: dict, *, _api) -> dict:
    """复制并归一化观察日志记录的状态字段。"""
    copied = dict(record or {})
    copied["reason"] = _api.normalize_log_reason(copied.get("reason") or "")
    if str(copied.get("observe_dropped_reason") or "") == _api.OBSERVE_DROPPED_DETAIL:
        copied["observe_dropped_reason"] = _api.OBSERVE_DROPPED_REASON
    return copied


def _store_anti_cheat_log(plugin, record: dict, *, _api) -> None:
    """合并同一日志事实，并保留已知的媒体信息。"""
    reason = record.get("reason") or ""
    title = record.get("title") or ""
    detail = record.get("detail") or ""
    reason = _api.normalize_log_reason(reason)
    snapshot = _api.media_snapshot(record)
    link = snapshot.get("link") or ""
    logs = _api.storage.read_anti_cheat_logs(plugin)
    now = _api.datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    matched = None
    kept = []
    for log in logs:
        if not isinstance(log, dict):
            kept.append(log)
            continue
        copied = _api.normalize_log_record(log)
        if (
            copied.get("reason") == reason
            and copied.get("title") == title
            and copied.get("detail") == detail
            and (copied.get("link") or link) == link
        ):
            if matched is None:
                matched = copied
            else:
                try:
                    matched["count"] = int(matched.get("count") or 1) + int(copied.get("count") or 1)
                except (TypeError, ValueError):
                    matched["count"] = int(matched.get("count") or 1) + 1
            continue
        kept.append(copied)
    if matched is not None:
        for field, value in snapshot.items():
            if matched.get(field) in (None, ""):
                matched[field] = value
        try:
            matched["count"] = int(matched.get("count") or 1) + 1
        except (TypeError, ValueError):
            matched["count"] = 2
        matched["time"] = now
        kept.append(matched)
        logs = kept
    else:
        logs = kept
        logs.append({
            **snapshot,
            "time": now,
            "reason": reason,
            "title": title,
            "detail": detail,
            "link": link or "",
        })
    _api.storage.save_anti_cheat_logs(plugin, logs)


def cleanup_observe_logs(plugin, title: str='', unique: str='', *, _api) -> None:
    """订阅成功后清理对应条目的观察期日志。"""
    logs = _api.storage.read_anti_cheat_logs(plugin)
    if not isinstance(logs, list):
        return
    observe_reasons = {_api.OBSERVE_START_REASON, _api.OBSERVE_WAIT_REASON}
    title = str(title or "")
    unique = str(unique or "")
    kept = []
    changed = False
    for log in logs:
        if not isinstance(log, dict):
            kept.append(log)
            continue
        copied = _api.normalize_log_record(log)
        reason = copied.get("reason") or ""
        log_title = str(log.get("title") or "")
        if reason in observe_reasons and log_title in {title, unique}:
            changed = True
            continue
        if copied != log:
            changed = True
        kept.append(copied)
    if changed:
        _api.storage.save_anti_cheat_logs(plugin, kept)


def dedupe_anti_cheat_logs(logs: list, *, _api) -> tuple:
    """按原因、标题和详情合并观察日志。"""
    if not isinstance(logs, list):
        return [], False
    merged = []
    index = {}
    changed = False
    for log in logs:
        if not isinstance(log, dict):
            continue
        normalized_reason = _api.normalize_log_reason(log.get("reason") or "")
        key = (normalized_reason, log.get("title") or "", log.get("detail") or "")
        if key in index:
            target = merged[index[key]]
            try:
                target["count"] = int(target.get("count") or 1) + int(log.get("count") or 1)
            except (TypeError, ValueError):
                target["count"] = int(target.get("count") or 1) + 1
            if (log.get("time") or "") >= (target.get("time") or ""):
                target["time"] = log.get("time")
            changed = True
            continue
        copied = _api.normalize_log_record(log)
        if copied != log:
            changed = True
        if int(copied.get("count") or 1) > 1:
            copied["count"] = int(copied.get("count") or 1)
        index[key] = len(merged)
        merged.append(copied)
    if len(merged) != len(logs):
        changed = True
    return merged[-100:], changed


def finished_observation_titles(
    *, subscribe_records: list, ranks: list, existing_subscription_checker: Callable[[dict], bool], _api,
) -> set[str]:
    """收集已经结束观察的条目标题，用于清理观察日志。"""
    titles = set()
    if isinstance(subscribe_records, list):
        for record in subscribe_records:
            if not isinstance(record, dict):
                continue
            status = str(record.get("status") or "success")
            title = str(record.get("title") or "")
            if title and status != "failed":
                titles.add(title)
    if not isinstance(ranks, list):
        return titles
    for rank in ranks:
        history = rank.get("history") if isinstance(rank, dict) else []
        if not isinstance(history, list):
            continue
        for item in history:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "")
            if not title:
                continue
            finished = (
                item.get("subscribed")
                or item.get("subscribed_at")
                or existing_subscription_checker(item)
                or (item.get("observing") is False and (item.get("observe_dropped_at") or item.get("observe_deleted_at")))
            )
            if finished:
                titles.add(title)
    return titles


def observation_completion_log(item: dict, rank: dict, *, _api) -> dict | None:
    """从榜单历史构造观察完成日志。"""
    if not isinstance(item, dict) or not isinstance(rank, dict):
        return None
    title = str(item.get("title") or "")
    first_seen = str(item.get("first_seen") or "")
    subscribed_at = str(item.get("subscribed_at") or "")
    if not title or not first_seen or not (item.get("subscribed") or subscribed_at):
        return None
    record = dict(item)
    record.update({
        "time": subscribed_at or str(item.get("time") or first_seen),
        "reason": _api.OBSERVE_DONE_REASON,
        "title": title,
        "detail": f"{rank.get('name') or rank.get('key') or ''}：{first_seen} -> {subscribed_at or '已订阅'}",
        "link": item.get("link") or "",
        "rank_key": rank.get("key") or item.get("rank_key") or "",
        "rank_name": rank.get("name") or item.get("rank_name") or "",
        "first_seen": first_seen,
        "subscribed_at": subscribed_at,
    })
    return _api.normalize_log_record(record)


def observation_dropped_log(item: dict, rank: dict, *, _api) -> dict | None:
    """从榜单历史构造跌出榜单日志。"""
    if not isinstance(item, dict) or not isinstance(rank, dict):
        return None
    title = str(item.get("title") or "")
    first_seen = str(item.get("first_seen") or "")
    dropped_at = str(item.get("observe_dropped_at") or "")
    if not title or not first_seen or not dropped_at:
        return None
    detail_reason = str(item.get("observe_dropped_detail") or _api.OBSERVE_DROPPED_DETAIL)
    record = dict(item)
    record.update({
        "time": dropped_at,
        "reason": _api.OBSERVE_DROPPED_REASON,
        "title": title,
        "detail": f"{rank.get('name') or rank.get('key') or ''}：{first_seen} -> {dropped_at}，{detail_reason}",
        "link": item.get("link") or "",
        "rank_key": rank.get("key") or item.get("rank_key") or "",
        "rank_name": rank.get("name") or item.get("rank_name") or "",
        "first_seen": first_seen,
        "observe_dropped_at": dropped_at,
        "observe_dropped_reason": _api.OBSERVE_DROPPED_REASON,
    })
    return _api.normalize_log_record(record)


def append_observation_completion_logs(
    logs: list, *, ranks: list, archived_completion_titles: set[str], _api,
) -> tuple:
    """补齐已订阅观察条目的观察完成日志。"""
    if not isinstance(logs, list):
        logs = []
    changed = False
    existing_keys = {
        (str(log.get("title") or ""), _api.normalize_log_reason(log.get("reason") or ""))
        for log in logs
        if isinstance(log, dict)
    }
    existing_keys.update((str(title), _api.OBSERVE_DONE_REASON) for title in (archived_completion_titles or set()))
    if not isinstance(ranks, list):
        return logs, changed
    for rank in ranks:
        if not isinstance(rank, dict):
            continue
        history = rank.get("history") or []
        if not isinstance(history, list):
            continue
        for item in history:
            for record in (_api.observation_completion_log(item, rank), _api.observation_dropped_log(item, rank)):
                key = (str((record or {}).get("title") or ""), _api.normalize_log_reason((record or {}).get("reason") or ""))
                if not record or key in existing_keys:
                    continue
                logs.append(record)
                existing_keys.add(key)
                changed = True
    if len(logs) > 100:
        logs = logs[-100:]
        changed = True
    return logs, changed


def reconcile_anti_cheat_logs(
    logs: list, *, subscribe_records: list, ranks: list, archived_completion_titles: set[str],
    existing_subscription_checker: Callable[[dict], bool], _api,
) -> tuple:
    """合并并清理已经结束观察项的观察日志。"""
    logs, changed = _api.dedupe_anti_cheat_logs(logs)
    finished_titles = _api.finished_observation_titles(
        subscribe_records=subscribe_records,
        ranks=ranks,
        existing_subscription_checker=existing_subscription_checker,
    )
    if finished_titles:
        observe_reasons = {_api.OBSERVE_START_REASON, _api.OBSERVE_WAIT_REASON}
        kept = []
        for log in logs:
            if (
                isinstance(log, dict)
                and _api.normalize_log_reason(log.get("reason") or "") in observe_reasons
                and str(log.get("title") or "") in finished_titles
            ):
                changed = True
                continue
            kept.append(log)
        logs = kept
    logs, completion_logs_changed = _api.append_observation_completion_logs(
        logs,
        ranks=ranks,
        archived_completion_titles=archived_completion_titles,
    )
    candidates = list(subscribe_records or [])
    for rank in ranks or []:
        if isinstance(rank, dict):
            candidates.extend(
                {"rank_key": rank.get("key"), "rank_name": rank.get("name"), **item}
                for item in rank.get("history") or [] if isinstance(item, dict)
            )
    logs, metadata_changed = _api.enrich_log_metadata(logs, candidates)
    changed = changed or completion_logs_changed or metadata_changed
    return logs, changed
