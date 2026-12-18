"""豆瓣中心观察期服务。"""

import datetime
import sys
from typing import Callable, List, Optional, Set

from app.sdk.logging import logger

from ..model import rank as rank_model
from ..storage import records as storage
from . import archive as archive_service
from . import lifecycle, observation_logs, observation_query, rank_notifications
from .observation_metadata import enrich_log_metadata, media_snapshot

# 显式保留拆分前的公开导出及历史依赖替换点。
__all__ = [
    'BLACKLIST_REASON', 'DETAIL_OVERFLOW_REASON', 'DETAIL_SECTION_LIMIT', 'LEGACY_REASON_MAP', 'OBSERVATION_SOURCE', 'OBSERVATION_SOURCE_NAME',
    'OBSERVE_DONE_REASON', 'OBSERVE_DROPPED_DETAIL', 'OBSERVE_DROPPED_REASON', 'OBSERVE_START_REASON', 'OBSERVE_WAIT_REASON', 'Callable',
    'List', 'Optional', 'Set', 'append_observation_completion_logs', 'archive_service', 'archived_completion_titles',
    'check_observe', 'cleanup_observe_logs', 'datetime', 'dedupe_anti_cheat_logs', 'default_observe_rank_keys', 'delete_anti_cheat_log',
    'delete_observation', 'drop_stale_observations', 'enrich_log_metadata', 'finished_observation_titles', 'lifecycle', 'list_anti_cheat_logs',
    'log_anti_cheat', 'logger', 'media_snapshot', 'normalize_log_reason', 'normalize_log_record', 'observation_completion_log',
    'observation_dropped_log', 'observed_item_subscription_exists', 'pending_observations', 'rank_model', 'rank_notifications', 'rank_observe_enabled',
    'reconcile_anti_cheat_logs', 'storage',
]


DETAIL_SECTION_LIMIT = 5
DETAIL_OVERFLOW_REASON = "超过详情页显示上限归档"
OBSERVATION_SOURCE = "observation"
OBSERVATION_SOURCE_NAME = "观察队列"
BLACKLIST_REASON = "黑名拦截"
OBSERVE_START_REASON = "开始观察"
OBSERVE_WAIT_REASON = "继续观察"
OBSERVE_DONE_REASON = "观察完成"
OBSERVE_DROPPED_REASON = "跌出榜单"
OBSERVE_DROPPED_DETAIL = "跌出当前自动订阅候选"
LEGACY_REASON_MAP = {
    "黑名单关键词": BLACKLIST_REASON,
    "观察期首次记录": OBSERVE_START_REASON,
    "观察期未满": OBSERVE_WAIT_REASON,
    "观察期完成": OBSERVE_DONE_REASON,
}


def normalize_log_reason(reason: str = "") -> str:
    '将旧版观察日志状态归一为四字状态。'
    return observation_logs.normalize_log_reason(reason, _api=sys.modules[__name__])


def normalize_log_record(record: dict) -> dict:
    '复制并归一化观察日志记录的状态字段。'
    return observation_logs.normalize_log_record(record, _api=sys.modules[__name__])


def log_anti_cheat(plugin, reason: str, title: str, detail: str = "", link: str = "") -> None:
    """记录订阅过滤与观察期日志。"""
    _store_anti_cheat_log(plugin, {"reason": reason, "title": title, "detail": detail, "link": link})


def _log_observation(plugin, reason: str, item: dict, detail: str) -> None:
    """观察状态变化时把媒体快照与日志事实一起保存。"""
    _store_anti_cheat_log(plugin, {
        **media_snapshot(item), "reason": reason,
        "title": item.get("title") or item.get("unique") or "", "detail": detail,
    })


def _store_anti_cheat_log(plugin, record: dict) -> None:
    '合并同一日志事实，并保留已知的媒体信息。'
    return observation_logs._store_anti_cheat_log(plugin, record, _api=sys.modules[__name__])


