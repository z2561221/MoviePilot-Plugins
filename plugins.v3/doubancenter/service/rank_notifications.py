"""榜单观察通知及其宿主通知分类。"""

import datetime
import secrets
import time

from app.schemas.types import MediaSource, MediaType, MessageType, NotificationChannel
from app.sdk.logging import logger
from app.sdk.media import MetaInfo

from ..adapter import notification as notification_adapter
from ..model.identity import identity_payload, recognize_media
from ..model.notification import (
    build_observation_entry_card,
    extract_douban_id,
    extract_imdb_id,
    extract_numeric_id,
    field,
    has_cjk_text,
    is_hotlink_protected_image,
    is_safe_http_url,
    supports_rich_plugin_notice,
)
from ..storage import records as storage
from . import lifecycle

NOTICE_TTL = 7 * 86400


def _extract_names(values, limit: int) -> list[str]:
    """从对象或字典列表中去重提取轻量展示名称。"""
    if not isinstance(values, (list, tuple)):
        return []
    result = []
    seen = set()
    for entry in values:
        name = entry.get("name") if isinstance(entry, dict) else getattr(entry, "name", entry)
        clean = field(name, 48)
        key = clean.casefold()
        if clean and key not in seen:
            seen.add(key)
            result.append(clean)
            if len(result) >= limit:
                break
    return result


def _extract_episode_count(mediainfo, season=None) -> int:
    """优先按目标季号提取季集数，缺失时回退剧集总集数。"""
    if mediainfo is None:
        return 0
    season_info = getattr(mediainfo, "season_info", None)
    if season is not None and isinstance(season_info, (list, tuple)):
        try:
            target = int(season)
        except (TypeError, ValueError):
            target = None
        if target is not None:
            for info in season_info:
                number = info.get("season_number") if isinstance(info, dict) else getattr(info, "season_number", None)
                count = info.get("episode_count") if isinstance(info, dict) else getattr(info, "episode_count", None)
                if number == target and isinstance(count, int) and count > 0:
                    return count
    total = getattr(mediainfo, "number_of_episodes", None)
    if isinstance(total, int) and total > 0:
        return total
    if isinstance(season_info, (list, tuple)) and len(season_info) == 1:
        info = season_info[0]
        count = info.get("episode_count") if isinstance(info, dict) else getattr(info, "episode_count", None)
        if isinstance(count, int) and count > 0:
            return count
    return 0


def _safe_media_url(value) -> str:
    """只返回非防盗链的安全 http(s) 图片地址，过滤易 403 的豆瓣图床。"""
    url = str(value or "").strip()
    if is_safe_http_url(url) and not is_hotlink_protected_image(url):
        return url
    return ""


def _media_image_urls(mediainfo) -> tuple[str, str]:
    """从宿主媒体对象提取安全横版背景图和海报图。"""
    if mediainfo is None:
        return "", ""
    backdrop_getter = getattr(mediainfo, "get_backdrop_image", None)
    poster_getter = getattr(mediainfo, "get_poster_image", None)
    backdrop = _safe_media_url(getattr(mediainfo, "backdrop_path", None))
    if not backdrop and callable(backdrop_getter):
        try:
            backdrop = _safe_media_url(backdrop_getter())
        except (AttributeError, TypeError, ValueError, RuntimeError):
            backdrop = ""
    poster = _safe_media_url(getattr(mediainfo, "poster_path", None))
    if not poster and callable(poster_getter):
        try:
            poster = _safe_media_url(poster_getter())
        except (AttributeError, TypeError, ValueError, RuntimeError):
            poster = ""
    return backdrop, poster


