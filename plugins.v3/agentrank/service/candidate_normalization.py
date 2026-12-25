"""多来源候选身份与字段规范化、去重合并。"""

from collections import deque
import re
from typing import Any, Deque, Dict, Iterable, List, Mapping, Optional

from ..adapter.discovery import RawDiscoveredItem
from ..model.candidate import Candidate, normalize_title_names, typed_tmdb_candidate_id


_MEDIAID_PREFIX_PATTERN = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
_MEDIAID_PREFIX_ALIASES = {
    "tmdb": "tmdb",
    "themoviedb": "tmdb",
    "douban": "douban",
    "bangumi": "bangumi",
    "bgm": "bangumi",
    "anilist": "anilist",
    "tvdb": "tvdb",
    "imdb": "imdb",
}


class CandidateNormalization:
    """规范化来源记录，按主身份合并重复候选。"""

    @staticmethod
    def _mapping(payload: Any) -> Dict[str, Any]:
        """将字典或 MediaInfo 转为独立字典；其他类型拒绝。"""
        if isinstance(payload, Mapping):
            return dict(payload)
        if hasattr(payload, "to_dict"):
            value = payload.to_dict()
            if isinstance(value, Mapping):
                return dict(value)
        if hasattr(payload, "model_dump"):
            value = payload.model_dump()
            if isinstance(value, Mapping):
                return dict(value)
        raise ValueError("candidate payload must be a mapping")

    @staticmethod
    def _first(data: Mapping[str, Any], *names: str) -> Any:
        """返回别名列表中的第一个非空字段。"""
        for name in names:
            if data.get(name) not in (None, ""):
                return data.get(name)
        return None

    @staticmethod
    def _mediaid_prefix(value: Any) -> str:
        """校验并规范 MoviePilot 通用媒体来源前缀。"""
        text = str(value or "").strip().casefold()
        if not text:
            return ""
        normalized = _MEDIAID_PREFIX_ALIASES.get(text, text)
        if not _MEDIAID_PREFIX_PATTERN.fullmatch(normalized):
            raise ValueError("extension mediaid_prefix is invalid")
        return normalized

    @classmethod
    def _source_ids(
        cls, data: Mapping[str, Any], trusted_prefix: str
    ) -> Dict[str, str]:
        """只提取受支持的媒体标识，并校验扩展源前缀。"""
        aliases = {
            "tmdb": ("tmdb_id", "tmdbid", "themoviedb", "themoviedb_id"),
            "douban": ("douban_id", "doubanid"),
            "bangumi": ("bangumi_id", "bangumiid", "bgm", "bgm_id"),
            "anilist": ("anilist_id", "anilistid"),
            "tvdb": ("tvdb_id", "tvdbid"),
            "imdb": ("imdb_id", "imdbid"),
        }
        ids = {
            target: str(value)
            for target, names in aliases.items()
            if (value := cls._first(data, *names)) not in (None, "")
        }
        media_id = cls._first(data, "media_id", "mediaid")
        payload_prefix_value = cls._first(data, "mediaid_prefix", "media_source")
        if payload_prefix_value in (None, "") and media_id not in (None, ""):
            payload_prefix_value = data.get("source")
        payload_prefix = cls._mediaid_prefix(payload_prefix_value)
        expected_prefix = cls._mediaid_prefix(trusted_prefix)
        if expected_prefix and payload_prefix and payload_prefix != expected_prefix:
            raise ValueError("extension mediaid_prefix mismatch")
        resolved_prefix = payload_prefix or expected_prefix
        if media_id not in (None, "") and resolved_prefix:
            ids[resolved_prefix] = str(media_id)
        return ids

    @staticmethod
    def _candidate_id(ids: Mapping[str, str], media_type: str) -> str:
        """优先生成类型化 TMDB 身份，否则保留待识别来源身份。"""
        if ids.get("tmdb"):
            try:
                return typed_tmdb_candidate_id(ids["tmdb"], media_type)
            except ValueError:
                pass
        for name in ("douban", "bangumi", "anilist", "tvdb", "imdb"):
            if ids.get(name):
                return f"{name}:{ids[name]}"
        for name, media_id in ids.items():
            if name != "tmdb" and media_id:
                return f"{name}:{media_id}"
        raise ValueError("candidate requires a traceable media id")

    @classmethod
    def _media_type(cls, data: Mapping[str, Any], source: str) -> str:
        """仅按来源载荷规范化候选媒体类型，不把来源名称当作类型。"""
        raw = str(cls._first(data, "media_type", "type", "category") or "").lower()
        if any(token in raw for token in ("anime", "动漫", "动画")):
            return "anime"
        if any(token in raw for token in ("movie", "电影")):
            return "movie"
        if any(token in raw for token in ("tv", "电视剧", "剧集")):
            return "tv"
        if source == "tmdb_movies":
            return "movie"
        if source in {"tmdb_tv", "bangumi"}:
            return "tv"
        if source == "anilist":
            return "anime"
        return "unknown"

    @staticmethod
    def _number(value: Any) -> Optional[float]:
        """把可用数值转为浮点，无效时返回空。"""
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _strings(value: Any) -> List[str]:
        """把来源字段规范化为唯一字符串列表。"""
        if value is None:
            return []
        items = value if isinstance(value, (list, tuple, set)) else [value]
        result: List[str] = []
        for item in items:
            if isinstance(item, Mapping):
                item = item.get("name") or item.get("title")
            text = str(item or "").strip()
            if text and text not in result:
                result.append(text)
        return result

    @classmethod
    def _normalize(cls, raw: RawDiscoveredItem) -> Candidate:
        """从不可信 payload 中仅选择候选 schema 允许的字段。"""
        data = cls._mapping(raw.payload)
        title = str(cls._first(data, "title", "name") or "").strip()
        if not title:
            raise ValueError("candidate title is required")
        ids = cls._source_ids(data, raw.mediaid_prefix)
        release_date = str(
            cls._first(data, "release_date", "first_air_date", "air_date") or ""
        )
        raw_year = cls._first(data, "year") or release_date[:4]
        try:
            year = int(raw_year) if raw_year else None
        except (TypeError, ValueError):
            year = None
        safe_metadata: Dict[str, Any] = {}
        original_language = cls._first(data, "original_language", "language")
        if original_language:
            safe_metadata["original_language"] = str(original_language)
        requested_media_type = str(
            getattr(raw, "requested_media_type", "") or ""
        ).strip().casefold()
        if requested_media_type in {"movie", "tv", "anime"}:
            safe_metadata["requested_media_type"] = requested_media_type
        genre_ids = cls._strings(cls._first(data, "genre_ids", "genreIds"))
        if genre_ids:
            safe_metadata["genre_ids"] = genre_ids
        category = cls._first(data, "category")
        if category:
            safe_metadata["category"] = str(category)
        media_type = cls._media_type(data, raw.source)
        original_title = str(
            cls._first(data, "original_title", "original_name") or ""
        ).strip()
        return Candidate(
            candidate_id=cls._candidate_id(ids, media_type),
            title=title,
            media_type=media_type,
            year=year,
            source_ids=ids,
            sources=[raw.source],
            original_title=original_title,
            names=normalize_title_names(
                [
                    cls._first(data, "names", "aliases", "titles"),
                    cls._first(data, "en_title", "english_title"),
                    cls._first(data, "hk_title", "hongkong_title"),
                    cls._first(data, "tw_title", "taiwan_title"),
                    cls._first(data, "jp_title", "japanese_title"),
                ],
                excluded=(title, original_title),
            ),
            overview=str(cls._first(data, "overview", "description") or ""),
            poster_path=str(cls._first(data, "poster_path", "poster") or ""),
            backdrop_path=str(cls._first(data, "backdrop_path", "backdrop") or ""),
            rating=cls._number(cls._first(data, "vote_average", "vote", "rating", "score")),
            popularity=cls._number(cls._first(data, "popularity", "heat")),
            release_date=release_date,
            genres=cls._strings(cls._first(data, "genres", "genre")),
            regions=cls._strings(cls._first(data, "regions", "region", "countries")),
            actors=cls._strings(cls._first(data, "actors", "actor", "casts")),
            directors=cls._strings(cls._first(data, "directors", "director")),
            metadata=safe_metadata,
        )

    @staticmethod
    def _merge(target: Candidate, incoming: Candidate) -> None:
        """合并重复候选的来源、标识和缺失展示字段。"""
        for source in incoming.sources:
            if source not in target.sources:
                target.sources.append(source)
        target.source_ids.update(incoming.source_ids)
        for name in (
            "original_title",
            "overview",
            "poster_path",
            "backdrop_path",
            "release_date",
        ):
            if not getattr(target, name) and getattr(incoming, name):
                setattr(target, name, getattr(incoming, name))
        target.names = normalize_title_names(
            [target.names, incoming.names],
            excluded=(target.title, target.original_title),
        )
        if target.year is None:
            target.year = incoming.year
        if target.rating is None:
            target.rating = incoming.rating
        if target.popularity is None:
            target.popularity = incoming.popularity
        for name in ("genres", "regions", "actors", "directors"):
            values = getattr(target, name)
            for item in getattr(incoming, name):
                if item not in values:
                    values.append(item)
        target.metadata.update(incoming.metadata)

    @staticmethod
    def _round_robin(items: Iterable[RawDiscoveredItem]) -> Iterable[RawDiscoveredItem]:
        """按来源轮询原始候选，避免固定来源顺序抢占全局上限。"""
        queues: Dict[str, Deque[RawDiscoveredItem]] = {}
        for item in items:
            queues.setdefault(item.source, deque()).append(item)
        active_sources = list(queues)
        while active_sources:
            next_sources: List[str] = []
            for source in active_sources:
                queue = queues[source]
                if queue:
                    yield queue.popleft()
                if queue:
                    next_sources.append(source)
            active_sources = next_sources

    @staticmethod
    def _source_counts(candidates: Iterable[Candidate]) -> Dict[str, int]:
        """统计最终候选中每个受信来源的覆盖数量。"""
        counts: Dict[str, int] = {}
        for candidate in candidates:
            for source in candidate.sources:
                counts[source] = counts.get(source, 0) + 1
        return counts
