"""豆瓣中心榜单历史仪表盘服务。"""

from typing import Callable, Dict, List

from ..model.rank import infer_media_type
from ..storage import records as storage
from . import status_radar
from .rank_pipeline import get_rank_definitions
from .rank_subscription import rank_enabled


class _DefaultLimit(int):
    """保留首页签名默认值，同时区分发现页未显式指定的数量。"""


_DEFAULT_LIMIT = _DefaultLimit(5)


def _has_han_text(value: object) -> bool:
    """判断文本中是否包含汉字。"""
    return any("\u4e00" <= char <= "\u9fff" for char in str(value or ""))


def _normalize_display_item(rank_key: str, item: dict) -> dict:
    """在响应副本中纠正旧榜单记录里颠倒的中文标题。"""
    if not isinstance(item, dict):
        return item
    normalized = dict(item)
    if not (item.get("media_type") or item.get("type") or item.get("mtype")):
        kind = infer_media_type({"key": rank_key, "route": item.get("rank_route")}, item)
        if kind != "unknown":
            normalized["media_type"] = kind
    if rank_key == "bangumi":
        return normalized
    title = str(normalized.get("title") or "").strip()
    original_title = str(normalized.get("original_title") or "").strip()
    if original_title and _has_han_text(original_title) and not _has_han_text(title):
        normalized["title"] = original_title
        if title and not normalized.get("tmdb_title"):
            normalized["tmdb_title"] = title
    return normalized


def build_rank_history_response(
    plugin,
    rank_items_reader: Callable[[object, str, int], List[dict]],
    limit: int = _DEFAULT_LIMIT,
    *,
    scope: str = "dashboard",
    rank_keys=None,
    radar_context=None,
) -> Dict[str, Dict[str, List[dict]]]:
    """按首页或发现范围投影榜单，并在副本中添加状态雷达。"""
    if rank_keys is None:
        rank_keys = (_discovery_rank_keys(plugin) if scope == "discovery"
                     else getattr(plugin, "_dashboard_rank_keys", None) or [])
    if scope == "discovery":
        limit = 30 if limit is _DEFAULT_LIMIT else max(1, min(50, int(limit)))
    context = radar_context if radar_context is not None else status_radar.build_radar_context(plugin)
    data = {}
    for key in rank_keys:
        if not key:
            continue
        items = rank_items_reader(plugin, key, limit)
        data[key] = [status_radar.annotate_rank_item(_normalize_display_item(key, item), context)
                     if isinstance(item, dict) else item for item in items]
    return {"data": data}


def _discovery_rank_keys(plugin):
    """按定义顺序并集启用、首页和有历史的榜单，最后保留额外首页键。"""
    dashboard_keys = getattr(plugin, "_dashboard_rank_keys", None) or []
    selected = []
    for rank in get_rank_definitions(plugin):
        key = rank.get("key")
        if key and (rank_enabled(getattr(plugin, "_rank_configs", {}), key)
                    or key in dashboard_keys or storage.read_rank_history(plugin, key)) and key not in selected:
            selected.append(key)
    return list(dict.fromkeys([*selected, *(key for key in dashboard_keys if key)]))