def cleanup_observe_logs(plugin, title: str = "", unique: str = "") -> None:
    '订阅成功后清理对应条目的观察期日志。'
    return observation_logs.cleanup_observe_logs(plugin, title, unique, _api=sys.modules[__name__])


def default_observe_rank_keys() -> List[str]:
    """返回默认启用观察期的波动榜单。"""
    return rank_model.default_observe_rank_keys()


def rank_observe_enabled(plugin, rank_key: str = "") -> bool:
    """判断指定榜单是否启用观察期。"""
    if int(getattr(plugin, "_observe_days", 0) or 0) <= 0:
        return False
    selected = getattr(plugin, "_observe_rank_keys", None)
    if selected is None:
        selected = default_observe_rank_keys()
    if not isinstance(selected, (list, tuple, set)):
        return False
    selected_keys = {str(item) for item in selected if str(item)}
    if not rank_key:
        return bool(selected_keys)
    return str(rank_key) in selected_keys


def observed_item_subscription_exists(
    item: dict,
    rank_key: str = "",
    *,
    media_chain_factory=None,
    subscribe_chain_factory=None,
    media_type_enum=None,
    meta_factory=None,
) -> bool:
    """检查观察队列条目是否已经存在订阅。"""
    title = str((item or {}).get("title") or "")
    if not title:
        return False
    try:
        if media_type_enum is None:
            from app.schemas.types import MediaType as media_type_enum
        if meta_factory is None:
            from app.sdk.media import MetaInfo as meta_factory
        if media_chain_factory is None:
            from ..adapter.host_media import MediaChain
            media_chain_factory = MediaChain
        if subscribe_chain_factory is None:
            from ..adapter.host_media import SubscribeChain
            subscribe_chain_factory = SubscribeChain

        raw_type = str((item or {}).get("mtype") or (item or {}).get("media_type") or "").lower()
        if raw_type in ("movie", "电影") or rank_key == "movie_weekly":
            media_type = media_type_enum.MOVIE
        else:
            media_type = media_type_enum.TV
        meta = meta_factory(title)
        year = (item or {}).get("year") or ""
        if year:
            meta.year = str(year)
        meta.type = media_type
        mediainfo = media_chain_factory().recognize_media(meta=meta, mtype=media_type)
        if not mediainfo:
            return False
        return bool(subscribe_chain_factory().exists(mediainfo=mediainfo, meta=meta))
    except Exception:
        return False


def check_observe(plugin, unique: str, history: List[dict], title: str = "", rank_key: str = "") -> bool:
    """条目仍处于观察期内时返回 True。"""
    if rank_key and not rank_observe_enabled(plugin, rank_key):
        return False
    days = int(plugin._observe_days or 0)
    if days <= 0:
        return False
    now = datetime.datetime.now()
    for item in history:
        if item.get("unique") != unique:
            continue
        was_observing = bool(item.get("observing"))
        if item.get("observe_deleted"):
            logger.info(f"豆瓣中心：条目《{item.get('title') or title or unique}》已从观察队列删除，跳过订阅")
            return True
        if item.get("observe_dropped_at") or item.get("observe_dropped_reason") == OBSERVE_DROPPED_REASON:
            observed_at = now.strftime("%Y-%m-%d %H:%M:%S")
            item["time"] = observed_at
            item["first_seen"] = observed_at
            item["observing"] = True
            item.pop("observe_dropped_at", None)
            item.pop("observe_dropped_reason", None)
            item.pop("observe_dropped_detail", None)
            logger.info(f"豆瓣中心：条目《{item.get('title') or title or unique}》重新进入观察期（0/{days} 天），跳过订阅")
            rank_notifications.started(plugin, item)
            _log_observation(plugin, OBSERVE_START_REASON, item, f"需要观察 {days} 天")
            return True
        first_seen = item.get("first_seen") or item.get("time", "")
        if first_seen:
            try:
                first_seen_at = datetime.datetime.strptime(first_seen, "%Y-%m-%d %H:%M:%S")
                elapsed = (now - first_seen_at).days
                if elapsed < days:
                    item["first_seen"] = first_seen
                    item["observing"] = True
                    if not was_observing:
                        rank_notifications.started(plugin, item)
                    logger.info(f"豆瓣中心：条目《{item.get('title')}》观察期未满（{elapsed}/{days} 天），跳过订阅")
                    _log_observation(plugin, OBSERVE_WAIT_REASON, item,
                                     f"已过 {elapsed} 天，需要 {days} 天")
                    return True
                logger.info(f"豆瓣中心：条目《{item.get('title') or title or unique}》观察期已满（{elapsed}/{days} 天），继续订阅")
                _log_observation(plugin, OBSERVE_DONE_REASON, item,
                                 f"已过 {elapsed} 天，达到 {days} 天")
                return False
            except Exception:
                pass
        item["time"] = now.strftime("%Y-%m-%d %H:%M:%S")
        item["first_seen"] = item["time"]
        item["observing"] = True
        if not was_observing:
            rank_notifications.started(plugin, item)
        return True
    observed_at = now.strftime("%Y-%m-%d %H:%M:%S")
    history.append({
        "title": title or unique,
        "time": observed_at,
        "first_seen": observed_at,
        "unique": unique,
        "rank_key": rank_key,
        "observing": True,
    })
    logger.info(f"豆瓣中心：条目《{title or unique}》首次进入观察期（0/{days} 天），跳过订阅")
    rank_notifications.started(plugin, history[-1])
    _log_observation(plugin, OBSERVE_START_REASON, history[-1], f"需要观察 {days} 天")
    return True


