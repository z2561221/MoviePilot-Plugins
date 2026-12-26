"""Bangumi 展示识别、历史修复及跨源身份保留。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

from typing import Any

from app.sdk.media import MetaInfo


def _apply_bangumi_recognition(self, item: dict, entry: dict, *, reuse_tmdb_identity: bool=True, _api):
    """展示 BGM 中文名，并用原名、母剧标题和独立季号补全 TMDB 信息。"""
    title = str(item.get("title") or "")
    if not title:
        return None
    meta = _api.MetaInfo(title)
    year = item.get("year")
    if year:
        meta.year = str(year)
    meta.type = _api.MediaType.TV
    tmdbid = (
        item.get("tmdb_id")
        or item.get("tmdbid")
        or entry.get("tmdb_id")
        or entry.get("tmdbid")
    ) if reuse_tmdb_identity else None
    bangumiid = _api._extract_bangumi_id(item) or _api._extract_bangumi_id(entry)
    try:
        recognition = _api.bangumi_tmdb_service.recognize_bangumi_tmdb(
            self,
            self.chain,
            meta,
            bangumi_id=bangumiid,
            tmdb_id=tmdbid,
            season=item.get("season") or entry.get("season"),
            media_type=_api.MediaType.TV,
            subject_fetcher=_api._fetch_bangumi_subject,
            subject_title=_api._bangumi_subject_title,
            subject_year=_api._bangumi_subject_year,
            meta_cls=_api.MetaInfo,
        )
    except Exception as err:
        _api.logger.warning(f"豆瓣中心：BangumiTV 条目《{title}》识别失败：{err}")
        return None
    mediainfo = recognition.get("mediainfo")
    subject = recognition.get("subject")
    if not subject and not mediainfo:
        subject = _api._fetch_bangumi_subject(self, bangumiid)
    if subject:
        _api._apply_bangumi_subject(subject, entry, title=title, bangumiid=bangumiid)
    if not mediainfo:
        if subject:
            display_title = str(recognition.get("title") or entry.get("title") or title or "").strip()
            original_title = str(recognition.get("original_title") or subject.get("name") or "").strip()
            if display_title:
                entry["title"] = display_title
            if original_title and original_title != display_title:
                entry["original_title"] = original_title
            else:
                entry.pop("original_title", None)
            if recognition.get("match_title"):
                entry["match_title"] = recognition["match_title"]
            if recognition.get("season") not in (None, ""):
                entry["season"] = int(recognition["season"])
        return None
    return _apply_recognized_bangumi(
        self, entry, title, recognition, mediainfo, subject, tmdbid, bangumiid, _api=_api,
    )


def _fetch_bangumi_subject(self, bangumiid: Any, *, _api) -> dict | None:
    """通过 Bangumi subject id 获取官方条目详情。"""
    return _api.bangumi_adapter.fetch_subject(self, bangumiid, request_utils_cls=_api.RequestUtils, settings_obj=_api.settings)


def _bangumi_subject_title(subject: dict, fallback: str='', *, _api) -> str:
    """从 Bangumi subject 详情提取优先中文标题。"""
    return _api.bangumi_adapter.subject_title(subject, fallback=fallback)


def _bangumi_subject_year(subject: dict, fallback: Any='', *, _api) -> str:
    """从 Bangumi subject 详情提取年份。"""
    return _api.bangumi_adapter.subject_year(subject, fallback=fallback)


def _bangumi_subject_poster(subject: dict, *, _api) -> str:
    """从 Bangumi subject 详情提取海报。"""
    return _api.bangumi_adapter.subject_poster(subject)


def _apply_bangumi_subject(subject: dict, entry: dict, title: str='', bangumiid: Any=None, *, _api) -> None:
    """用 Bangumi subject 详情补全榜单条目。"""
    _api.bangumi_adapter.apply_subject(subject, entry, title=title, bangumiid=bangumiid)


def bangumi_subject_to_media_data(
    subject: dict, media_type_name: str, fallback_title: str='', bangumiid: Any=None, *, _api,
) -> dict:
    """将 Bangumi subject 详情转换为前端可展示的媒体对象。"""
    return _api.bangumi_adapter.subject_to_media_data(
        subject,
        media_type_name,
        fallback_title=fallback_title,
        bangumiid=bangumiid,
    )


def _recognize_bangumi_media(chain, meta: MetaInfo, tmdbid: Any=None, bangumiid: Any=None, *, _api):
    """兼容旧调用方，按标题+年份优先返回 TMDB 媒体对象。"""
    recognition = _api.bangumi_tmdb_service.recognize_bangumi_tmdb(
        None,
        chain,
        meta,
        bangumi_id=bangumiid,
        tmdb_id=tmdbid,
        media_type=_api.MediaType.TV,
    )
    return recognition.get("mediainfo")


def _extract_bangumi_id(item: dict, *, _api) -> str | None:
    """从 BangumiTV 榜单条目中提取 Bangumi subject id。"""
    return _api.bangumi_adapter.extract_subject_id(item)


def _has_cjk_text(value: Any, *, _api) -> bool:
    """判断文本中是否包含中日韩统一表意文字。"""
    return _api.bangumi_adapter.has_cjk_text(value)


def _is_complete_bangumi_history_item(item: dict, *, _api) -> bool:
    """判断 Bangumi 历史条目是否已有完整且一致的展示身份。"""
    bangumiid = _api._extract_bangumi_id(item)
    if not bangumiid or not item.get("poster") or not item.get("bangumi_title_source"):
        return False
    media_source = str(item.get("media_source") or "")
    media_id = str(item.get("media_id") or "")
    if media_source == _api.MediaSource.TMDB.value and media_id:
        if not item.get("tmdb_title"):
            return False
        source_title = str(item.get("original_title") or item.get("title") or "").strip()
        if not source_title:
            return True
        seasonal_candidates = _api.bangumi_tmdb_service._seasonal_title_candidates(
            _api.MetaInfo(source_title),
            source_title,
            meta_cls=_api.MetaInfo,
        )
        if not seasonal_candidates:
            return True
        try:
            stored_season = int(item.get("season"))
        except (TypeError, ValueError):
            return False
        stored_match_title = str(item.get("match_title") or "").strip().casefold()
        return any(
            stored_season == season and stored_match_title == candidate_title.casefold()
            for candidate_title, season in seasonal_candidates
        )
    return False


def _bangumi_history_repair_candidates(history: list[dict], *, _api) -> list[dict]:
    """只生成当前榜单快照中的 Bangumi 修复对象，避免阻塞插件启动。"""
    candidates = _api.rank_refresh_service.dashboard_rank_items(history, limit=5)
    result = []
    seen = set()
    for item in candidates:
        if not isinstance(item, dict) or id(item) in seen:
            continue
        seen.add(id(item))
        result.append(item)
    return result


def _apply_bangumi_media(mediainfo: Any, entry: dict, title: str, bangumiid: Any, *, _api) -> None:
    """用宿主 Bangumi 身份识别结果补全历史条目并保留既有 TMDB 主身份。"""
    media_source = str(entry.get("media_source") or "")
    media_id = entry.get("media_id")
    cn_title = str(getattr(mediainfo, "title", None) or title or "")
    if cn_title and cn_title != title:
        entry["original_title"] = title
    entry["title"] = cn_title
    entry["year"] = str(getattr(mediainfo, "year", None) or entry.get("year") or "")
    resolved_bangumi_id = getattr(mediainfo, "bangumi_id", None) or bangumiid
    entry["bangumi_id"] = resolved_bangumi_id
    entry["bangumiid"] = resolved_bangumi_id
    poster = str(getattr(mediainfo, "poster_path", None) or "")
    if not poster and hasattr(mediainfo, "get_poster_image"):
        try:
            poster = str(mediainfo.get_poster_image() or "")
        except Exception:
            poster = ""
    entry["poster"] = poster or entry.get("poster")
    if media_source == _api.MediaSource.TMDB.value and media_id not in (None, ""):
        entry["media_source"] = _api.MediaSource.TMDB.value
        entry["media_id"] = str(media_id)
    else:
        entry["media_source"] = _api.MediaSource.Bangumi.value
        entry["media_id"] = str(resolved_bangumi_id)


def normalize_bangumi_history(self, history: list[dict], max_repairs: int=10, *, _api) -> list[dict]:
    """按 BGM 原名重新识别当前快照，并补齐中文展示名、TMDB 身份、海报和季号。"""
    if not isinstance(history, list):
        return []
    changed = False
    repair_count = 0
    for item in _api._bangumi_history_repair_candidates(history):
        title = item.get("title")
        if not title or not _api._extract_bangumi_id(item):
            continue
        if _api._is_complete_bangumi_history_item(item):
            continue
        if max_repairs > 0 and repair_count >= max_repairs:
            break
        before = _history_display_state(item)
        _repair_history_item(self, item, title, _api=_api)
        repair_count += 1
        after = _history_display_state(item)
        if after != before:
            changed = True
    if changed:
        history = _api.storage.save_rank_history(self, "bangumi", history)
    return history


def _history_display_state(item):
    """提取历史展示字段，判断修复是否需要持久化。"""
    return tuple(item.get(key) for key in (
        "title", "year", "tmdbid", "tmdb_id", "poster", "original_title",
        "bangumiid", "bangumi_id", "media_source", "media_id", "tmdb_title",
        "match_title", "season", "bangumi_title_source",
    ))


def _repair_history_item(self, item, title, *, _api):
    """重识别单条 Bangumi 历史，保留已有 TMDB 身份并按需补图。"""
    existing_tmdb_identity = (
        item.get("media_source"),
        item.get("media_id"),
        item.get("tmdb_id"),
        item.get("tmdbid"),
    )
    bangumiid = _api._extract_bangumi_id(item)
    source_title = str(item.get("original_title") or title or "")
    repair_item = dict(item)
    repair_item["title"] = source_title
    mediainfo = _api._apply_bangumi_recognition(
        self,
        repair_item,
        item,
        reuse_tmdb_identity=False,
    )
    if (
        not mediainfo
        and str(existing_tmdb_identity[0] or "") == _api.MediaSource.TMDB.value
        and existing_tmdb_identity[1] not in (None, "")
    ):
        item["media_source"] = _api.MediaSource.TMDB.value
        item["media_id"] = str(existing_tmdb_identity[1])
        if existing_tmdb_identity[2] not in (None, ""):
            item["tmdb_id"] = existing_tmdb_identity[2]
        if existing_tmdb_identity[3] not in (None, ""):
            item["tmdbid"] = existing_tmdb_identity[3]
    if not mediainfo and not item.get("poster"):
        meta = _api.MetaInfo(str(title))
        meta.type = _api.MediaType.TV
        if item.get("year"):
            meta.year = str(item.get("year"))
        try:
            mediainfo = _api.recognize_with_identity(
                self.chain,
                meta=meta,
                mtype=_api.MediaType.TV,
                media_source=_api.MediaSource.Bangumi,
                media_id=bangumiid,
            )
        except Exception as err:
            _api.logger.warning(f"豆瓣中心：BangumiTV 历史条目《{title}》身份修复失败：{err}")
            mediainfo = None
        if mediainfo:
            _api._apply_bangumi_media(mediainfo, item, str(title), bangumiid)


def _apply_recognized_bangumi(self, entry, title, recognition, mediainfo, subject, tmdbid, bangumiid, *, _api):
    """写回已命中的 Bangumi 展示标题、跨源身份及上映信息。"""
    display_title = str(recognition.get("title") or entry.get("title") or title or "").strip()
    original_title = str(recognition.get("original_title") or "").strip()
    entry["title"] = display_title
    if original_title and original_title != display_title:
        entry["original_title"] = original_title
    else:
        entry.pop("original_title", None)
    entry["tmdb_title"] = recognition.get("tmdb_title") or getattr(mediainfo, "title", None) or ""
    if recognition.get("match_title"):
        entry["match_title"] = recognition["match_title"]
    if recognition.get("season") not in (None, ""):
        entry["season"] = int(recognition["season"])
    entry["source_year"] = _api._bangumi_subject_year(subject or {})
    entry["tmdbid"] = getattr(mediainfo, "tmdb_id", None) or tmdbid or entry.get("tmdbid")
    entry["tmdb_id"] = entry["tmdbid"]
    entry["bangumi_id"] = getattr(mediainfo, "bangumi_id", None) or bangumiid or entry.get("bangumi_id")
    entry["bangumiid"] = entry["bangumi_id"]
    entry.update(_api.identity_payload(mediainfo, bangumi_id=bangumiid, tmdb_id=entry["tmdbid"]))
    _api.rank_timing.resolve_release(
        self, mediainfo, entry.get("season"), entry=entry,
    )
    try:
        entry["poster"] = mediainfo.get_poster_image() or entry.get("poster")
    except Exception:
        pass
    return mediainfo
