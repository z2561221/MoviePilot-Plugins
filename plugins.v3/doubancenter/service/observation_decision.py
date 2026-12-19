"""观察队列的提前订阅与手动黑名单决策。"""

import datetime

from ..storage import records as storage
from . import lifecycle
from . import observation as observation_service


def _find_item(plugin, unique, rank_key, ranks, rank_history_reader):
    """按榜单和唯一标识定位当前历史条目。"""
    rank_keys = [rank_key] if rank_key else [rank.get("key") for rank in ranks if isinstance(rank, dict)]
    for key in rank_keys:
        if not key:
            continue
        history = rank_history_reader(plugin, key)
        for item in history:
            if isinstance(item, dict) and item.get("unique") == unique:
                return key, history, item
    return "", [], None


def _clean_logs(plugin, item, key):
    """仅清理本榜本条目的观察日志，兼容无唯一标识的旧日志。"""
    logs = storage.read_anti_cheat_logs(plugin)
    kept = []
    for log in logs:
        matched = False
        if isinstance(log, dict) and log.get("reason") in ("开始观察", "继续观察"):
            if log.get("unique"):
                matched = log.get("unique") == item.get("unique") and log.get("rank_key") == key
            else:
                matched = bool(item.get("title") and log.get("title") == item["title"]) and log.get("rank_key", "") in ("", key)
        if not matched:
            kept.append(log)
    if kept != logs:
        storage.save_anti_cheat_logs(plugin, kept)


@lifecycle.rank_locked
def promote_observation(plugin, *, unique="", rank_key="", title="", ranks, rank_history_reader, subscribe_callback):
    """确认订阅成功或已存在后收束观察，失败保留原队列。"""
    if not unique:
        return {"success": False, "message": "缺少观察条目标识"}
    key, history, item = _find_item(plugin, unique, rank_key, ranks, rank_history_reader)
    if item is None:
        return {"success": False, "message": "未找到观察条目"}
    rank_name = next((rank.get("name") for rank in ranks if isinstance(rank, dict) and rank.get("key") == key), "")
    result = subscribe_callback(
        plugin, tmdb_id=item.get("tmdbid") or item.get("tmdb_id"),
        media_type=item.get("media_type") or "", title=item.get("title") or title or "",
        year=item.get("year") or "", bangumi_id=item.get("bangumiid") or item.get("bangumi_id"),
        media_source=item.get("media_source"), media_id=item.get("media_id"), rank_key=key,
        rank_name=item.get("rank_name") or rank_name or key, source_link=item.get("link") or "",
        season=item.get("season"), with_result=True,
    )
    status = result.get("status")
    if status not in ("success", "existing"):
        return {"success": False, "message": result.get("message") or "提前订阅失败"}
    # 订阅回调也可能写入历史，必须重新读取以保留它刚保存的事实。
    _, current_history, current_item = _find_item(plugin, unique, key, ranks, rank_history_reader)
    if current_item is not None:
        history, item = current_history, current_item
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    item["observing"] = False
    if status == "existing":
        item.update(existing=True, existing_at=now, existing_reason="subscribe")
    else:
        item.update(subscribed=True, subscribed_at=now)
    storage.save_rank_history(plugin, key, history)
    _clean_logs(plugin, item, key)
    message = "已提前订阅并移出观察队列" if status == "success" else "订阅已存在，已移出观察队列"
    return {"success": True, "message": message, "status": status}


def _append_keyword(plugin, keyword):
    """按完整行忽略大小写去重，并通过公开入口保存配置。"""
    existing = str(getattr(plugin, "_blacklist_keywords", "") or "")
    if keyword.casefold() in {line.strip().casefold() for line in existing.splitlines()}:
        return
    plugin._blacklist_keywords = existing.rstrip("\r\n") + ("\n" if existing else "") + keyword
    persist = getattr(plugin, "persist_config", None)
    if callable(persist):
        persist()
    elif callable(getattr(plugin, "update_config", None)):
        get_config = getattr(plugin, "get_config", None)
        config = get_config() if callable(get_config) else {}
        plugin.update_config({**(config if isinstance(config, dict) else {}), "blacklist_keywords": plugin._blacklist_keywords})


@lifecycle.rank_locked
def blacklist_observation(
    plugin, *, unique="", rank_key="", title="", keyword="", ranks, rank_history_reader, archive_record_callback,
):
    """保存手动黑名单并归档指定观察项，同时记录真实拦截原因。"""
    clean_keyword = str(keyword or title or "").replace("\r", " ").replace("\n", " ").strip()
    if not clean_keyword:
        return {"success": False, "message": "缺少黑名单关键词"}
    if len(clean_keyword) > 200:
        return {"success": False, "message": "黑名单关键词过长"}
    _append_keyword(plugin, clean_keyword)
    archive_id = ""
    key, history, item = _find_item(plugin, unique, rank_key, ranks, rank_history_reader) if unique else ("", [], None)
    if item is not None:
        now_text = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        item.update(observing=False, observe_deleted=True, observe_deleted_at=now_text,
                    observe_deleted_reason=observation_service.BLACKLIST_REASON)
        record = {**item, "rank_key": key, "title": item.get("title") or title, "reason": observation_service.BLACKLIST_REASON}
        archive = archive_record_callback(plugin, observation_service.OBSERVATION_SOURCE, record, observation_service.OBSERVATION_SOURCE_NAME)
        archive_id = (archive or {}).get("id") or ""
        storage.save_rank_history(plugin, key, history)
        _clean_logs(plugin, record, key)
        observation_service._store_anti_cheat_log(plugin, {
            **record, "detail": f"手动加黑名：{clean_keyword}",
        })
    return {"success": True, "message": f"已将「{clean_keyword}」加入黑名单",
            "keyword": clean_keyword, "archive_id": archive_id}
