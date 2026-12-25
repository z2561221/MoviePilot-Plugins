"""候选类型、观看状态、媒体库与订阅过滤。"""

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from ..model.candidate import Candidate, normalize_library_state, typed_tmdb_candidate_id
from ..model.retrieval import RetrievalPlan


class CandidateFilter:
    """识别前后使用同一组候选过滤规则。"""

    @staticmethod
    def _field(value: Any, name: str) -> Any:
        """兼容映射与领域对象读取安全字段。"""
        if isinstance(value, Mapping):
            return value.get(name)
        return getattr(value, name, None)

    @classmethod
    def _completed_candidate_ids(cls, samples: Iterable[Any]) -> Set[str]:
        """从 Playback Reporting 样本提取已看完的类型化身份。"""
        result: Set[str] = set()
        for sample in samples:
            if not bool(cls._field(sample, "completed")):
                continue
            stable_id = cls._field(sample, "stable_id")
            try:
                result.add(typed_tmdb_candidate_id(stable_id))
                continue
            except ValueError:
                pass
            try:
                result.add(
                    typed_tmdb_candidate_id(
                        cls._field(sample, "tmdb_id"),
                        cls._field(sample, "media_type"),
                    )
                )
            except ValueError:
                continue
        return result

    @staticmethod
    def _negative_match(candidate: Candidate, keywords: Iterable[Any]) -> bool:
        """对可信候选文本执行大小写与空白无关的负向关键词匹配。"""
        values = [
            candidate.title,
            candidate.original_title,
            candidate.overview,
            *candidate.genres,
            *candidate.regions,
            *candidate.actors,
            *candidate.directors,
            candidate.metadata.get("category", ""),
        ]
        searchable = [
            "".join(str(value or "").casefold().split())
            for value in values
            if str(value or "").strip()
        ]
        for keyword in keywords:
            needle = "".join(str(keyword or "").casefold().split())
            if needle and any(needle in value for value in searchable):
                return True
        return False

    @staticmethod
    def _metadata_values(candidate: Candidate, name: str) -> List[str]:
        """读取候选 metadata 中可作为过滤线索的字符串列表。"""
        value = candidate.metadata.get(name, "")
        if isinstance(value, (list, tuple, set)):
            items = value
        else:
            items = [value]
        return [str(item).strip() for item in items if str(item or "").strip()]

    @classmethod
    def _has_animation_hint(
        cls, candidate: Candidate, include_requested_type: bool = False
    ) -> bool:
        """判断识别前候选是否带有动画事实线索。"""
        genre_ids = {
            item.casefold()
            for item in cls._metadata_values(candidate, "genre_ids")
        }
        if "16" in genre_ids:
            return True
        texts = [
            *candidate.genres,
            candidate.metadata.get("category", ""),
        ]
        if include_requested_type:
            texts.append(candidate.metadata.get("requested_media_type", ""))
        haystack = " ".join(str(item or "") for item in texts).casefold()
        return any(
            token in haystack
            for token in ("animation", "anime", "动画", "动漫", "番剧")
        )

    @classmethod
    def _media_type_matches_filter(
        cls,
        candidate: Candidate,
        allowed: Set[str],
        allow_animation_hints: bool = False,
    ) -> bool:
        """按过滤条件判断候选媒体类型是否可进入下一阶段。"""
        candidate_type = str(candidate.media_type or "").strip().casefold()
        if candidate_type in allowed:
            return True
        if allow_animation_hints and "anime" in allowed:
            return cls._has_animation_hint(candidate, include_requested_type=True)
        return False

    @staticmethod
    def _typed_identity(candidate: Candidate) -> str:
        """从 V3 TMDB 主身份与基础媒体类型生成候选最终身份。"""
        if candidate.media_source != "themoviedb":
            raise ValueError("candidate primary identity is not TMDB")
        return typed_tmdb_candidate_id(
            candidate.media_id,
            candidate.media_type,
            candidate.metadata.get("mp_media_type", ""),
        )

    def _subscribed_candidate_ids(self) -> Set[str]:
        """通过全局订阅适配器读取所有用户名下的类型化身份。"""
        if self._subscription_adapter is None:
            return set()
        candidate_ids = getattr(self._subscription_adapter, "candidate_ids", None)
        if not callable(candidate_ids):
            raise RuntimeError("subscription adapter does not expose candidate_ids")
        return set(candidate_ids() or set())

    def _library_candidate_ids(self, candidates: Iterable[Candidate]) -> Set[str]:
        """批量读取媒体库身份；旧适配器回退为兼容逐条检查。"""
        items = list(candidates or ())
        if self._library_adapter is None or not items:
            return set()
        candidate_ids = getattr(self._library_adapter, "candidate_ids", None)
        if callable(candidate_ids):
            result = candidate_ids(items)
            if result is None:
                raise RuntimeError("媒体库状态查询失败")
            return set(result)
        return {
            candidate.candidate_id
            for candidate in items
            if self._library_adapter.exists(candidate)
        }

    def _library_candidate_states(self, candidates: Iterable[Candidate]) -> Dict[str, Optional[bool]]:
        """优先使用逐项三态查询，并兼容旧适配器的完整身份集合。"""
        items = list(candidates)
        if self._library_adapter is None:
            return {item.candidate_id: None for item in items}
        lookup = getattr(self._library_adapter, "candidate_states", None)
        if callable(lookup):
            states = lookup(items)
            if not isinstance(states, Mapping):
                raise RuntimeError("媒体库状态响应无效")
            return {
                item.candidate_id: normalize_library_state(states.get(item.candidate_id))
                for item in items
            }
        present = self._library_candidate_ids(items)
        return {item.candidate_id: item.candidate_id in present for item in items}

    @classmethod
    def _cheap_filter_reason(
        cls,
        candidate: Candidate,
        retrieval_plan: Optional[RetrievalPlan],
        negative_keywords: Iterable[str],
    ) -> str:
        """在媒体识别前执行只依赖来源字段的廉价硬过滤。"""
        filters = retrieval_plan.filters if retrieval_plan is not None else None
        if filters and filters.media_types:
            allowed = set(filters.media_types)
            if not cls._media_type_matches_filter(
                candidate, allowed, allow_animation_hints=True
            ):
                return "media_type"
        if filters and candidate.year is not None:
            if filters.year_min is not None and candidate.year < filters.year_min:
                return "year"
            if filters.year_max is not None and candidate.year > filters.year_max:
                return "year"
        if cls._negative_match(candidate, negative_keywords):
            return "negative_keyword"
        return ""

    @classmethod
    def _recognition_priority(
        cls, candidate: Candidate, retrieval_plan: Optional[RetrievalPlan]
    ) -> Tuple[float, ...]:
        """按来源现有事实生成媒体识别优先级，不表达最终用户契合度。"""
        filters = retrieval_plan.filters if retrieval_plan is not None else None
        type_match = 1.0
        if filters and filters.media_types:
            type_match = float(
                cls._media_type_matches_filter(
                    candidate,
                    set(filters.media_types),
                    allow_animation_hints=True,
                )
            )
        rating = float(candidate.rating or 0.0)
        popularity = float(candidate.popularity or 0.0)
        freshness = float(candidate.year or 0)
        completeness = float(
            sum(
                bool(value)
                for value in (
                    candidate.year,
                    candidate.original_title,
                    candidate.overview,
                    candidate.rating,
                    candidate.popularity,
                    candidate.release_date,
                )
            )
        )
        return type_match, completeness, rating, popularity, freshness

    @classmethod
    def _playback_candidate_statuses(cls, samples: Iterable[Any]) -> Dict[str, str]:
        """把非完成播放事实压缩为候选可展示的观看状态。"""
        result: Dict[str, str] = {}
        for sample in samples or ():
            stable_id = cls._field(sample, "stable_id")
            candidate_id = ""
            try:
                candidate_id = typed_tmdb_candidate_id(stable_id)
            except ValueError:
                try:
                    candidate_id = typed_tmdb_candidate_id(
                        cls._field(sample, "tmdb_id"),
                        cls._field(sample, "media_type"),
                    )
                except ValueError:
                    continue
            if bool(cls._field(sample, "completed")):
                result[candidate_id] = "completed"
                continue
            watched_events = max(
                int(cls._field(sample, "play_count") or 0),
                int(cls._field(sample, "watched_episode_count") or 0),
                int(cls._field(sample, "completed_episode_count") or 0),
                int(cls._field(sample, "watch_minutes") or 0),
            )
            if watched_events > 0:
                result[candidate_id] = "partial"
            else:
                result.setdefault(candidate_id, "unknown")
        return result
