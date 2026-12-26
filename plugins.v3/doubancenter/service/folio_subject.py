"""豆瓣条目解析、跨源媒体识别与档案海报补全。

依赖由原门面逐次显式注入，保留既有替换点且不反向导入。
"""

from __future__ import annotations

from collections.abc import Mapping

from app.schemas.types import MediaType


def _recognize_media(meta, media_source=None, media_id=None, tmdb_id: int | None=None, *, _api):
    """通过 V3 媒体身份对识别豆瓣时间条目。"""
    return _api.recognize_media(
        _api.MediaChain(),
        meta=meta,
        mtype=meta.type,
        media_source=media_source,
        media_id=media_id,
        tmdb_id=tmdb_id,
        cache=True,
    )


def _recognized_media_matches_meta(mediainfo, meta, *, _api) -> bool:
    """校验识别结果的类型、标题和父级年份。"""
    expected_type = getattr(meta, "type", None)
    actual_type = getattr(mediainfo, "type", None)
    if expected_type and actual_type and actual_type != expected_type:
        return False
    expected_year = str(getattr(meta, "year", None) or "").strip()
    actual_year = str(getattr(mediainfo, "year", None) or "").strip()
    if expected_year and actual_year and expected_year != actual_year[:4]:
        return False
    expected_title = _api._normalize_subject_title(getattr(meta, "title", ""))
    actual_title = _api._normalize_subject_title(getattr(mediainfo, "title", ""))
    return not expected_title or not actual_title or expected_title == actual_title


def _recognize_title_media(meta, *, _api):
    """按标题、年份和类型筛选媒体候选，歧义时拒绝盲选。"""
    try:
        candidates = _api.MediaChain().search_medias(meta, media_source=_api.MediaSource.TMDB) or []
    except Exception as err:
        _api.logger.debug(f"标题候选搜索不可用，回退标准识别：{err}")
        return _api._recognize_media(meta)

    valid = [candidate for candidate in candidates if _api._recognized_media_matches_meta(candidate, meta)]
    unique = []
    seen = set()
    for candidate in valid:
        source, media_id = _api.identity_from_media(candidate)
        identity = (str(source or ""), str(media_id or ""))
        if identity == ("", "") or identity in seen:
            continue
        seen.add(identity)
        unique.append(candidate)
    if len(unique) == 1:
        return unique[0]
    if len(unique) > 1:
        _api.logger.warning(
            f"标题识别存在多个同名同年候选，拒绝盲选：{getattr(meta, 'title', '')} {getattr(meta, 'year', '')}"
        )
        return None
    return _api._recognize_media(meta)


def _normalize_subject_title(value: str, *, _api) -> str:
    """清理年份、季号和标点，生成豆瓣条目标题比较键。"""
    text = str(value or "").strip()
    text = _api.re.sub(r"\s*[（(]?\s*(?:19|20)\d{2}\s*[）)]?\s*$", "", text)
    text = _api.re.sub(r"\s*(?:第\s*\d+\s*季|第\s*[一二三四五六七八九十]+\s*季|S\s*\d+|Season\s*\d+)\s*$", "", text, flags=_api.re.IGNORECASE)
    return _api.re.sub(r"[^0-9A-Za-z\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+", "", text).casefold()


def _subject_title_matches(query: str, candidate: str, *, _api) -> bool:
    """判断豆瓣搜索候选是否与目标主标题精确对应。"""
    query_key = _api._normalize_subject_title(query)
    candidate_key = _api._normalize_subject_title(candidate)
    return bool(query_key and candidate_key and query_key == candidate_key)


def _media_type_for_douban(media_type: str, *, _api) -> MediaType:
    """把媒体服务器类型转换为 V3 豆瓣链媒体类型。"""
    value = str(media_type or "").strip().upper()
    return _api.MediaType.TV if value in {"TV", "电视剧", "剧集", "SERIES"} else _api.MediaType.MOVIE


def _media_season(title: str, mediainfo=None, *, _api) -> int | None:
    """提取跨源转换需要的剧集季号。"""
    explicit = _api.re.search(r"(?:第\s*(\d+)\s*季|\bS(\d+)\b)", title, _api.re.IGNORECASE)
    value = next((part for part in explicit.groups() if part), None) if explicit else None
    if value is None:
        value = getattr(mediainfo, "season", None) if mediainfo is not None else None
    if value is None:
        value = getattr(_api.MetaInfo(title), "begin_season", None)
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _value_from_mapping(value, *keys, _api):
    """从字典或对象读取第一个非空字段。"""
    for key in keys:
        current = value.get(key) if isinstance(value, _api.Mapping) else getattr(value, key, None)
        if current not in (None, ""):
            return current
    return None


