"""用 MP 本地媒体库、观影档案和订阅记录生成只读榜单状态。"""

from functools import cache

from app.schemas.types import MediaType
from app.sdk.logging import logger

from .. import utils
from ..adapter import subscription_query
from ..adapter.host_media import MediaServerOper
from ..model.folio_record import media_kind
from ..model.identity import identity_from_media, legacy_identity
from ..storage import records as storage


def _normalize(value):
    """统一标题的空白和大小写，不猜测别名。"""
    return " ".join(str(value or "").split()).casefold()


def _titles(item):
    """提取记录明确保存的标题。"""
    return {_normalize(item.get(field)) for field in ("title", "name", "subject_name", "display_title")} - {""}


def _kind(record):
    return media_kind(record.get("media_type") or record.get("type") or record.get("mtype"))


def _record_keys(item, *, folio=False):
    """收集主身份、旧来源身份及有年份的同类型标题键。"""
    if not isinstance(item, dict):
        return set()
    origin = item.get("origin")
    record = {**(origin if isinstance(origin, dict) else {}), **item}
    kind = _kind(record)
    keys = set()
    identities = [(record.get("media_source"), record.get("media_id"))]
    for source, fields in (("themoviedb", ("tmdb_id", "tmdbid")),
                           ("bangumi", ("bangumi_id", "bangumiid")),
                           ("douban", ("douban_id", "doubanid", "subject_id"))):
        identities.extend((source, record.get(field)) for field in fields if record.get(field))
    for source, media_id in identities:
        source, media_id = legacy_identity(media_source=source, media_id=media_id)
        if source and media_id:
            keys.add((kind, str(getattr(source, "value", source)), str(media_id)))
    if folio and keys:
        # 有明确身份的观影记录不能再靠片名命中另一部作品。
        return keys
    year = str(record.get("year") or "").strip()
    for title in _titles(record):
        if year:
            keys.add(("title", kind, title, year))
        elif folio:
            keys.add(("folio_title", kind, title))
    return keys


def _library_lookup():
    """只缓存本次响应中的相同查询，下一次刷新重新读取 MP 索引。"""
    @cache
    def lookup(source, media_id, mtype, title, year, season):
        try:
            return bool(MediaServerOper().exists(
                media_source=source, media_id=media_id, mtype=mtype,
                title=title, year=year, season=season,
            ))
        except Exception as err:
            logger.warning(f"豆瓣中心：榜单媒体库查询失败：{type(err).__name__}")
            return None

    return lookup


def _in_library(item, lookup):
    """MP 负责身份与跨源匹配。缺类型或只有片名时不猜测入库。"""
    kind = _kind(item)
    if kind not in ("tv", "movie") or lookup is None:
        return False
    source, media_id = identity_from_media(item)
    title = str(item.get("title") or "").strip()
    year = str(item.get("year") or "").strip()
    if not (title and year.isdigit() and len(year) == 4):
        title = year = ""
    if not (source and media_id) and not title:
        return False
    season = utils.normalize_season(item.get("season")) if kind == "tv" else None
    mtype = MediaType.TV if kind == "tv" else MediaType.MOVIE
    return lookup(source, media_id, mtype.value, title, year, season) is True


def build_radar_context(plugin) -> dict:
    """每次响应集中读取本地状态，不做逐条媒体识别或外网请求。"""
    context = {"subscribed_keys": set(), "watched_keys": set(), "library_lookup": _library_lookup()}
    # 纯展示测试的最小插件可能没有持久化入口。
    if callable(getattr(plugin, "get_data", None)):
        for record in storage.read_subscribe_records(plugin):
            if isinstance(record, dict) and record.get("status") != "failed":
                context["subscribed_keys"].update(_record_keys(record))
        data = storage.read_folio_data(plugin) or storage.read_folio_data(plugin, plugin_id="DoubanCenter")
        for record in data.values():
            if not isinstance(record, dict):
                continue
            context["watched_keys"].update(_record_keys(record, folio=True))
    context["subscribed_keys"].update(subscription_query.list_active_identities())
    return context


def annotate_rank_item(item: dict, context: dict) -> dict:
    """在条目副本中投影状态，按在库、看过、订阅、观察顺序选择主状态。"""
    annotated = dict(item)
    observing = bool(item.get("observing") and not item.get("observe_deleted")
                     and not item.get("subscribed") and not item.get("subscribed_at"))
    library = _in_library(item, context.get("library_lookup"))
    keys = _record_keys(item)
    watched_keys = context.get("watched_keys", set())
    watched = bool(keys & watched_keys) or any(
        ("folio_title", _kind(item), title) in watched_keys for title in _titles(item)
    )
    subscribed = bool(item.get("subscribed") or item.get("subscribed_at")
                      or (item.get("existing") and item.get("existing_reason") == "subscribe")
                      or keys & context.get("subscribed_keys", set()))
    status = next((name for name, active in (("in_library", library), ("watched", watched),
                  ("subscribed", subscribed), ("observing", observing)) if active), "new")
    annotated.update(is_observing=observing, in_library=library, is_watched=watched,
                     is_subscribed=subscribed, radar_status=status)
    return annotated