def _collect_media_metadata(mediainfo, *, season=None, raw=None) -> dict:
    """把媒体对象的轻量通知展示信息提取为有界纯数据，不保存对象引用。"""
    data = {}
    if mediainfo is not None:
        backdrop, poster = _media_image_urls(mediainfo)
        if backdrop:
            data["backdrop"] = backdrop
        if poster:
            data["poster"] = poster
        category = field(getattr(mediainfo, "category", None) or getattr(mediainfo, "library_category", None), 60)
        if category:
            data["category"] = category
        imdb_id = extract_imdb_id(getattr(mediainfo, "imdb_id", None))
        if imdb_id:
            data["imdb_id"] = imdb_id
        tmdb_id = extract_numeric_id(getattr(mediainfo, "tmdb_id", None))
        if tmdb_id:
            data["tmdb_id"] = tmdb_id
        douban_id = extract_douban_id(getattr(mediainfo, "douban_id", None))
        if douban_id:
            data["douban_id"] = douban_id
        bangumi_id = extract_numeric_id(getattr(mediainfo, "bangumi_id", None))
        if bangumi_id:
            data["bangumi_id"] = bangumi_id
        vote = getattr(mediainfo, "vote_average", None)
        if isinstance(vote, (int, float)) and not isinstance(vote, bool) and vote > 0:
            data["vote_average"] = round(float(vote), 1)
        episodes = _extract_episode_count(mediainfo, season=season)
        if episodes > 0:
            data["episode_count"] = episodes
        networks = _extract_names(getattr(mediainfo, "networks", None), 2)
        if networks:
            data["networks"] = networks
        genres = _extract_names(getattr(mediainfo, "genres", None), 3)
        if genres:
            data["genres"] = genres
        actors = _extract_names(getattr(mediainfo, "actors", None), 5)
        if actors:
            data["actors"] = actors
        overview = field(getattr(mediainfo, "overview", None), 240)
        if overview:
            data["overview"] = overview
    if isinstance(raw, dict):
        raw_douban = (
            extract_douban_id(raw.get("douban_id"))
            or extract_douban_id(raw.get("doubanid"))
            or extract_douban_id(raw.get("link"))
        )
        if raw_douban and not data.get("douban_id"):
            data["douban_id"] = raw_douban
    return data


def _merge_notice_metadata(target: dict, extra: dict, *, prefer_chinese_genres: bool = False) -> None:
    """将补全得到的展示字段写入目标字典，不覆盖已有安全背景图或更完整文本。"""
    for key in ("backdrop", "poster", "category", "imdb_id", "tmdb_id", "douban_id",
                "bangumi_id", "episode_count", "networks", "actors", "overview"):
        value = extra.get(key)
        if value and not target.get(key):
            target[key] = value
    vote = extra.get("vote_average")
    if isinstance(vote, (int, float)) and vote > 0 and not (
        isinstance(target.get("vote_average"), (int, float)) and target.get("vote_average") > 0
    ):
        target["vote_average"] = vote
    new_genres = extra.get("genres")
    if new_genres:
        current = target.get("genres") or []
        if not current or (
            prefer_chinese_genres
            and any(has_cjk_text(item) for item in new_genres)
            and not any(has_cjk_text(item) for item in current)
        ):
            target["genres"] = new_genres


def _item_tmdb_id(item: dict) -> str:
    """从统一主身份或辅助字段解析 TMDB 编号。"""
    direct = extract_numeric_id(item.get("tmdb_id") or item.get("tmdbid"))
    if direct:
        return direct
    if str(item.get("media_source") or "").strip().lower() == MediaSource.TMDB.value:
        return extract_numeric_id(item.get("media_id"))
    return ""


def _item_douban_id(item: dict) -> str:
    """从豆瓣编号、统一身份或原始链接解析豆瓣条目 ID。"""
    for key in ("douban_id", "doubanid", "link"):
        found = extract_douban_id(item.get(key))
        if found:
            return found
    if str(item.get("media_source") or "").strip().lower() == MediaSource.Douban.value:
        return extract_douban_id(item.get("media_id"))
    return ""


def _item_bangumi_id(item: dict) -> str:
    """从 Bangumi 编号或统一身份解析 Bangumi ID。"""
    direct = extract_numeric_id(item.get("bangumi_id") or item.get("bangumiid"))
    if direct:
        return direct
    if str(item.get("media_source") or "").strip().lower() == MediaSource.Bangumi.value:
        return extract_numeric_id(item.get("media_id"))
    return ""


