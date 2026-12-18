"""榜单媒体展示规范化、稳定身份合并与详情回退。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def _poster_path(mediainfo, *, _api) -> str:
    """从识别结果中提取海报地址。"""
    poster_path = ""
    if hasattr(mediainfo, "poster_path"):
        poster_path = getattr(mediainfo, "poster_path") or ""
    if not poster_path and hasattr(mediainfo, "get_poster_image"):
        poster_path = mediainfo.get_poster_image() or ""
    return poster_path


def _fallback_media_data(
    *, media_type_name: str, title: str, year: Any, tmdb_id: Any=None, bangumi_id: Any=None,
    media_source: Any=None, media_id: Any=None, season: Any=None, _api,
) -> dict[str, Any]:
    """构造识别失败但存在外部 ID 时的兜底媒体对象。"""
    source, resolved_id = _api.legacy_identity(
        media_source=media_source,
        media_id=media_id,
        tmdb_id=tmdb_id,
        bangumi_id=bangumi_id,
    )
    source_value = getattr(source, "value", source) if source else None
    resolved_id = str(resolved_id) if resolved_id else None
    if source == _api.MediaSource.TMDB and not tmdb_id:
        tmdb_id = resolved_id
    if source == _api.MediaSource.Bangumi and not bangumi_id:
        bangumi_id = resolved_id
    douban_id = resolved_id if source == _api.MediaSource.Douban else None
    mediaid_prefix = source_value or ("tmdb" if tmdb_id else "bangumi")
    return {
        "title": title or "",
        "name": title or "",
        "year": year or "",
        "type": media_type_name,
        "tmdb_id": tmdb_id,
        "tmdbid": tmdb_id,
        "douban_id": douban_id,
        "doubanid": douban_id,
        "bangumi_id": bangumi_id,
        "bangumiid": bangumi_id,
        "mediaid_prefix": mediaid_prefix,
        "media_id": resolved_id,
        "media_source": source_value,
        "poster_path": "",
        "overview": "",
        "season": season,
        "source": source_value or ("themoviedb" if tmdb_id else "bangumi"),
    }


def _mediainfo_media_data(
    mediainfo, *, media_type_name: str, title: str, year: Any, bangumi_id: Any=None, media_source: Any=None,
    media_id: Any=None, douban_id: Any=None, season: Any=None, _api,
) -> dict[str, Any]:
    """将 MoviePilot 媒体识别结果转换为前端媒体对象。"""
    primary_source, primary_id = _api.legacy_identity(media_source=media_source, media_id=media_id)
    resolved_tmdb_id = (
        getattr(mediainfo, "tmdb_id", None)
        or (primary_id if primary_source == _api.MediaSource.TMDB else None)
    )
    resolved_bangumi_id = (
        getattr(mediainfo, "bangumi_id", None)
        or (primary_id if primary_source == _api.MediaSource.Bangumi else None)
        or bangumi_id
    )
    resolved_douban_id = getattr(mediainfo, "douban_id", None) or douban_id
    payload = {
        "title": getattr(mediainfo, "title", "") or title,
        "name": getattr(mediainfo, "title", "") or title,
        "year": getattr(mediainfo, "year", "") or year or "",
        "type": media_type_name,
        "tmdb_id": resolved_tmdb_id,
        "tmdbid": resolved_tmdb_id,
        "douban_id": resolved_douban_id,
        "doubanid": resolved_douban_id,
        "bangumi_id": resolved_bangumi_id,
        "bangumiid": resolved_bangumi_id,
        "mediaid_prefix": "tmdb" if resolved_tmdb_id else ("bangumi" if resolved_bangumi_id else None),
        "media_id": resolved_tmdb_id or resolved_bangumi_id,
        "poster_path": _api._poster_path(mediainfo),
        "overview": getattr(mediainfo, "overview", "") or "",
        "season": season,
        "source": "themoviedb" if resolved_tmdb_id else ("bangumi" if resolved_bangumi_id else "themoviedb"),
    }
    payload.update(_api.identity_payload(
        mediainfo,
        media_source=media_source,
        media_id=media_id,
        tmdb_id=resolved_tmdb_id,
        bangumi_id=resolved_bangumi_id,
    ))
    if payload.get("media_source"):
        payload["mediaid_prefix"] = payload["media_source"]
        payload["source"] = payload["media_source"]
        payload["media_id"] = str(payload.get("media_id") or "")
    return payload


def _subject_media_response(
    plugin, *, media_type_name: str, title: str, bangumi_id: Any,
    bangumi_subject_fetcher: Callable[[object, Any], dict | None] | None=None,
    bangumi_subject_converter: Callable[..., dict[str, Any]] | None=None, _api,
) -> dict[str, Any] | None:
    """尝试用 Bangumi subject 详情生成媒体响应。"""
    if not bangumi_id or not bangumi_subject_fetcher or not bangumi_subject_converter:
        return None
    subject = bangumi_subject_fetcher(plugin, bangumi_id)
    if not subject:
        return None
    return {
        "success": True,
        "data": bangumi_subject_converter(
            subject,
            media_type_name,
            fallback_title=title,
            bangumiid=bangumi_id,
        ),
    }
