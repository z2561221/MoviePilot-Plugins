"""用本地记录与批量订阅身份生成只读状态雷达。"""

from ..adapter import subscription_query
from ..model.folio_record import media_kind
from ..model.identity import legacy_identity
from ..storage import records as storage


def _normalize(value):
    """统一标题的空白和大小写，不猜测别名。"""
    return " ".join(str(value or "").split()).casefold()


def _titles(item):
    """提取记录明确保存的标题。"""
    return {_normalize(item.get(field)) for field in ("title", "name", "subject_name", "display_title")} - {""}


def _record_keys(item, *, folio=False):
    """收集主身份、旧来源身份及有年份的同类型标题键。"""
    if not isinstance(item, dict):
        return set()
    origin = item.get("origin")
    record = {**(origin if isinstance(origin, dict) else {}), **item}
    keys = set()
    identities = [(record.get("media_source"), record.get("media_id"))]
    for source, fields in (("themoviedb", ("tmdb_id", "tmdbid")),
                           ("bangumi", ("bangumi_id", "bangumiid")),
                           ("douban", ("douban_id", "doubanid", "subject_id"))):
        identities.extend((source, record.get(field)) for field in fields if record.get(field))
    for source, media_id in identities:
        source, media_id = legacy_identity(media_source=source, media_id=media_id)
        if source and media_id:
            keys.add((str(getattr(source, "value", source)), str(media_id)))
    year = str(record.get("year") or "").strip()
    kind = media_kind(record.get("media_type") or record.get("type") or record.get("mtype"))
    for title in _titles(record):
        if year:
            keys.add(("title", kind, title, year))
        elif folio:
            keys.add(("folio_title", title))
    return keys


def build_radar_context(plugin) -> dict:
    """每次响应集中读取本地状态，不做逐条媒体识别或外网请求。"""
    context = {"subscribed_keys": set(), "watched_keys": set(), "library_keys": set()}
    # 纯展示测试的最小插件可能没有持久化入口。
    if callable(getattr(plugin, "get_data", None)):
        for record in storage.read_subscribe_records(plugin):
            if isinstance(record, dict) and record.get("status") != "failed":
                context["subscribed_keys"].update(_record_keys(record))
        data = storage.read_folio_data(plugin) or storage.read_folio_data(plugin, plugin_id="DoubanCenter")
        for record in data.values():
            if not isinstance(record, dict):
                continue
            keys = _record_keys(record, folio=True)
            context["watched_keys"].update(keys)
            origin = record.get("origin") or {}
            if record.get("library_poster") or (isinstance(origin, dict) and origin.get("mediaserver")):
                context["library_keys"].update(keys)
    context["subscribed_keys"].update(subscription_query.list_active_identities())
    return context


def _matches(item, keys):
    """优先精确身份，并兼容缺年份档案明确保存的标题。"""
    candidates = _record_keys(item) | {("folio_title", title) for title in _titles(item)}
    return bool(candidates & keys)


def annotate_rank_item(item: dict, context: dict) -> dict:
    """在条目副本中投影状态，按在库、看过、订阅、观察顺序选择主状态。"""
    annotated = dict(item)
    observing = bool(item.get("observing") and not item.get("observe_deleted")
                     and not item.get("subscribed") and not item.get("subscribed_at"))
    library = bool((item.get("existing") and item.get("existing_reason") not in ("subscribe", ""))
                   or _matches(item, context.get("library_keys", set())))
    watched = _matches(item, context.get("watched_keys", set()))
    subscribed = bool(item.get("subscribed") or item.get("subscribed_at")
                      or (item.get("existing") and item.get("existing_reason") == "subscribe")
                      or _matches(item, context.get("subscribed_keys", set())))
    status = next((name for name, active in (("in_library", library), ("watched", watched),
                  ("subscribed", subscribed), ("observing", observing)) if active), "new")
    annotated.update(is_observing=observing, in_library=library, is_watched=watched,
                     is_subscribed=subscribed, radar_status=status)
    return annotated