def _supplement_notice_media(plugin, item: dict) -> dict:
    """发通知前按需只读补查 TMDB 与豆瓣元数据，缺失或异常时静默跳过。"""
    enriched = dict(item or {})
    chain = getattr(plugin, "chain", None)
    if not callable(getattr(chain, "recognize_media", None)):
        return enriched
    mtype = MediaType.MOVIE if str(enriched.get("media_type") or "").lower() in ("movie", "电影") else MediaType.TV
    meta = MetaInfo(str(enriched.get("title") or ""))
    if enriched.get("year"):
        meta.year = str(enriched["year"])
    meta.type = mtype
    season = enriched.get("season")
    if season is not None:
        try:
            meta.begin_season = int(season)
        except (TypeError, ValueError):
            pass

    tmdb_id = _item_tmdb_id(enriched)
    need_tmdb = bool(tmdb_id) and (
        not _safe_media_url(enriched.get("backdrop"))
        or not enriched.get("category")
        or not enriched.get("imdb_id")
        or not enriched.get("actors")
        or (mtype == MediaType.TV and not enriched.get("networks"))
    )
    if need_tmdb:
        try:
            tmdb_media = recognize_media(chain, meta=meta, mtype=mtype, media_source=MediaSource.TMDB, media_id=tmdb_id)
            if tmdb_media is not None:
                _merge_notice_metadata(enriched, _collect_media_metadata(tmdb_media, season=season))
        except (AttributeError, LookupError, OSError, RuntimeError, TypeError, ValueError) as error:
            logger.debug(f"豆瓣中心：待定通知补查 TMDB 元数据跳过（{type(error).__name__}）")

    douban_id = _item_douban_id(enriched)
    current_genres = enriched.get("genres") or []
    need_douban = bool(douban_id) and (
        not enriched.get("overview")
        or not any(has_cjk_text(entry) for entry in current_genres)
        or not enriched.get("actors")
        or not (isinstance(enriched.get("vote_average"), (int, float)) and enriched.get("vote_average") > 0)
    )
    if need_douban:
        try:
            douban_media = recognize_media(
                chain, meta=meta, mtype=mtype, media_source=MediaSource.Douban, media_id=douban_id,
            )
            if douban_media is not None:
                _merge_notice_metadata(
                    enriched, _collect_media_metadata(douban_media, season=season), prefer_chinese_genres=True,
                )
        except (AttributeError, LookupError, OSError, RuntimeError, TypeError, ValueError) as error:
            logger.debug(f"豆瓣中心：待定通知补查豆瓣元数据跳过（{type(error).__name__}）")
    return enriched


def build_observation_card_for_item(plugin, item: dict, *, rank_name: str = "", days=None,
                                    deadline: str = "", link: str = "", supplement: bool = True):
    """按单条观察记录构造宿主同款待定通知卡片，并按需补全双源元数据。"""
    source_item = _supplement_notice_media(plugin, item) if supplement else dict(item or {})
    resolved_days = int(getattr(plugin, "_observe_days", 0) or 0) if days is None else days
    resolved_deadline = deadline or observation_deadline(source_item, resolved_days)
    resolved_rank = rank_name or source_item.get("rank_name") or source_item.get("rank_key") or ""
    cover_image = _safe_media_url(source_item.get("backdrop")) or _safe_media_url(source_item.get("poster"))
    return build_observation_entry_card(
        title=source_item.get("title"),
        year=source_item.get("year") or "",
        season=source_item.get("season"),
        rank_name=resolved_rank,
        media_type=source_item.get("media_type"),
        category=source_item.get("category") or "",
        vote_average=source_item.get("vote_average"),
        episode_count=source_item.get("episode_count"),
        networks=source_item.get("networks") or (),
        genres=source_item.get("genres") or (),
        actors=source_item.get("actors") or (),
        overview=source_item.get("overview") or "",
        image=cover_image,
        douban_id=_item_douban_id(source_item),
        tmdb_id=_item_tmdb_id(source_item),
        imdb_id=extract_imdb_id(source_item.get("imdb_id")),
        bangumi_id=_item_bangumi_id(source_item),
        source_link=source_item.get("link") or "",
        days=resolved_days,
        deadline=resolved_deadline,
        link=link,
    )


def notification_type_options() -> list[dict[str, str]]:
    """仅展示当前宿主实际支持的通知分类。"""
    return [{"title": item.value, "value": item.name} for item in MessageType]


def normalize_notification_type(value) -> str:
    """旧配置和无效分类安全回退到插件通知。"""
    name = str(value or "Plugin").strip()
    return name if name in MessageType.__members__ else "Plugin"


def resolve_notification_type(plugin):
    """把已保存的分类名转成宿主枚举。"""
    return MessageType[normalize_notification_type(getattr(plugin, "_notification_type", "Plugin"))]


def started(plugin, item: dict) -> None:
    """只由真实入观察迁移调用；不能把升级存量当成待发消息。"""
    if getattr(plugin, "_notify", False):
        item["observation_notice"] = {
            "cycle": secrets.token_hex(12), "state": "pending", "created_at": time.time(), "attempted": [],
        }


