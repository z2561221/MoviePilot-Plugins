"""Bangumi subject 到 TMDB 的统一识别辅助。"""

import re
import unicodedata
from typing import Any, Callable, Dict, Optional

from app.schemas.types import MediaSource

from ..adapter import bangumi as bangumi_adapter
from ..model.bangumi_match import (
    _collect_seasonal_candidates,
    _fallback_meta,
    _initial_result,
    _is_tmdb_media,
    _media_value,
    _record_tmdb_result,
    _requested_season,
    _seasonal_title_candidates,
    _select_tmdb_search_media,
    _subject_meta,
    _tmdb_id_from_match,
)
from ..model.identity import identity_from_media, legacy_identity, recognize_media

# 显式保留拆分前的公开导出及历史依赖替换点。
__all__ = [
    'Any', 'Callable', 'Dict', 'MediaSource', 'Optional', '_media_value',
    '_seasonal_title_candidates', 'bangumi_adapter', 'identity_from_media', 'legacy_identity', 're', 'recognize_bangumi_tmdb',
    'recognize_media', 'unicodedata',
]


def _subject_value(
    subject: dict,
    callback: Optional[Callable[..., Any]],
    *,
    fallback: Any,
    field: str,
) -> str:
    """从注入的适配器或默认 Bangumi 适配器读取 subject 字段。"""
    if callable(callback):
        try:
            value = callback(subject, fallback=fallback)
        except TypeError:
            value = callback(subject, fallback)
    else:
        if field == "title":
            value = bangumi_adapter.subject_title(subject, fallback=fallback)
        else:
            value = bangumi_adapter.subject_year(subject, fallback=fallback)
    return str(value or fallback or "")


def _recognize_tmdb_match(chain: Any, meta: Any, media_type: Any, value: Any) -> Any:
    """使用 TMDB 匹配结果中的明确身份读取媒体详情。"""
    matched_tmdb_id = _tmdb_id_from_match(value)
    if not matched_tmdb_id:
        return None
    try:
        mediainfo = recognize_media(
            chain,
            meta=meta,
            mtype=media_type,
            tmdb_id=matched_tmdb_id,
            cache=False,
        )
    except Exception:
        return None
    return mediainfo if _is_tmdb_media(mediainfo) else None


def _load_subject_context(
    plugin: Any,
    bangumi_id: Any,
    result: Dict[str, Any],
    *,
    subject_fetcher: Optional[Callable[[Any, Any], Optional[dict]]],
    subject_title: Optional[Callable[..., Any]],
    subject_year: Optional[Callable[..., Any]],
) -> tuple[Optional[dict], str, str]:
    """读取 Bangumi subject 并更新标题、年份与原始标题。"""
    subject = None
    if bangumi_id not in (None, "") and callable(subject_fetcher):
        try:
            subject = subject_fetcher(plugin, bangumi_id)
        except Exception:
            subject = None
    if not isinstance(subject, dict):
        return None, result["title"], result["year"]

    title = _subject_value(
        subject,
        subject_title,
        fallback=result["title"],
        field="title",
    )
    year = _subject_value(
        subject,
        subject_year,
        fallback=result["year"],
        field="year",
    )
    result.update(subject=subject, title=title, year=year)
    original_title = str(subject.get("name") or "").strip()
    if original_title:
        result["original_title"] = original_title
    return subject, title, year


def _recognize_direct_tmdb(
    chain: Any,
    subject_meta: Any,
    media_type: Any,
    tmdb_id: Any,
    result: Dict[str, Any],
) -> Any:
    """使用请求中的明确 TMDB ID 识别媒体。"""
    if tmdb_id in (None, ""):
        return None
    if result.get("season") not in (None, ""):
        subject_meta.begin_season = int(result["season"])
    try:
        mediainfo = recognize_media(
            chain,
            meta=subject_meta,
            mtype=media_type,
            tmdb_id=tmdb_id,
        )
    except Exception:
        return None
    return mediainfo if _is_tmdb_media(mediainfo) else None


def _recognize_with_matcher(
    chain: Any,
    meta: Any,
    subject_meta: Any,
    title: str,
    year: str,
    media_type: Any,
    seasonal_candidates: list[tuple[str, int]],
    *,
    meta_cls=None,
) -> tuple[Any, Any, str]:
    """使用宿主 match_tmdbinfo 查找明确的 TMDB 匹配。"""
    matcher = getattr(chain, "match_tmdbinfo", None)
    if not callable(matcher):
        return None, None, ""
    for candidate_title, season in seasonal_candidates:
        try:
            tmdb_match = matcher(
                name=candidate_title,
                mtype=media_type,
                year=None,
                season=season,
            )
        except Exception:
            tmdb_match = None
        season_meta = _subject_meta(
            meta,
            candidate_title,
            "",
            meta_cls=meta_cls,
            preserve_fallback_year=False,
        )
        season_meta.begin_season = season
        mediainfo = _recognize_tmdb_match(chain, season_meta, media_type, tmdb_match)
        if mediainfo:
            return mediainfo, season, candidate_title
    if seasonal_candidates:
        return None, None, ""
    try:
        tmdb_match = matcher(
            name=title,
            mtype=media_type,
            year=year or None,
            season=getattr(subject_meta, "begin_season", None),
        )
    except Exception:
        tmdb_match = None
    return _recognize_tmdb_match(chain, subject_meta, media_type, tmdb_match), None, title