def _poster_from_douban(value, *, _api) -> str:
    """从豆瓣转换结果或媒体对象中提取海报地址。"""
    direct = _api._value_from_mapping(value, "poster_path", "cover_url", "image", "poster")
    if direct:
        return str(direct)
    for key in ("pic", "cover", "cover_img"):
        nested = _api._value_from_mapping(value, key)
        if isinstance(nested, _api.Mapping):
            poster = _api._value_from_mapping(nested, "large", "normal", "url")
            if poster:
                return str(poster)
    return ""


def _is_douban_poster_url(value: str, *, _api) -> bool:
    """识别旧档案中的豆瓣原图地址。"""
    host = (_api.urlparse(str(value or "")).hostname or "").lower().rstrip(".")
    return bool(_api.re.fullmatch(r"img\d*\.doubanio\.com", host))


def _poster_from_tmdb_media(value, *, _api) -> str:
    """仅从明确拥有 TMDB 身份的媒体对象提取海报。"""
    source, media_id = _api.identity_from_media(value)
    poster = _api._value_from_mapping(value, "poster_path", "poster", "image")
    if source == _api.MediaSource.TMDB and media_id and poster:
        return str(poster)
    return ""


def _canonical_douban_id_from_poster(poster: str, current_id: str='', *, _api) -> str:
    """只修复已核实的真人版错配，不从共用海报推断任意分季身份。"""
    if str(current_id) != "35861087":
        return ""
    normalized = str(poster or "").split("?", 1)[0].rstrip("/")
    if not normalized:
        return ""
    for douban_id, fallback in _api._FOLIO_TMDB_POSTER_FALLBACKS.items():
        expected = str(fallback.get("poster_path") or "").split("?", 1)[0].rstrip("/")
        if douban_id == "34925294" and expected and normalized == expected:
            return str(douban_id)
    return ""


def _douban_match_from_identity(title: str, media_type: str, mediainfo=None, *, _api):
    """用已确认的媒体身份转换豆瓣条目，不成功时不退化为标题搜索。"""
    source, media_id = _api.identity_from_media(mediainfo) if mediainfo is not None else (None, None)
    if not source or not media_id:
        return None, None, "", False
    if source == _api.MediaSource.Douban:
        return (
            _api._value_from_mapping(mediainfo, "title", "name") or title,
            str(media_id),
            _api._poster_from_douban(mediainfo),
            True,
        )
    chain = _api.MediaChain()
    season = _api._media_season(title, mediainfo)
    conversion_kwargs = {
        "target_source": _api.MediaSource.Douban,
        "media_source": source,
        "media_id": str(media_id),
        "mtype": _api._media_type_for_douban(media_type),
        "season": season,
    }
    try:
        converted = chain.convert_media_identity(**conversion_kwargs)
        if not converted and season is not None:
            _api.logger.info(f"{title} 未匹配到分季豆瓣条目，尝试复用整剧媒体身份")
            conversion_kwargs["season"] = None
            converted = chain.convert_media_identity(**conversion_kwargs)
    except Exception as err:
        _api.logger.warning(f"{title} 媒体身份转换豆瓣失败：{err}")
        return None, None, "", True
    subject_id = _api._value_from_mapping(converted, "id", "douban_id", "doubanid", "media_id")
    if not subject_id:
        return None, None, "", True
    return (
        _api._value_from_mapping(converted, "title", "name") or title,
        str(subject_id),
        _api._poster_from_douban(converted),
        True,
    )


def _load_douban_media(subject_id: str, title: str, media_type: str, *, _api):
    """按豆瓣 subject ID 回读媒体详情，用于补齐正式名称和海报。"""
    meta = _api.MetaInfo(title)
    meta.type = _api._media_type_for_douban(media_type)
    try:
        return _api._recognize_media(
            meta,
            media_source=_api.MediaSource.Douban,
            media_id=str(subject_id),
        )
    except Exception as err:
        _api.logger.warning(f"回读豆瓣 subject {subject_id} 详情失败：{err}")
        return None


