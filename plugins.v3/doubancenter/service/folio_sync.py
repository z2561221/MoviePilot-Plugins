"""观影同步身份门禁、重试决策与成功失败落盘。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations


def _validated_playback_subject(title, mediainfo, origin, previous, waiting, *, _api):
    """已核验的季身份可复用，否则先执行严格分季匹配。"""
    for record in (previous, waiting):
        if (record.get("identity_status") == "verified"
                and (not _api.folio_record.library_key(origin) or record.get("identity_scope") == "library_season")
                and _api.folio_record.origin_key(record.get("origin") or {}) == _api.folio_record.origin_key(origin)
                and record.get("subject_id")):
            return {
                "resolved": True, "subject_id": str(record["subject_id"]),
                "subject_name": record.get("subject_name") or title,
                "poster_path": record.get("poster_path") or (record.get("season_facts") or {}).get("poster_path") or "",
                 "identity_scope": record.get("identity_scope") or "season",
                "related_subjects": record.get("related_subjects") or [],
                "facts": record.get("season_facts") or {},
            }
    try:
        chain = _api.MediaChain()
        if mediainfo is None:
            mediainfo = _api.folio_media.load_playback_media(chain, origin, title)
        if mediainfo is None:
            return {"resolved": False, "reason": "缺少可核验的原始播放媒体"}
        return _api.folio_media.resolve_tv_subject(chain, mediainfo, origin)
    except (_api.folio_media.FolioLookupError, ValueError, TypeError, AttributeError) as err:
        _api.logger.warning(f"{title} 分季媒体查询失败：{type(err).__name__}", exc_info=True)
        return {"resolved": False, "reason": "分季媒体查询失败，等待后续重试"}


def _save_waiting_playback(self, key, title, status, media_type, origin, verified, poster='', *, _api):
    """按播放身份保留待重试项，不让后来的在看事件覆盖看过状态。"""
    self._wait_process = self._wait_process or {}
    previous = self._wait_process.get(key) or {}
    record = {
        **previous, "display_title": title,
        "status": "collect" if previous.get("status") == "collect" else status,
        "type": media_type,
    }
    if origin:
        record["origin"] = dict(origin)
    if verified:
        record["identity_status"] = "verified" if verified.get("resolved") else "unresolved"
        record["identity_reason"] = verified.get("reason") or ""
        record["season_facts"] = verified.get("facts") or {}
        if not verified.get("resolved"):
            _api.folio_retry.defer(record, previous)
    if verified.get("resolved"):
        record.update({
            "subject_id": str(verified["subject_id"]),
            "subject_name": verified["subject_name"],
            "media_source": _api.MediaSource.Douban.value,
            "media_id": str(verified["subject_id"]),
            "identity_scope": verified["identity_scope"], "poster_path": poster,
        })
    self._wait_process[key] = record
    _api.storage.save_folio_wait(self, self._wait_process)


def _sync_to_douban(
    self, title: str, status: str, mediaType: str, processed: dict, mediainfo=None, *, origin=None, _api,
) -> bool:
    """按播放身份核验并同步，未确认的剧集季禁止写入豆瓣。"""
    prepared = _prepare_sync(self, title, status, mediaType, processed, mediainfo, origin, _api=_api)
    if isinstance(prepared, bool):
        return prepared
    is_tv, origin, record_key, previous, wait_key, waiting, status = prepared
    _api.logger.info(f"开始尝试获取 {title} 豆瓣id")
    dh = _api._create_douban_api(self)
    verified = {}
    if is_tv:
        verified = _api._validated_playback_subject(title, mediainfo, origin, previous, waiting)
        if not verified.get("resolved"):
            if _api.folio_retry.failure_changed(waiting, origin or {}, status, verified.get("reason") or ""):
                _api.logger.warning(f"{title} 分季身份待核实，暂不写入豆瓣：{verified.get('reason', '')}")
            _api._save_waiting_playback(self, wait_key, title, status, mediaType, origin, verified)
            return False
        name, sid, poster = verified["subject_name"], verified["subject_id"], verified.get("poster_path", "")
    else:
        name, sid, poster = _api._resolve_douban_subject(self, title, mediaType, mediainfo, api=dh)
    name, poster = _resolve_sync_poster(self, title, mediaType, mediainfo, sid, name, poster, _api=_api)
    if sid:
        _api.logger.info(f"查询：{title} => 匹配豆瓣：{name}")
        _api.lifecycle.checkpoint(self)
        if dh.set_watching_status(subject_id=sid, status=status, private=self._folio_private):
            return _save_synced_record(
                self, title, status, processed, origin, record_key, previous, wait_key,
                verified, sid, name, poster, is_tv, _api=_api,
            )
        _save_sync_failure(
            self, title, status, mediaType, origin, wait_key, verified, sid, name, poster, _api=_api,
        )
    else:
        _api.logger.warning(f"获取 {title} subject_id 失败")
    return False


def _prepare_sync(self, title, status, mediaType, processed, mediainfo, origin, *, _api):
    """核对播放身份、库内季与重试期限，返回同步上下文或终态。"""
    is_tv = _api.folio_record.media_kind(mediaType) == "tv"
    if is_tv and not origin and mediainfo is not None:
        origin = _api._playback_origin(mediainfo, mediaType, _api._media_season(title, mediainfo) or 1)
    if is_tv and not _api.folio_record.origin_key(origin or {}):
        _api.logger.warning(f"{title} 缺少原始播放身份，保留旧待重试条目，暂不写入豆瓣")
        return False
    record_key, previous = _api.folio_record.find_record(processed, origin or {}, title)
    if previous.get("identity_scope") == "library_season" and not _api.folio_record.library_key(origin or {}):
        # 已修复的真实季接管旧 Cours 待重试项，不能重新写回旧分组身份。
        origin = previous["origin"]
    if (is_tv and origin and not origin.get("library_season")
            and (origin.get("mediaserver") or (is_tv and mediainfo is None))):
        # 旧重试没有服务器字段时也先查唯一库内季，避免新旧剧集组各写一条。
        library = _api.folio_library.load_season(self, origin, refresh=True)
        if not library and origin.get("mediaserver"):
            wait_key, _ = _api.folio_record.find_record(self._wait_process or {}, origin, title)
            _api._save_waiting_playback(self, wait_key, title, status, mediaType, origin,
                                   {"resolved": False, "reason": "实际媒体库分季暂不可核验"})
            return False
        if library:
            origin = _api.folio_library.bind_season(origin, library)
            record_key, previous = _api.folio_record.find_record(processed, origin, title)
    wait_key, waiting = _api.folio_record.find_record(self._wait_process or {}, origin or {}, title)
    same_waiting_origin = _api.folio_record.origin_key(waiting.get("origin") or {}) == _api.folio_record.origin_key(origin or {})
    if waiting.get("status") == "collect" and same_waiting_origin:
        status = "collect"
    if (origin and _api.folio_record.origin_key(previous.get("origin") or {}) == _api.folio_record.origin_key(origin)
            and _api.folio_record.already_synced(previous, status)):
        return True
    if is_tv and not _api.folio_retry.is_due(waiting, origin or {}, status):
        return False
    return is_tv, origin, record_key, previous, wait_key, waiting, status


def _resolve_sync_poster(self, title, mediaType, mediainfo, sid, name, poster, *, _api):
    """依次采用条目海报、已核实回退与 TMDB 补图。"""
    if sid and not poster:
        detail = _api._load_douban_media(sid, name or title, mediaType)
        if detail:
            name = _api._value_from_mapping(detail, "title", "name") or name or title
            poster = _api._poster_from_douban(detail)
    # 已核验条目优先使用各自的豆瓣海报，缺图时沿用 TMDB 回退。
    poster = poster or _api._FOLIO_TMDB_POSTER_FALLBACKS.get(str(sid), {}).get("poster_path", "")
    if not poster:
        poster = _api._poster_from_tmdb_media(mediainfo)
    if not poster:
        poster = _api._tmdb_poster_for_record(
            self,
            title,
            {
                "media_source": _api.MediaSource.Douban.value,
                "media_id": str(sid or ""),
                "subject_name": name or title,
                "type": mediaType,
            },
            detail=mediainfo,
        )
    return name, poster


def _save_synced_record(
    self, title, status, processed, origin, record_key, previous, wait_key, verified, sid, name, poster,
    is_tv, *, _api,
):
    """保存已同步档案、清除对应等待项并通知成功。"""
    _api.lifecycle.checkpoint(self)
    record = {
        **previous,
        "subject_id": sid, "subject_name": name or title,
        "media_source": _api.MediaSource.Douban.value, "media_id": str(sid),
        **_api.folio_watch.sync_fields(self, origin or {}, previous),
        "poster_path": poster,
        "type": "电视剧" if is_tv else "电影",
        "watch_status": status,
    }
    if origin:
        record["origin"] = dict(origin)
        record["display_title"] = (_api.folio_record.library_title(name or title)
                                   if _api.folio_record.library_key(origin) else name or title)
    if verified:
        record.update({
            "identity_status": "verified", "identity_scope": verified["identity_scope"],
            "season_facts": verified.get("facts") or {},
            "related_subjects": verified.get("related_subjects") or [],
            "season_label": f"第{origin['season']}季" if origin.get("season") is not None else "",
        })
    processed[record_key] = record
    if wait_key in (self._wait_process or {}):
        del self._wait_process[wait_key]
    _api.storage.save_folio_data(self, processed)
    _api.storage.save_folio_wait(self, self._wait_process)
    _api.logger.info(f"{title} 同步到档案成功")
    _api._send_folio_notification(self, True, title=title, media_type=record["type"], watch_status=status)
    return True


def _save_sync_failure(self, title, status, mediaType, origin, wait_key, verified, sid, name, poster, *, _api):
    """保留失败同步记录与重试状态，并发送失败通知。"""
    _api.logger.error(f'{title} 同步到档案失败')
    if verified:
        _api._save_waiting_playback(self, wait_key, title, status, mediaType, origin, verified, poster)
    else:
        self._wait_process = self._wait_process or {}
        self._wait_process[wait_key] = {
            "subject_id": sid,
            "subject_name": name or title,
            "media_source": _api.MediaSource.Douban.value,
            "media_id": str(sid),
            "status": status,
            "poster_path": poster,
            "type": mediaType,
        }
        if origin:
            self._wait_process[wait_key]["origin"] = dict(origin)
        _api.storage.save_folio_wait(self, self._wait_process)
    _api.logger.error(f'{title} 添加到待同步列表')
    _api._send_folio_notification(self, False, title=title, media_type=mediaType, watch_status=status)