def _recognize_with_search(
    chain: Any,
    title: str,
    year: str,
    seasonal_candidates: list[tuple[str, int]],
) -> tuple[Any, Any, str]:
    """使用 TMDB 限定搜索查找标题或年份唯一命中的媒体。"""
    searcher = getattr(chain, "search", None)
    if not callable(searcher):
        return None, None, ""
    search_candidates = [
        (candidate_title, "", season)
        for candidate_title, season in seasonal_candidates
    ] or [(title, year, None)]
    for candidate_title, candidate_year, season in search_candidates:
        query = " ".join(part for part in (candidate_title, candidate_year) if part).strip()
        try:
            search_result = searcher(query, media_source=MediaSource.TMDB)
        except TypeError:
            try:
                search_result = searcher(query)
            except Exception:
                search_result = None
        except Exception:
            search_result = None
        mediainfo = _select_tmdb_search_media(search_result, candidate_title, candidate_year)
        if mediainfo:
            return mediainfo, season, candidate_title
    return None, None, ""


def _recognize_fallback(chain: Any, fallback_meta: Any, media_type: Any) -> Any:
    """依次使用 recognize_by_meta 与统一识别链完成最后回退。"""
    by_meta = getattr(chain, "recognize_by_meta", None)
    if callable(by_meta):
        try:
            mediainfo = by_meta(fallback_meta, mtype=media_type)
        except TypeError:
            mediainfo = by_meta(fallback_meta)
        except Exception:
            mediainfo = None
        if _is_tmdb_media(mediainfo):
            return mediainfo
    try:
        mediainfo = recognize_media(chain, meta=fallback_meta, mtype=media_type)
    except Exception:
        return None
    return mediainfo if _is_tmdb_media(mediainfo) else None


def recognize_bangumi_tmdb(
    plugin: Any,
    chain: Any,
    meta: Any,
    *,
    bangumi_id: Any = None,
    tmdb_id: Any = None,
    season: Any = None,
    media_type: Any = None,
    subject_fetcher: Optional[Callable[[Any, Any], Optional[dict]]] = None,
    subject_title: Optional[Callable[..., Any]] = None,
    subject_year: Optional[Callable[..., Any]] = None,
    meta_cls=None,
) -> Dict[str, Any]:
    """按既有 TMDB、Bangumi 母剧标题和独立季号顺序识别媒体。"""
    result = _initial_result(meta, season)
    requested_season = _requested_season(season)
    subject, title, year = _load_subject_context(
        plugin,
        bangumi_id,
        result,
        subject_fetcher=subject_fetcher,
        subject_title=subject_title,
        subject_year=subject_year,
    )
    if not title:
        return result

    subject_meta = _subject_meta(meta, title, year, meta_cls=meta_cls)
    seasonal_candidates = _collect_seasonal_candidates(
        meta,
        subject,
        title,
        subject_meta,
        requested_season,
        meta_cls=meta_cls,
    )
    if seasonal_candidates:
        result["match_title"] = seasonal_candidates[0][0]
        result["season"] = seasonal_candidates[0][1]

    mediainfo = _recognize_direct_tmdb(chain, subject_meta, media_type, tmdb_id, result)
    if mediainfo:
        return _record_tmdb_result(
            result,
            mediainfo,
            season=result.get("season"),
            match_title=str(result.get("match_title") or ""),
        )

    return _recognize_title_context(
        chain, meta, subject_meta, title, year, media_type, seasonal_candidates, result, meta_cls=meta_cls,
    )


def _recognize_title_context(chain, meta, subject_meta, title, year, media_type, seasonal_candidates, result, *, meta_cls=None):
    """依次执行母剧匹配、限定搜索与最终标题回退。"""
    mediainfo, matched_season, matched_title = _recognize_with_matcher(
        chain,
        meta,
        subject_meta,
        title,
        year,
        media_type,
        seasonal_candidates,
        meta_cls=meta_cls,
    )
    if mediainfo:
        return _record_tmdb_result(result, mediainfo, season=matched_season, match_title=matched_title)

    mediainfo, matched_season, matched_title = _recognize_with_search(
        chain,
        title,
        year,
        seasonal_candidates,
    )
    if mediainfo:
        return _record_tmdb_result(result, mediainfo, season=matched_season, match_title=matched_title)

    fallback_meta = _fallback_meta(meta, subject_meta, seasonal_candidates, meta_cls=meta_cls)
    mediainfo = _recognize_fallback(chain, fallback_meta, media_type)
    if mediainfo:
        _record_tmdb_result(
            result,
            mediainfo,
            season=result.get("season"),
            match_title=str(result.get("match_title") or title),
        )
    return result