def enrich_observation(history, unique, rank, raw, mediainfo, meta, *, year, air_date, media_type):
    """保留本轮已识别的身份、季号与通知展示元数据，消息动作不再按标题猜对象。"""
    for item in history:
        if item.get("unique") != unique or not item.get("observing") or item.get("observe_deleted"):
            continue
        season = getattr(meta, "begin_season", None)
        item.update(identity_payload(mediainfo))
        item.update({
            "year": year, "air_date": air_date, "media_type": media_type,
            "rank_key": rank["key"], "rank_name": rank.get("name") or rank["key"],
            "season": season,
        })
        if raw.get("link"):
            item["link"] = raw["link"]
        for key in ("bangumiid", "bangumi_id", "doubanid", "douban_id"):
            if raw.get(key) not in (None, ""):
                item[key] = raw[key]
        _merge_notice_metadata(item, _collect_media_metadata(mediainfo, season=season, raw=raw))
        return


def is_observing(item: dict) -> bool:
    """只允许当前仍在观察的条目产生消息或动作。"""
    return bool(item.get("observing") and not any(item.get(key) for key in (
        "observe_deleted", "observe_dropped_at", "observe_dropped_reason", "subscribed", "subscribed_at", "existing",
    )))


def observation_deadline(item: dict, days: int) -> str:
    """根据已有观察起点计算展示期限，坏日期沿用旧提示。"""
    try:
        start = datetime.datetime.strptime(item["first_seen"], "%Y-%m-%d %H:%M:%S")
        deadline = (start + datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
    except (KeyError, TypeError, ValueError):
        deadline = "以订阅待定区显示为准"
    return deadline


@lifecycle.rank_locked
def send_pending(plugin, rank: dict) -> None:
    """观察已落盘后才尝试发送；一次周期/渠道至多认领一次，不冒充送达回执。"""
    if not getattr(plugin, "_notify", False):
        return
    try:
        _send_pending(plugin, rank)
    except lifecycle.RunStopped:
        raise
    except Exception as error:
        logger.warning(f"豆瓣中心：观察通知未完成（{type(error).__name__}），不影响榜单处理")


def _send_pending(plugin, rank: dict) -> None:
    """逐渠道认领后投递卡片，保留七天期限与原通知分类。"""
    from . import observation_actions

    history = storage.read_rank_history(plugin, rank["key"])
    pending = [item for item in history if isinstance(item, dict) and is_observing(item)
               and (item.get("observation_notice") or {}).get("state") == "pending"]
    if not pending:
        return
    mtype = resolve_notification_type(plugin)
    routes = notification_adapter.destinations(mtype)
    try:
        actor = notification_adapter.telegram_userid() if any(route["type"] == "telegram" for route in routes) else ""
    except Exception:
        actor = ""
    link = notification_adapter.detail_link(plugin)
    for item in pending:
        notice = item["observation_notice"]
        if time.time() - float(notice.get("created_at") or 0) >= NOTICE_TTL:
            notice["state"] = "expired"
            storage.save_rank_history(plugin, rank["key"], history)
            continue
        days = int(getattr(plugin, "_observe_days", 0))
        card = build_observation_card_for_item(
            plugin, item, rank_name=rank.get("name") or rank["key"],
            days=days, deadline=observation_deadline(item, days), link=link,
        )
        failed = False
        for route in routes:
            route_key = f"{route['id']}:{route['name']}"
            if route_key in notice["attempted"]:
                continue
            payload = {
                "source": route["name"], "mtype": mtype,
                "card": card,
            }
            # Telegram 富文本已含卡片入口，宿主会把额外的 link 再附成一个「查看详情」。
            if route["type"] != "telegram" or not supports_rich_plugin_notice():
                payload["link"] = link
            if route["type"] == "telegram" and actor and route["id"]:
                buttons = observation_actions.prepare_buttons(plugin, item, route, actor)
                if buttons:
                    payload.update(channel=NotificationChannel.Telegram, userid=actor,
                                   targets={"telegram_userid": actor}, buttons=buttons)
            # 先认领再投递，进程中断或通道回执不明时不自动重复群发。
            notice["attempted"].append(route_key)
            storage.save_rank_history(plugin, rank["key"], history)
            lifecycle.checkpoint(plugin)
            try:
                notification_adapter.post_card(plugin, **payload)
            except Exception as error:
                failed = True
                logger.warning(f"豆瓣中心：观察通知提交失败（{type(error).__name__}），请检查通知渠道")
        notice["state"] = "failed" if failed else ("submitted" if routes else "unconfigured")
        storage.save_rank_history(plugin, rank["key"], history)