def pending_observations(
    plugin,
    *,
    ranks: list,
    rank_history_reader: Callable[[object, str], list],
    item_existing_subscription_checker: Callable[[dict], bool],
    observed_subscription_exists_checker: Callable[..., bool],
    archive_record_callback: Callable[..., Optional[dict]],
    now: Optional[datetime.datetime] = None,
    limit: int = DETAIL_SECTION_LIMIT,
    read_only: bool = False,
) -> dict:
    '获取观察期内等待自动订阅的榜单条目；只读模式不识别或写入。'
    return observation_query.pending_observations(plugin, ranks=ranks, rank_history_reader=rank_history_reader, item_existing_subscription_checker=item_existing_subscription_checker, observed_subscription_exists_checker=observed_subscription_exists_checker, archive_record_callback=archive_record_callback, now=now, limit=limit, read_only=read_only, _api=sys.modules[__name__])


@lifecycle.rank_locked
def delete_observation(
    plugin,
    *,
    unique: str = "",
    rank_key: str = "",
    title: str = "",
    ranks: list,
    rank_history_reader: Callable[[object, str], list],
    archive_record_callback: Callable[..., Optional[dict]],
    now: Optional[datetime.datetime] = None,
) -> dict:
    """从观察队列删除条目，并标记为已忽略以避免再次自动进入队列。"""
    if not unique:
        return {"success": False, "message": "缺少观察条目标识"}
    rank_keys = [rank_key] if rank_key else [rank.get("key") for rank in ranks if isinstance(rank, dict)]
    now_text = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    for key in rank_keys:
        key = str(key or "")
        if not key:
            continue
        history = rank_history_reader(plugin, key)
        record = None
        for item in history:
            if not isinstance(item, dict) or item.get("unique") != unique:
                continue
            item["observing"] = False
            item["observe_deleted"] = True
            item["observe_deleted_at"] = now_text
            if title:
                item["title"] = item.get("title") or title
            record = dict(item)
            record["rank_key"] = key
            break
        if record is None:
            continue
        archive = archive_record_callback(plugin, OBSERVATION_SOURCE, record, OBSERVATION_SOURCE_NAME)
        storage.save_rank_history(plugin, key, history)
        return {"success": True, "message": "已归档观察条目", "archive_id": archive.get("id") if archive else ""}
    return {"success": False, "message": "未找到观察条目"}


