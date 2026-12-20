"""播放事件身份提取、父级缓存、库内分季与完播状态编排。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.schemas.types import MediaSource


def _event_payload_item(event_info, *, _api) -> Mapping:
    """读取播放事件中的原始媒体服务器 Item。"""
    payload = getattr(event_info, "json_object", None)
    if not isinstance(payload, _api.Mapping):
        return {}
    item = payload.get("Item")
    return item if isinstance(item, _api.Mapping) else payload


def _provider_identity(provider_ids: Any, source: MediaSource, *, _api):
    """从原始 ProviderIds 中提取指定来源，绕开宿主单身份优先级。"""
    if not isinstance(provider_ids, _api.Mapping):
        return None, None
    for key in _api._PROVIDER_KEYS.get(source, ()):
        value = provider_ids.get(key)
        if value not in (None, "") and str(value).strip() not in {"", "0"}:
            return source, str(value).strip()
    return None, None


def _provider_id_from_item(item: Mapping, source: MediaSource, *, _api):
    """兼容媒体服务器把父级来源 ID平铺在 Item 中的字段。"""
    source, media_id = _api._provider_identity(item.get("ProviderIds"), source)
    if source and media_id:
        return source, media_id
    names = {
        _api.MediaSource.TMDB: ("TmdbId", "TMDBId", "tmdb_id", "SeriesTmdbId", "SeriesTMDBId"),
        _api.MediaSource.Douban: ("DoubanId", "douban_id", "SeriesDoubanId"),
        _api.MediaSource.Bangumi: ("BangumiId", "bangumi_id", "SeriesBangumiId"),
    }
    for key in names.get(source, ()):
        value = item.get(key)
        if value not in (None, "") and str(value).strip() not in {"", "0"}:
            return source, str(value).strip()
    return None, None


def _event_media_identity(event_info, *, _api):
    """按原始 Douban、TMDB 和稳定来源顺序提取播放事件身份。"""
    item = _api._event_payload_item(event_info)

    # WebhookEventInfo.media_source 可能已被宿主按 TMDB 优先级固定；先读原始
    # ProviderIds，确保真实存在的 Douban ID不会被宿主的单身份适配器遮蔽。
    source, media_id = _api._provider_id_from_item(item, _api.MediaSource.Douban)
    if source and media_id:
        return source, media_id

    direct_source, direct_id = _api.legacy_identity(
        media_source=getattr(event_info, "media_source", None),
        media_id=getattr(event_info, "media_id", None),
    )
    if direct_source == _api.MediaSource.Douban and direct_id:
        return direct_source, direct_id
    if direct_source == _api.MediaSource.TMDB and direct_id:
        return direct_source, direct_id

    # 路径标签通常是整理时写入的主 TMDB ID，优先于 Episode 的 TVDB/IMDb。
    path = str(getattr(event_info, "item_path", None) or item.get("Path") or "")
    match = _api.re.search(r"(?i)(?:\[|\b)tmdbid\s*[:=]\s*(\d+)", path)
    if match:
        return _api.legacy_identity(tmdb_id=match.group(1))

    source, media_id = _api._provider_id_from_item(item, _api.MediaSource.TMDB)
    if source and media_id:
        return source, media_id

    # 保留宿主已选的其它稳定来源，最后才使用其固定优先级结果。
    if direct_source and direct_id:
        return direct_source, direct_id
    source, media_id = _api.MediaServerIdentityHelper.from_provider_ids(item.get("ProviderIds"))
    if source and media_id:
        return source, media_id
    return None, None


def _series_payload_item(event_info, *, _api) -> Mapping:
    """读取 Webhook 中可能携带的父级 Series 对象。"""
    item = _api._event_payload_item(event_info)
    for key in ("Series", "SeriesItem", "Parent", "SeriesInfo"):
        candidate = item.get(key)
        if isinstance(candidate, _api.Mapping):
            return candidate
    return {}


def _server_names_for_event(event_info, *, _api) -> list[str]:
    """返回查询父级 Series 时可尝试的媒体服务器名称。"""
    payload = getattr(event_info, "json_object", None)
    names = [
        getattr(event_info, "server_name", None),
        payload.get("ServerName") if isinstance(payload, _api.Mapping) else None,
        payload.get("source") if isinstance(payload, _api.Mapping) else None,
    ]
    try:
        names.extend(_api.MediaServerHelper().get_services().keys())
    except Exception:
        pass
    result = []
    for name in names:
        value = str(name or "").strip()
        if value and value not in result:
            result.append(value)
    return result


def _series_context(plugin, event_info, *, _api) -> dict:
    """取得父级 Series 的标题、首播年份和媒体身份。"""
    item = _api._event_payload_item(event_info)
    parent = _api._series_payload_item(event_info)
    title = (
        parent.get("Name") or parent.get("name") or item.get("SeriesName")
        or item.get("SeriesNamePrimary") or ""
    )
    year = (
        parent.get("ProductionYear") or parent.get("Year") or parent.get("year")
        or item.get("SeriesProductionYear") or item.get("SeriesYear")
    )
    source, media_id = _api._provider_id_from_item(parent, _api.MediaSource.Douban)
    if not source:
        source, media_id = _api._provider_id_from_item(parent, _api.MediaSource.TMDB)
    if not source:
        source, media_id = _api._provider_id_from_item(parent, _api.MediaSource.Bangumi)

    series_id = getattr(event_info, "item_id", None) or item.get("SeriesId")
    if series_id:
        cached = _load_series_context(plugin, event_info, series_id, _api=_api)
        if cached:
            title = _api._value_from_mapping(cached, "title", "name") or title
            year = _api._value_from_mapping(cached, "year", "first_air_date", "release_date") or year
            if isinstance(year, str):
                year_match = _api.re.search(r"(?:19|20)\d{2}", year)
                year = year_match.group(0) if year_match else year
            cached_source, cached_id = _api.identity_from_media(cached)
            if cached_source and cached_id and source != _api.MediaSource.Douban:
                source, media_id = cached_source, cached_id

    if isinstance(year, str):
        year_match = _api.re.search(r"(?:19|20)\d{2}", year)
        year = year_match.group(0) if year_match else year
    return {
        "title": str(title or "").strip(),
        "year": str(year or "").strip(),
        "media_source": source,
        "media_id": media_id,
    }


def _process_tv_show(self, event_info, processed: dict, played: bool=False, *, _api):
    '按播放事件核验剧集季并推进观影状态。'
    context = _api._series_context(self, event_info)
    item_name = str(getattr(event_info, "item_name", None) or "")
    idx = item_name.find(" S")
    title = context["title"] or (item_name[:idx] if idx >= 0 else item_name)
    season_id, episode_id = map(int, [event_info.season_id, event_info.episode_id])
    media_source = context.get("media_source")
    media_id = context.get("media_id")
    if not media_source or not media_id:
        media_source, media_id = _api._event_media_identity(event_info)
    if not played:
        _api.logger.info(f"开始播放 {title} 第{season_id}季 第{episode_id}集")
    meta = _api.MetaInfo(title)
    meta.begin_season = season_id
    meta.type = _api.MediaType("电视剧")
    if context.get("year"):
        meta.year = context["year"]
    mediainfo = _api._recognize_media(meta, media_source=media_source, media_id=media_id)
    if mediainfo and not _api._recognized_media_matches_meta(mediainfo, meta):
        _api.logger.warning(
            f"父级 Series 识别结果年份不匹配：{title} {meta.year} -> "
            f"{getattr(mediainfo, 'title', '')} {getattr(mediainfo, 'year', '')}"
        )
        mediainfo = None
    if not mediainfo:
        _api.logger.warning(f'标题：{title}，媒体身份：{media_source}/{media_id}，尝试仅使用标题识别')
        meta.tmdbid = None
        mediainfo = _api._recognize_title_media(meta)
        if not mediainfo:
            _api.logger.error('仍然未识别到媒体信息')
            return
    origin = _api._playback_origin(mediainfo, "TV", season_id)
    library_context = _api.folio_library.playback_context(event_info)
    origin = _bind_playback_library(self, origin, library_context, event_info, processed, played, title, _api=_api)
    if origin is None:
        return
    if episode_id < 2 and self._folio_first:
        _api.logger.info("已记录首次播放时间，第1集活动不同步到豆瓣档案")
        return
    episodes = mediainfo.seasons.get(season_id, mediainfo.seasons.get(str(season_id), []))
    if library_context:
        episodes = origin["library_season"]["episode_numbers"]
    title = _api.utils.format_title(title, season_id)
    # 开始播放末集只证明在看；缺少库内上下文也不能绕过明确已看事件。
    finished = bool(episodes) and episode_id == max(episodes)
    status = "collect" if finished and played else "do"
    _, previous = _api.folio_record.find_record(processed, origin, title)
    if (_api.folio_record.origin_key(previous.get("origin") or {}) == _api.folio_record.origin_key(origin)
            and _api.folio_record.already_synced(previous, status)):
        _api.logger.info(f"{title} 相同播放身份已同步，不重复处理")
        return
    if _api._sync_to_douban(self, title, status, event_info.item_type, processed, mediainfo, origin=origin):
        _retry_waiting_playback(self, processed, _api=_api)


def _process_movie(self, event_info, processed: dict, played: bool=False, *, _api):
    '识别电影播放身份；开始时同步在看，明确完播后再推进看过。'
    title = event_info.item_name
    if not played:
        _api.logger.info(f"开始播放 {title}")
    meta = _api.MetaInfo(title)
    meta.type = _api.MediaType("电影")
    media_source, media_id = _api._event_media_identity(event_info)
    mediainfo = _api._recognize_media(meta, media_source=media_source, media_id=media_id)
    if not mediainfo:
        _api.logger.warning(f'标题：{title}，媒体身份：{media_source}/{media_id}，尝试仅使用标题识别')
        meta.tmdbid = None
        mediainfo = _api._recognize_media(meta)
        if not mediainfo:
            _api.logger.error('仍然未识别到媒体信息')
            return
    origin = _api._playback_origin(mediainfo, "MOV")
    library_context = _api.folio_library.playback_context(event_info)
    if library_context:
        origin["mediaserver"] = library_context
    _, previous = _api.folio_record.find_record(processed, origin, title)
    status = "collect" if played else "do"
    if _api.folio_record.already_synced(previous, status):
        _api.logger.info(f"{title} 已同步到豆瓣{('看过' if status == 'collect' else '在看')}，不重复处理")
        return
    _api._sync_to_douban(self, title, status, event_info.item_type, processed, mediainfo, origin=origin)


def _playback_origin(mediainfo, media_type: str, season=None, *, _api) -> dict:
    """保存播放器实际使用的媒体身份、季号和剧集组。"""
    source, media_id = _api.identity_from_media(mediainfo)
    return {
        "media_source": getattr(source, "value", source) or "",
        "media_id": str(media_id or ""),
        "type": _api.folio_record.media_kind(media_type),
        "season": season,
        "episode_group": str(getattr(mediainfo, "episode_group", None) or ""),
    }


def _load_series_context(plugin, event_info, series_id, *, _api):
    """读取父剧缓存，过期时查询宿主并按原期限发布结果。"""
    cache = getattr(plugin, _api.FOLIO_SERIES_CACHE_KEY, None)
    if not isinstance(cache, dict):
        cache = {}
        setattr(plugin, _api.FOLIO_SERIES_CACHE_KEY, cache)
    now = _api.time.monotonic()
    for key, entry in list(cache.items()):
        if not isinstance(entry, tuple) or len(entry) != 2 or entry[0] <= now:
            cache.pop(key, None)
    server_names = _api._server_names_for_event(event_info)
    cache_key = (tuple(server_names), str(series_id))
    entry = cache.get(cache_key)
    cached = entry[1] if entry is not None else None
    if cached is None:
        cached = None
        try:
            chain = _api.MediaServerChain()
            for server in server_names:
                result = chain.iteminfo(server=server, item_id=str(series_id))
                _api.lifecycle.checkpoint(plugin)
                if result:
                    cached_source, cached_id = _api.identity_from_media(result)
                    cached = {
                        "title": _api._value_from_mapping(result, "title", "name"),
                        "year": _api._value_from_mapping(result, "year", "first_air_date", "release_date"),
                        "media_source": cached_source,
                        "media_id": cached_id,
                    }
                    break
        except _api.lifecycle.RunStopped:
            raise
        except Exception as err:
            _api.logger.debug(f"查询父级 Series 失败 {series_id}：{err}")
        _api.lifecycle.checkpoint(plugin)
        while len(cache) >= _api.FOLIO_SERIES_CACHE_LIMIT:
            cache.pop(next(iter(cache)))
        ttl = _api.FOLIO_SERIES_CACHE_SECONDS if cached else _api.FOLIO_SERIES_MISS_CACHE_SECONDS
        cache[cache_key] = (_api.time.monotonic() + ttl, cached or {})
    return cached


def _retry_waiting_playback(self, processed, *, _api):
    """新条目同步成功后，仅重试已经到期的等待记录。"""
    self._wait_process = _api.storage.read_folio_wait(self)
    due = [(key, value) for key, value in self._wait_process.items()
           if _api.folio_retry.is_due(value, value.get("origin") or {}, value["status"])]
    if due:
        _api.logger.info(f"尝试同步之前同步失败的条目，本轮到期 {len(due)} 条")
    for k, v in due:
        retry_title = v.get("display_title") or v.get("subject_name") or k
        _api.logger.info(f"尝试同步: {retry_title}")
        _api._sync_to_douban(self, retry_title, v["status"], v["type"], processed, None, origin=v.get("origin"))


def _bind_playback_library(self, origin, library_context, event_info, processed, played, title, *, _api):
    """绑定真实库内季并记录播放时间，核验失败时暂停同步。"""
    noted_library_time = False
    if library_context:
        origin["mediaserver"] = library_context
        if _api.folio_record.library_key(origin):
            _api.folio_watch.observe(self, origin, event_info, processed, played=played)
            noted_library_time = True
        library = _api.folio_library.load_season(self, origin)
        if not library:
            origin["library_season"] = {}
            wait_key, _ = _api.folio_record.find_record(self._wait_process or {}, origin, title)
            _api._save_waiting_playback(self, wait_key, title, "do", event_info.item_type, origin,
                                   {"resolved": False, "reason": "实际媒体库分季暂不可核验"})
            return
        origin = _api.folio_library.bind_season(origin, library)
    if not noted_library_time:
        _api.folio_watch.observe(self, origin, event_info, processed, played=played)
    return origin
