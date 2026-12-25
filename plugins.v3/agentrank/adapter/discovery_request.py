"""Validate MoviePilot discovery provider requests against fixed source contracts."""

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Optional

from ..model.retrieval import ISO_639_1_CODES, SORT_OPTIONS, TMDB_GENRE_IDS


DEFAULT_RAW_FETCH_LIMIT = 45
RECALL_LAYER_ORDER = ("exact", "relaxed", "adjacent", "public_recommend")
RECALL_LAYER_NAMES = frozenset(RECALL_LAYER_ORDER)


PROVIDER_METHOD_CONTRACTS = {
    "douban_public": {
        "provider": "douban",
        "mode": "discover",
        "params": frozenset({"page"}),
    },
    "tmdb_discover": {
        "provider": "tmdb",
        "mode": "discover",
        "params": frozenset(
            {
                "sort_by",
                "with_genres",
                "with_original_language",
                "with_keywords",
                "with_watch_providers",
                "vote_average",
                "vote_count",
                "release_date",
                "page",
            }
        ),
    },
    "bangumi_discover": {
        "provider": "bangumi",
        "mode": "discover",
        "params": frozenset({"type", "cat", "sort", "year", "offset"}),
    },
    "anilist_public": {
        "provider": "anilist",
        "mode": "recommend",
        "params": frozenset({"page"}),
    },
    "tmdb_recommend": {
        "provider": "tmdb",
        "mode": "recommend",
        "params": frozenset({"tmdbid"}),
    },
}


SOURCE_MEDIAID_PREFIXES = {
    "douban": "douban",
    "tmdb": "themoviedb",
    "tmdb_movies": "themoviedb",
    "tmdb_tv": "themoviedb",
    "tmdb_recommend": "themoviedb",
    "bangumi": "bangumi",
    "anilist": "anilist",
}


def _trusted_mediaid_prefix(source: Any) -> str:
    """返回内置来源对应的 MoviePilot 受信媒体前缀。"""
    return SOURCE_MEDIAID_PREFIXES.get(str(source or "").strip(), "")


def _positive_integer(value: Any, label: str) -> int:
    """读取正整数参数并拒绝布尔值和字符串注入。"""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value


def _id_expression(value: Any, allowed: Optional[set] = None) -> str:
    """校验由竖线连接的正整数 ID 表达式。"""
    text = str(value or "")
    if not text:
        return ""
    if not re.fullmatch(r"[1-9]\d*(?:\|[1-9]\d*)*", text):
        raise ValueError("provider ID expression is invalid")
    identifiers = [int(item) for item in text.split("|")]
    if len(identifiers) > 20:
        raise ValueError("provider ID expression exceeds 20 IDs")
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("provider ID expression contains duplicates")
    if allowed is not None and any(item not in allowed for item in identifiers):
        raise ValueError("provider ID expression contains an unknown ID")
    return text