def _load_tmdb_media(tmdb_id: str, title: str, media_type: str, year: str='', *, _api):
    """按 TMDB ID 回读媒体详情，用于取得官方 TMDB 海报。"""
    meta = _api.MetaInfo(title)
    meta.type = _api._media_type_for_douban(media_type)
    if year:
        meta.year = str(year)
    try:
        return _api._recognize_media(
            meta,
            media_source=_api.MediaSource.TMDB,
            media_id=str(tmdb_id),
        )
    except Exception as err:
        _api.logger.warning(f"回读 TMDB {tmdb_id} 详情失败：{err}")
        return None


def _tmdb_poster_for_record(self, title: str, record: Mapping, detail=None, *, _api) -> str:
    """把豆瓣时间记录转换为 TMDB 海报，失败时使用已核对的精确兜底。"""
    if record.get("identity_status") == "verified" and record.get("origin"):
        # 经分季核验后只复用该季的图片依据，不能退回首部的固定海报。
        return str((record.get("season_facts") or {}).get("poster_path") or "")
    source, media_id = _api.identity_from_media(record)
    if not source or not media_id:
        return ""

    # 已经核对过的历史记录直接使用固定 TMDB 地址，避免恢复过程再次受标题、
    # 年份或第三方转换服务波动影响。
    fallback = _api._FOLIO_TMDB_POSTER_FALLBACKS.get(str(media_id)) if source == _api.MediaSource.Douban else None
    if fallback:
        _api.logger.info(f"{title} 使用已核对的 TMDB 海报：{fallback['tmdb_id']}")
        return fallback["poster_path"]

    subject_name = str(record.get("subject_name") or title)
    media_type = str(record.get("type") or "TV")
    year = str(record.get("year") or "")
    detail_source, detail_id = _api.identity_from_media(detail) if detail is not None else (None, None)
    tmdb_id = (
        str(detail_id)
        if detail_source == _api.MediaSource.TMDB and detail_id
        else str(media_id) if source == _api.MediaSource.TMDB else ""
    )
    if source == _api.MediaSource.Douban and not (detail_source == _api.MediaSource.TMDB and detail_id):
        try:
            converted_source, converted_id = _api.convert_identity(
                _api.MediaChain(),
                target_source=_api.MediaSource.TMDB,
                media_source=source,
                media_id=media_id,
                mtype=_api._media_type_for_douban(media_type),
                season=_api._media_season(subject_name, detail),
            )
        except Exception as err:
            _api.logger.warning(f"{title} 豆瓣 ID {media_id} 转换 TMDB 失败：{err}")
            converted_source, converted_id = None, None
        if converted_source == _api.MediaSource.TMDB and converted_id:
            tmdb_id = str(converted_id)

    if tmdb_id:
        tmdb_media = _api._load_tmdb_media(tmdb_id, subject_name, media_type, year=year)
        poster = _api._poster_from_tmdb_media(tmdb_media)
        if poster:
            return poster

    return ""


def _resolve_douban_subject(self, title: str, media_type: str, mediainfo=None, api=None, *, _api):
    """按身份转换、失败记录和严格标题搜索顺序解析豆瓣 subject。"""
    name, subject_id, poster, had_identity = _api._douban_match_from_identity(title, media_type, mediainfo)
    if subject_id:
        return name, subject_id, poster

    wait_record = (self._wait_process or {}).get(title) or {}
    wait_source, wait_id = _api.legacy_identity(
        media_source=wait_record.get("media_source"),
        media_id=wait_record.get("media_id"),
        douban_id=wait_record.get("subject_id"),
    )
    subject_id = str(wait_id or "") if wait_source == _api.MediaSource.Douban else ""
    if subject_id:
        name = wait_record.get("subject_name") or title
        poster = wait_record.get("poster_path") or wait_record.get("poster") or ""
        return name, subject_id, poster

    if had_identity:
        _api.logger.warning(f"{title} 已有媒体身份但未转换出豆瓣 ID，跳过标题兜底")
        return None, None, ""

    dh = api or _api._create_douban_api(self)
    search = f"{title} {getattr(mediainfo, 'year', '')}".strip() if mediainfo and getattr(mediainfo, "year", None) else title
    name, subject_id = dh.get_subject_id(title=search)
    if not subject_id and search != title:
        _api.logger.info(f"带年份搜索无结果，回退到原标题: {title}")
        name, subject_id = dh.get_subject_id(title=title)
    if subject_id and not _api._subject_title_matches(title, name):
        _api.logger.warning(f"豆瓣候选标题不匹配，拒绝写入：{title} -> {name}")
        return None, None, ""
    return name, subject_id, ""
