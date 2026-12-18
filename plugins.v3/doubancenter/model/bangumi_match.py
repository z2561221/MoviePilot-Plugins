"""Bangumi 到 TMDB 的纯候选归一、身份判断与标题季号匹配规则。"""

import re
import unicodedata
from typing import Any

from app.schemas.types import MediaSource

from .identity import identity_from_media, legacy_identity


def _subject_meta(
    meta: Any,
    title: str,
    year: str,
    meta_cls=None,
    *,
    preserve_fallback_year: bool = True,
) -> Any:
    """使用 subject 的标题和年份构造标题识别元信息。"""
    constructor = meta_cls or type(meta)
    subject_meta = constructor(title)
    if year:
        subject_meta.year = str(year)
    elif preserve_fallback_year:
        original_year = getattr(meta, "year", None)
        if original_year:
            subject_meta.year = str(original_year)
    original_type = getattr(meta, "type", None)
    if original_type is not None:
        subject_meta.type = original_type
    return subject_meta


def _seasonal_title_candidates(meta: Any, title: str, meta_cls=None) -> list[tuple[str, int]]:
    """生成带明确季号的 BGM 基础标题候选。"""
    candidates: list[tuple[str, int]] = []
    raw_title = re.sub(r"\s+", " ", str(title or "")).strip()
    if not raw_title:
        return candidates
    candidate_meta = _subject_meta(
        meta,
        raw_title,
        "",
        meta_cls=meta_cls,
        preserve_fallback_year=False,
    )
    parsed_name = re.sub(r"\s+", " ", str(getattr(candidate_meta, "name", None) or "")).strip()
    parsed_season = getattr(candidate_meta, "begin_season", None)
    try:
        parsed_season = int(parsed_season) if parsed_season is not None else None
    except (TypeError, ValueError):
        parsed_season = None
    if parsed_name and parsed_season is not None and parsed_name.casefold() != raw_title.casefold():
        candidates.append((parsed_name, parsed_season))

    ordinal_match = re.search(
        r"(?i)(?:\s+|[-:：~～]+)(?:(\d{1,2})(?:st|nd|rd|th)\s+season|season\s*(\d{1,2})|s(\d{1,2}))\b",
        raw_title,
    )
    if ordinal_match:
        season_text = next((value for value in ordinal_match.groups() if value), "")
        season = int(season_text) if season_text.isdigit() else None
        base_title = raw_title[:ordinal_match.start()].strip(" -:：~～—")
        if base_title and season and season > 0:
            candidates.append((base_title, season))

    roman_match = re.search(
        r"([\u2160-\u216b\u2170-\u217b])(?=\s*(?:[~～:：—-]|$))",
        raw_title,
    )
    if roman_match:
        try:
            roman_season = int(unicodedata.numeric(roman_match.group(1)))
        except (TypeError, ValueError):
            roman_season = None
        if roman_season is not None:
            base_title = re.sub(
                r"\s+",
                " ",
                f"{raw_title[:roman_match.start()]}{raw_title[roman_match.end():]}",
            ).strip()
            if base_title:
                candidates.append((base_title, roman_season))
                short_title = re.split(r"\s*[~～:：—]\s*", base_title, maxsplit=1)[0].strip()
                if short_title and short_title != base_title:
                    candidates.append((short_title, roman_season))

    return _unique_seasonal_candidates(candidates)


def _record_tmdb_result(
    result: dict[str, Any],
    mediainfo: Any,
    *,
    season: Any = None,
    match_title: str = "",
) -> dict[str, Any]:
    """把命中的 TMDB 媒体及其母剧匹配上下文写入结果。"""
    result["mediainfo"] = mediainfo
    if season not in (None, ""):
        result["season"] = int(season)
    if match_title:
        result["match_title"] = str(match_title)
    tmdb_title = str(getattr(mediainfo, "title", None) or "").strip()
    if tmdb_title:
        result["tmdb_title"] = tmdb_title
    return result


def _is_tmdb_media(mediainfo: Any) -> bool:
    """判断识别结果是否确实拥有 TMDB 主身份。"""
    source, media_id = identity_from_media(mediainfo)
    if source == MediaSource.TMDB and media_id:
        return True
    # 部分宿主媒体对象只填充 tmdb_id，尚未回填统一 media_source/media_id。
    # 只有没有其它明确来源时才接受这个兼容形态，避免把 Bangumi 身份误判成 TMDB。
    tmdb_id = getattr(mediainfo, "tmdb_id", None)
    raw_source = getattr(mediainfo, "media_source", None)
    raw_source = str(getattr(raw_source, "value", raw_source) or "").strip().lower()
    return (
        source is None
        and raw_source in ("", "tmdb", "themoviedb")
        and tmdb_id not in (None, "", 0, "0")
    )


