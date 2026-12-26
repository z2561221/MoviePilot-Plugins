"""榜单候选媒体类型、识别入参与海报展示辅助。"""

from __future__ import annotations

from app.sdk.media import MetaInfo


def _snapshot_media_type(rd: dict, item: dict, entry: dict, mediainfo=None, *, _api):
    """根据快照条目生成 MoviePilot 媒体类型。"""
    mtype = _api._resolved_media_type_name(rd, item, mediainfo)
    if str((entry or {}).get("media_type") or "").lower() in ("movie", "tv"):
        mtype = str(entry.get("media_type")).lower()
    return _api.MediaType.MOVIE if mtype == "movie" else _api.MediaType.TV


def _snapshot_meta(item: dict, entry: dict, media_type, *, _api) -> MetaInfo:
    """根据快照条目生成订阅所需的 MetaInfo。"""
    title = str((item or {}).get("title") or (entry or {}).get("original_title") or (entry or {}).get("title") or "")
    meta = _api.MetaInfo(title)
    year = (item or {}).get("year") or (entry or {}).get("year")
    if year:
        meta.year = str(year)
    meta.type = media_type
    season = _api.utils.normalize_season((entry or {}).get("season"))
    if season is None:
        season = (item or {}).get("season")
    meta.begin_season = _api.utils.resolve_media_season(
        meta,
        season=season,
        titles=((entry or {}).get("original_title"), (entry or {}).get("title")),
    )
    return meta


def _snapshot_poster(mediainfo, entry: dict, *, _api) -> str:
    """从识别结果或榜单快照中提取海报地址。"""
    try:
        return mediainfo.get_poster_image() or (entry or {}).get("poster")
    except Exception:
        return (entry or {}).get("poster")


def _record_snapshot_subscription(rd, coming, result_lines, history, history_index,
                                  title, display_title, year, air_date, link, mediainfo,
                                  entry, unique, mtype, meta, wish, *, _api):
    """记录成功订阅的榜单历史，并按原渠道输出本轮结果。"""
    cn_title = mediainfo.title or title
    subscribed_at = _api.datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = {"title": display_title if not coming and rd["key"] == "bangumi" else cn_title,
              "year": year, "air_date": air_date, "link": link, "tmdbid": mediainfo.tmdb_id,
              "poster": _api._snapshot_poster(mediainfo, entry), "time": subscribed_at,
              "unique": unique, "subscribed": True, "subscribed_at": subscribed_at,
              "rank_key": rd["key"], "rank_name": rd["name"], "media_type": mtype, "season": meta.begin_season}
    if coming:
        record["wish_count"] = wish
    else:
        record["tmdb_title"] = entry.get("tmdb_title") or getattr(mediainfo, "title", None) or ""
    _api._record_history_item(history, record)
    history_index[unique] = {"subscribed": True, "subscribed_at": subscribed_at}
    if result_lines is not None:
        result_lines.append(f"- 已订阅《{cn_title}》")
    else:
        _api.logger.info(f"豆瓣中心：[{rd['name']}] 已订阅《{cn_title}》")
