"""Provide built-in MoviePilot discovery source execution and result models."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

from .discovery_request import DEFAULT_RAW_FETCH_LIMIT, ProviderRequest


@dataclass
class RawDiscoveredItem:
    """表示带受信来源标签的原始发现条目。"""

    source: str
    payload: Any
    mediaid_prefix: str = ""
    layer: str = "exact"
    requested_media_type: str = ""


@dataclass
class DiscoveryFetchResult:
    """表示多来源读取结果、请求配方与独立失败证据。"""

    items: List[RawDiscoveredItem] = field(default_factory=list)
    source_errors: Dict[str, str] = field(default_factory=dict)
    rejected_sources: List[str] = field(default_factory=list)
    source_counts: Dict[str, int] = field(default_factory=dict)
    request_recipes: List[Dict[str, Any]] = field(default_factory=list)
    raw_limit: int = DEFAULT_RAW_FETCH_LIMIT
    layer_counts: Dict[str, int] = field(default_factory=dict)


class MoviePilotProvider:
    """执行类型化请求并复用 MoviePilot 推荐与探索 chain。"""

    def __init__(
        self, handlers: Optional[Mapping[str, Callable[[ProviderRequest], Iterable[Any]]]] = None
    ):
        """允许测试注入方法 handler；运行时使用宿主 chain。"""
        self._handlers = dict(handlers or {})

    @staticmethod
    def _douban_public(request: ProviderRequest) -> List[Any]:
        """通过 DoubanChain 读取公共热门电影、剧集与动画。"""
        from app.chain.douban import DoubanChain

        chain = DoubanChain()
        each_count = max(1, (request.limit + 2) // 3)
        page = int(request.params["page"])
        rows = list(chain.movie_hot(page=page, count=each_count) or [])
        rows.extend(chain.tv_hot(page=page, count=each_count) or [])
        rows.extend(chain.tv_animation(page=page, count=each_count) or [])
        return rows[: request.limit]

    @staticmethod
    def _tmdb_discover(request: ProviderRequest) -> List[Any]:
        """通过 TmdbChain 按白名单配方读取电影或剧集。"""
        from app.chain.tmdb import TmdbChain
        from app.schemas.types import MediaType

        media_type = MediaType.MOVIE if request.media_type == "movie" else MediaType.TV
        rows = TmdbChain().tmdb_discover(mtype=media_type, **dict(request.params))
        return list(rows or [])[: request.limit]

    @staticmethod
    def _bangumi_discover(request: ProviderRequest) -> List[Any]:
        """通过 BangumiChain 读取高排名番剧。"""
        from app.chain.bangumi import BangumiChain

        rows = BangumiChain().discover(limit=request.limit, **dict(request.params))
        return list(rows or [])[: request.limit]

    @staticmethod
    def _anilist_public(request: ProviderRequest) -> List[Any]:
        """读取 MoviePilot 内置 AniList 趋势榜与本季热门榜。"""
        from app.chain.anilist import AniListChain

        chain = AniListChain()
        each_count = max(1, (request.limit + 1) // 2)
        page = int(request.params["page"])
        rows = list(chain.trending(page=page, count=each_count) or [])
        rows.extend(
            chain.popular_this_season(page=page, count=each_count) or []
        )
        return rows[: request.limit]

    @staticmethod
    def _tmdb_recommend(request: ProviderRequest) -> List[Any]:
        """通过 TmdbChain 按播放种子读取相关推荐。"""
        from app.chain.tmdb import TmdbChain

        chain = TmdbChain()
        tmdbid = int(request.params["tmdbid"])
        rows = (
            chain.movie_recommend(tmdbid)
            if request.media_type == "movie"
            else chain.tv_recommend(tmdbid)
        )
        return list(rows or [])[: request.limit]

    def execute(self, request: ProviderRequest) -> List[Any]:
        """执行一个已校验请求并强制应用请求上限。"""
        if not isinstance(request, ProviderRequest):
            raise ValueError("provider request is required")
        handler = self._handlers.get(request.method)
        if handler is None:
            handler = {
                "douban_public": self._douban_public,
                "tmdb_discover": self._tmdb_discover,
                "bangumi_discover": self._bangumi_discover,
                "anilist_public": self._anilist_public,
                "tmdb_recommend": self._tmdb_recommend,
            }[request.method]
        return list(handler(request) or [])[: request.limit]