def _tmdb_id_from_match(value: Any) -> str | None:
    """从宿主 TMDB 匹配结果提取有效的 TMDB ID。"""
    candidates = []
    if isinstance(value, dict):
        candidates.extend(
            value.get(field)
            for field in ("tmdb_id", "tmdbid", "id")
        )
        nested = value.get("tmdb_info")
        if isinstance(nested, dict):
            candidates.extend(
                nested.get(field)
                for field in ("tmdb_id", "tmdbid", "id")
            )
    else:
        candidates.extend(
            getattr(value, field, None)
            for field in ("tmdb_id", "tmdbid", "id")
        )
    for candidate in candidates:
        source, media_id = legacy_identity(tmdb_id=candidate)
        if source == MediaSource.TMDB and media_id:
            return media_id
    return None


def _media_value(media: Any, field: str) -> Any:
    """兼容字典和媒体对象读取字段。"""
    return media.get(field) if isinstance(media, dict) else getattr(media, field, None)


def _select_tmdb_search_media(value: Any, title: str, year: str) -> Any:
    """从 TMDB 限定搜索结果中选取标题或年份吻合的媒体。"""
    candidates = value[1] if isinstance(value, tuple) and len(value) >= 2 else value
    if not isinstance(candidates, (list, tuple)):
        return None
    expected_title = str(title or "").strip().casefold()
    expected_year = str(year or "").strip()
    year_matches = []
    for candidate in candidates:
        if not _is_tmdb_media(candidate) and not _tmdb_id_from_match(candidate):
            continue
        titles = [
            _media_value(candidate, field)
            for field in ("title", "en_title", "original_title", "original_name")
        ]
        names = _media_value(candidate, "names")
        if isinstance(names, (list, tuple, set)):
            titles.extend(names)
        normalized_titles = {
            str(candidate_title).strip().casefold()
            for candidate_title in titles
            if candidate_title
        }
        if expected_title and expected_title in normalized_titles:
            return candidate
        candidate_year = str(_media_value(candidate, "year") or "").strip()
        if expected_year and candidate_year == expected_year:
            year_matches.append(candidate)
    return year_matches[0] if len(year_matches) == 1 else None


def _requested_season(value: Any) -> int | None:
    """把外部季号转换为正整数。"""
    try:
        season = int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
    return season if season and season > 0 else None


def _initial_result(meta: Any, season: Any) -> dict[str, Any]:
    """创建 Bangumi 识别结果的稳定初始结构。"""
    result: dict[str, Any] = {
        "mediainfo": None,
        "subject": None,
        "title": str(getattr(meta, "name", None) or getattr(meta, "title", None) or ""),
        "year": str(getattr(meta, "year", None) or ""),
    }
    normalized_season = _requested_season(season)
    if normalized_season:
        result["season"] = normalized_season
    return result


def _collect_seasonal_candidates(
    meta: Any,
    subject: dict | None,
    title: str,
    subject_meta: Any,
    requested_season: int | None,
    *,
    meta_cls=None,
) -> list[tuple[str, int]]:
    """从 subject 与请求标题收集去重后的母剧标题和季号。"""
    candidate_sources = []
    if isinstance(subject, dict):
        candidate_sources.extend((subject.get("name"), subject.get("name_cn")))
    candidate_sources.extend((title, getattr(meta, "title", None), getattr(meta, "name", None)))
    candidates: list[tuple[str, int]] = []
    seen = set()
    for candidate_source in candidate_sources:
        for candidate in _seasonal_title_candidates(meta, str(candidate_source or ""), meta_cls=meta_cls):
            key = (candidate[0].casefold(), candidate[1])
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)
    if not candidates and requested_season:
        base_title = str(getattr(subject_meta, "name", None) or title or "").strip()
        if base_title:
            candidates.append((base_title, requested_season))
    return candidates


def _fallback_meta(
    meta: Any,
    subject_meta: Any,
    seasonal_candidates: list[tuple[str, int]],
    *,
    meta_cls=None,
) -> Any:
    """生成标题识别阶段使用的最终元信息。"""
    if not seasonal_candidates:
        return subject_meta
    fallback_title, fallback_season = seasonal_candidates[0]
    fallback = _subject_meta(
        meta,
        fallback_title,
        "",
        meta_cls=meta_cls,
        preserve_fallback_year=False,
    )
    fallback.begin_season = fallback_season
    return fallback


def _unique_seasonal_candidates(candidates: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """按标题和季号去重，保留候选生成顺序。"""
    result: list[tuple[str, int]] = []
    seen = set()
    for candidate_title, season in candidates:
        key = (candidate_title.casefold(), season)
        if not candidate_title or key in seen:
            continue
        seen.add(key)
        result.append((candidate_title, season))
    return result