@dataclass(frozen=True)
class ProviderRequest:
    """表示一个仅含白名单参数的 MoviePilot Provider 请求。"""

    request_id: str
    source: str
    provider: str
    mode: str
    method: str
    media_type: str
    limit: int
    params: Mapping[str, Any] = field(default_factory=dict)
    layer: str = "exact"

    def __post_init__(self) -> None:
        """校验方法契约、媒体类型、配额和参数键值。"""
        request_id = str(self.request_id or "").strip()
        source = str(self.source or "").strip()
        if not re.fullmatch(r"[a-z0-9:_-]{1,96}", request_id):
            raise ValueError("provider request_id is invalid")
        if not re.fullmatch(r"[a-z0-9:_-]{1,64}", source):
            raise ValueError("provider source is invalid")
        layer = str(self.layer or "").strip()
        if layer not in RECALL_LAYER_NAMES:
            raise ValueError("provider recall layer is invalid")
        contract = PROVIDER_METHOD_CONTRACTS.get(self.method)
        if contract is None:
            raise ValueError("provider method is not allowed")
        if self.provider != contract["provider"] or self.mode != contract["mode"]:
            raise ValueError("provider method contract mismatch")
        if self.media_type not in {"movie", "tv", "anime", "mixed"}:
            raise ValueError("provider media_type is invalid")
        if isinstance(self.limit, bool) or not isinstance(self.limit, int):
            raise ValueError("provider limit must be an integer")
        if not 1 <= self.limit <= DEFAULT_RAW_FETCH_LIMIT:
            raise ValueError(
                f"provider limit must be between 1 and {DEFAULT_RAW_FETCH_LIMIT}"
            )
        if not isinstance(self.params, Mapping):
            raise ValueError("provider params must be a mapping")
        params = dict(self.params)
        if set(params) != set(contract["params"]):
            raise ValueError("provider params do not match the method whitelist")
        self._validate_params(params)
        object.__setattr__(self, "request_id", request_id)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "layer", layer)
        object.__setattr__(self, "params", MappingProxyType(params))

    def _validate_params(self, params: Dict[str, Any]) -> None:
        """按 MoviePilot chain 签名校验白名单参数值。"""
        if self.method == "douban_public":
            page = params["page"]
            if (
                self.media_type != "mixed"
                or isinstance(page, bool)
                or not isinstance(page, int)
                or not 1 <= page <= 10
            ):
                raise ValueError("douban public page is invalid")
            return
        if self.method == "bangumi_discover":
            if (
                self.media_type != "anime"
                or params["type"] != 2
                or params["cat"] is not None
                or params["sort"] != "rank"
            ):
                raise ValueError("bangumi discovery params are invalid")
            offset = params["offset"]
            if (
                isinstance(offset, bool)
                or not isinstance(offset, int)
                or not 0 <= offset <= 1500
            ):
                raise ValueError("bangumi discovery offset is invalid")
            year = params["year"]
            if year is not None and (
                isinstance(year, bool)
                or not isinstance(year, int)
                or not 1870 <= year <= 2100
            ):
                raise ValueError("bangumi year is invalid")
            return
        if self.method == "anilist_public":
            page = params["page"]
            if (
                self.media_type != "anime"
                or isinstance(page, bool)
                or not isinstance(page, int)
                or not 1 <= page <= 10
            ):
                raise ValueError("anilist public page is invalid")
            return
        if self.method == "tmdb_recommend":
            _positive_integer(params["tmdbid"], "tmdbid")
            if self.media_type not in {"movie", "tv"}:
                raise ValueError("tmdb recommendation media_type is invalid")
            return
        if self.media_type not in {"movie", "tv"}:
            raise ValueError("tmdb discovery media_type is invalid")
        if params["sort_by"] not in SORT_OPTIONS:
            raise ValueError("tmdb sort_by is invalid")
        _id_expression(params["with_genres"], set(TMDB_GENRE_IDS))
        _id_expression(params["with_keywords"])
        language = str(params["with_original_language"] or "")
        if language and language not in ISO_639_1_CODES:
            raise ValueError("tmdb original language is invalid")
        if params["with_watch_providers"] != "":
            raise ValueError("tmdb watch provider filter is not allowed")
        rating = params["vote_average"]
        if isinstance(rating, bool) or not isinstance(rating, (int, float)):
            raise ValueError("tmdb vote_average is invalid")
        if not 0 <= float(rating) <= 10:
            raise ValueError("tmdb vote_average is out of range")
        votes = params["vote_count"]
        if (
            isinstance(votes, bool)
            or not isinstance(votes, int)
            or not 0 <= votes <= 2_000_000_000
        ):
            raise ValueError("tmdb vote_count is invalid")
        release_date = str(params["release_date"] or "")
        if release_date:
            if not re.fullmatch(r"\d{4}-01-01", release_date):
                raise ValueError("tmdb release_date is invalid")
            if not 1870 <= int(release_date[:4]) <= 2100:
                raise ValueError("tmdb release_date is out of range")
        page = params["page"]
        if (
            isinstance(page, bool)
            or not isinstance(page, int)
            or not 1 <= page <= 10
        ):
            raise ValueError("tmdb discovery page is invalid")

    def recipe(self) -> Dict[str, Any]:
        """返回不含秘密、可写入运行历史的请求配方。"""
        return {
            "request_id": self.request_id,
            "source": self.source,
            "provider": self.provider,
            "mode": self.mode,
            "method": self.method,
            "media_type": self.media_type,
            "layer": self.layer,
            "limit": self.limit,
            "params": dict(self.params),
        }