def delete_anti_cheat_log(
    plugin,
    *,
    time: str = "",
    title: str = "",
    reason: str = "",
    archive_record_callback: Callable[..., Optional[dict]],
) -> dict:
    '删除一条观察日志记录并写入归档。'
    return observation_query.delete_anti_cheat_log(plugin, time=time, title=title, reason=reason, archive_record_callback=archive_record_callback, _api=sys.modules[__name__])


def archived_completion_titles(plugin) -> Set[str]:
    '收集已经归档的观察完成日志标题。'
    return observation_query.archived_completion_titles(plugin, _api=sys.modules[__name__])


def list_anti_cheat_logs(
    plugin,
    *,
    ranks: list,
    existing_subscription_checker: Callable[[dict], bool],
    limit: int = DETAIL_SECTION_LIMIT,
    read_only: bool = False,
) -> dict:
    '返回观察日志列表；只读模式仅在内存中修正、去重和截断。'
    return observation_query.list_anti_cheat_logs(plugin, ranks=ranks, existing_subscription_checker=existing_subscription_checker, limit=limit, read_only=read_only, _api=sys.modules[__name__])


def _limit_anti_cheat_logs_for_display(logs: list, limit: int) -> list:
    '按黑名与观察两类分别保留最新展示记录，不修改持久化数据。'
    return observation_query._limit_anti_cheat_logs_for_display(logs, limit, _api=sys.modules[__name__])


def dedupe_anti_cheat_logs(logs: list) -> tuple:
    '按原因、标题和详情合并观察日志。'
    return observation_logs.dedupe_anti_cheat_logs(logs, _api=sys.modules[__name__])


def finished_observation_titles(
    *,
    subscribe_records: list,
    ranks: list,
    existing_subscription_checker: Callable[[dict], bool],
) -> Set[str]:
    '收集已经结束观察的条目标题，用于清理观察日志。'
    return observation_logs.finished_observation_titles(subscribe_records=subscribe_records, ranks=ranks, existing_subscription_checker=existing_subscription_checker, _api=sys.modules[__name__])


def observation_completion_log(item: dict, rank: dict) -> Optional[dict]:
    '从榜单历史构造观察完成日志。'
    return observation_logs.observation_completion_log(item, rank, _api=sys.modules[__name__])


def observation_dropped_log(item: dict, rank: dict) -> Optional[dict]:
    '从榜单历史构造跌出榜单日志。'
    return observation_logs.observation_dropped_log(item, rank, _api=sys.modules[__name__])


def append_observation_completion_logs(
    logs: list,
    *,
    ranks: list,
    archived_completion_titles: Set[str],
) -> tuple:
    '补齐已订阅观察条目的观察完成日志。'
    return observation_logs.append_observation_completion_logs(logs, ranks=ranks, archived_completion_titles=archived_completion_titles, _api=sys.modules[__name__])


def reconcile_anti_cheat_logs(
    logs: list,
    *,
    subscribe_records: list,
    ranks: list,
    archived_completion_titles: Set[str],
    existing_subscription_checker: Callable[[dict], bool],
) -> tuple:
    '合并并清理已经结束观察项的观察日志。'
    return observation_logs.reconcile_anti_cheat_logs(logs, subscribe_records=subscribe_records, ranks=ranks, archived_completion_titles=archived_completion_titles, existing_subscription_checker=existing_subscription_checker, _api=sys.modules[__name__])


def drop_stale_observations(history: List[dict], current_candidates: set) -> None:
    """将已跌出当前候选窗口的观察条目标记为结束。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for item in history:
        if not isinstance(item, dict):
            continue
        if not item.get("observing") or item.get("subscribed") or item.get("existing") or item.get("observe_deleted"):
            continue
        unique = item.get("unique")
        if unique and unique not in current_candidates:
            item["observing"] = False
            item["observe_dropped_at"] = now
            item["observe_dropped_reason"] = OBSERVE_DROPPED_REASON
            item["observe_dropped_detail"] = OBSERVE_DROPPED_DETAIL
