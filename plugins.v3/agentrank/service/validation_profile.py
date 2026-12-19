"""画像、检索过滤条件与排序输出的结构解析，保留原错误文案。"""

import math
from typing import Any, Iterable, List, Mapping, Optional, Set, Tuple
from ..model.constants import RECOMMENDATION_LIMIT
from ..model.retrieval import ISO_639_1_CODES, MEDIA_TYPES, SORT_OPTIONS, TMDB_GENRE_IDS, RetrievalFilters


from .validation_common import (
    compact_profile_text,
    AgentOutputError,
    ParsedProfile,
    ParsedProfilePlan,
    ParsedEvidenceClaim,
    ParsedRecommendation,
    ParsedRankingOutput,
    _StrictOutputParser,
)


class ProfileOutputParser(_StrictOutputParser):
    """只接受画像 Agent 的稳定 profile 根对象。"""

    def __init__(
        self,
        max_bytes: int = 262_144,
        max_recommendations: int = RECOMMENDATION_LIMIT,
        max_tags: int = 20,
        max_string_chars: int = 200,
        allowed_keyword_ids: Optional[Iterable[int]] = None,
        allowed_genre_ids: Optional[Iterable[int]] = None,
        known_keyword_ids: Optional[Iterable[int]] = None,
    ):
        """设置画像与检索计划的资源边界及可信 ID 集合。"""
        super().__init__(max_bytes, max_recommendations, max_tags, max_string_chars)
        keyword_ids = (
            allowed_keyword_ids
            if allowed_keyword_ids is not None
            else known_keyword_ids
        )
        self._allowed_keyword_ids = frozenset(
            self._positive_ids(keyword_ids or (), "allowed_keyword_ids")
        )
        self._allowed_genre_ids = frozenset(
            self._positive_ids(
                allowed_genre_ids if allowed_genre_ids is not None else TMDB_GENRE_IDS,
                "allowed_genre_ids",
            )
        )

    def with_allowed_keyword_ids(
        self, allowed_keyword_ids: Optional[Iterable[int]] = None
    ) -> "ProfileOutputParser":
        """返回继承当前边界并追加可信关键词 ID 的独立解析器。"""
        return ProfileOutputParser(
            max_bytes=self._max_bytes,
            max_recommendations=self._max_recommendations,
            max_tags=self._max_tags,
            max_string_chars=self._max_string_chars,
            allowed_keyword_ids={
                *self._allowed_keyword_ids,
                *self._positive_ids(
                    allowed_keyword_ids or (), "allowed_keyword_ids"
                ),
            },
            allowed_genre_ids=self._allowed_genre_ids,
        )

    @staticmethod
    def _positive_ids(value: Iterable[int], label: str) -> List[int]:
        """校验 parser 自身使用的可信正整数 ID 集合。"""
        result: List[int] = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                raise ValueError(f"{label} must contain positive integers")
            if item not in result:
                result.append(item)
        return result

    def _id_list(
        self, value: Any, label: str, allowed: Set[int], maximum: int = 20
    ) -> List[int]:
        """读取只允许来自可信集合的唯一整数 ID 列表。"""
        if not isinstance(value, list):
            raise AgentOutputError(f"{label} must be a list")
        if len(value) > maximum:
            raise AgentOutputError(f"{label} exceeds {maximum} ids")
        result: List[int] = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
                raise AgentOutputError(f"{label} must contain positive integer ids")
            if item not in allowed:
                raise AgentOutputError(f"{label} contains unknown id {item}")
            if item in result:
                raise AgentOutputError(f"{label} contains duplicate id {item}")
            result.append(item)
        return result

    def _enum_list(
        self, value: Any, label: str, allowed: Set[str], maximum: int
    ) -> List[str]:
        """读取只允许固定枚举且保持顺序的字符串列表。"""
        if not isinstance(value, list):
            raise AgentOutputError(f"{label} must be a list")
        if len(value) > maximum:
            raise AgentOutputError(f"{label} exceeds {maximum} items")
        result: List[str] = []
        for item in value:
            if not isinstance(item, str) or item not in allowed:
                raise AgentOutputError(f"{label} contains unknown enum {item!r}")
            if item in result:
                raise AgentOutputError(f"{label} contains duplicate enum {item!r}")
            result.append(item)
        return result

    @staticmethod
    def _optional_integer(
        value: Any, label: str, minimum: int, maximum: int
    ) -> Optional[int]:
        """读取允许为空且处于边界内的整数。"""
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise AgentOutputError(f"{label} must be an integer or null")
        if not minimum <= value <= maximum:
            raise AgentOutputError(f"{label} must be between {minimum} and {maximum}")
        return value

    @staticmethod
    def _optional_number(
        value: Any, label: str, minimum: float, maximum: float
    ) -> Optional[float]:
        """读取允许为空且处于边界内的有限数值。"""
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise AgentOutputError(f"{label} must be a number or null")
        numeric = float(value)
        if not math.isfinite(numeric) or not minimum <= numeric <= maximum:
            raise AgentOutputError(f"{label} must be between {minimum} and {maximum}")
        return numeric

    def _ranking_tags(self, value: Any) -> List[str]:
        """读取仅供排序语义使用的自由标签。"""
        if not isinstance(value, list):
            raise AgentOutputError("ranking_tags must be a list")
        if len(value) > self._max_tags:
            raise AgentOutputError(f"ranking_tags exceeds {self._max_tags} tags")
        result: List[str] = []
        for index, item in enumerate(value):
            if not isinstance(item, str):
                raise AgentOutputError(f"ranking_tags[{index}] must be a string")
            text = item.strip()
            if not 1 <= len(text) <= 40:
                raise AgentOutputError(
                    f"ranking_tags[{index}] must contain 1 to 40 characters"
                )
            if any(ord(char) < 32 for char in text):
                raise AgentOutputError(
                    f"ranking_tags[{index}] contains control characters"
                )
            if text in result:
                raise AgentOutputError(f"ranking_tags contains duplicate tag {text!r}")
            result.append(text)
        return result

    def _filters(self, value: Any) -> RetrievalFilters:
        """解析结构化过滤条件并拒绝自由语义与未知字段。"""
        if not isinstance(value, dict):
            raise AgentOutputError("filters must be an object")
        expected = {
            "media_types",
            "genre_ids",
            "keyword_ids",
            "original_languages",
            "year_min",
            "year_max",
            "rating_min",
            "vote_count_min",
            "sort_by",
        }
        self._exact_keys(value, expected, "filters")
        media_types = self._enum_list(
            value["media_types"], "filters.media_types", set(MEDIA_TYPES), 3
        )
        genre_ids = self._id_list(
            value["genre_ids"], "filters.genre_ids", set(self._allowed_genre_ids)
        )
        keyword_ids = self._id_list(
            value["keyword_ids"],
            "filters.keyword_ids",
            set(self._allowed_keyword_ids),
        )
        languages = self._enum_list(
            value["original_languages"],
            "filters.original_languages",
            set(ISO_639_1_CODES),
            10,
        )
        year_min = self._optional_integer(
            value["year_min"], "filters.year_min", 1870, 2100
        )
        year_max = self._optional_integer(
            value["year_max"], "filters.year_max", 1870, 2100
        )
        if year_min is not None and year_max is not None and year_min > year_max:
            raise AgentOutputError("filters.year_min must not exceed year_max")
        rating_min = self._optional_number(
            value["rating_min"], "filters.rating_min", 0.0, 10.0
        )
        vote_count_min = self._optional_integer(
            value["vote_count_min"], "filters.vote_count_min", 0, 2_000_000_000
        )
        sort_by = value["sort_by"]
        if not isinstance(sort_by, str) or sort_by not in SORT_OPTIONS:
            raise AgentOutputError(f"filters.sort_by contains unknown enum {sort_by!r}")
        return RetrievalFilters(
            media_types=tuple(media_types),
            genre_ids=tuple(genre_ids),
            keyword_ids=tuple(keyword_ids),
            original_languages=tuple(languages),
            year_min=year_min,
            year_max=year_max,
            rating_min=rating_min,
            vote_count_min=vote_count_min,
            sort_by=sort_by,
        )

    def _profile(self, value: Any) -> ParsedProfile:
        """解析画像主体字段并保持既有播放计数校验。"""
        if not isinstance(value, dict):
            raise AgentOutputError("profile must be an object")
        self._exact_keys(
            value,
            {"summary", "tags", "negative_tags", "playback_count"},
            "profile",
        )
        playback_count = value["playback_count"]
        if isinstance(playback_count, bool) or not isinstance(playback_count, int):
            raise AgentOutputError("profile.playback_count must be an integer")
        if playback_count < 0:
            raise AgentOutputError("profile.playback_count must be non-negative")
        return ParsedProfile(
            summary=compact_profile_text(
                self._string(value["summary"], "profile.summary", 2000), 200
            ),
            tags=self._tags(value["tags"], "profile.tags"),
            negative_tags=self._tags(value["negative_tags"], "profile.negative_tags"),
            playback_count=playback_count,
        )

    def parse(self, output: str) -> ParsedProfilePlan:
        """解析稳定画像并拒绝检索策略或额外根字段。"""
        value = self._object(output)
        self._exact_keys(value, {"profile"}, "root")
        return ParsedProfilePlan(
            profile=self._profile(value["profile"]),
        )


class RankingOutputParser(_StrictOutputParser):
    """只接受排序 Agent 的独立 recommendations 根对象。"""

    _LEGACY_RECOMMENDATION_KEYS = {
        "candidate_id",
        "reason",
        "summary",
        "match_tags",
        "confidence",
    }
    _RECOMMENDATION_KEYS = {
        "candidate_id",
        "fit_score",
        "reason",
        "summary",
        "match_tags",
        "positive_evidence",
        "counter_evidence",
    }
    _EVIDENCE_KEYS = {"dimension", "user_value", "candidate_value"}
    _EVIDENCE_DIMENSIONS = {
        "type",
        "theme",
        "actor",
        "director",
        "region",
        "year",
        "rating",
        "heat",
        "freshness",
        "similarity",
    }

    def _evidence_claims(
        self,
        value: Any,
        label: str,
        maximum: int = 8,
    ) -> List[ParsedEvidenceClaim]:
        """读取有界证据声明列表并拒绝未知维度或额外字段。"""
        if not isinstance(value, list):
            raise AgentOutputError(f"{label} must be a list")
        if len(value) > maximum:
            raise AgentOutputError(f"{label} exceeds {maximum} items")
        result = []
        for index, item in enumerate(value):
            if not isinstance(item, Mapping):
                raise AgentOutputError(f"{label}[{index}] must be an object")
            self._exact_keys(item, self._EVIDENCE_KEYS, f"{label}[{index}]")
            dimension = self._string(
                item["dimension"], f"{label}[{index}].dimension", 20
            ).casefold()
            if dimension not in self._EVIDENCE_DIMENSIONS:
                raise AgentOutputError(
                    f"{label}[{index}].dimension is unsupported"
                )
            result.append(
                ParsedEvidenceClaim(
                    dimension=dimension,
                    user_value=self._string(
                        item["user_value"],
                        f"{label}[{index}].user_value",
                        80,
                    ),
                    candidate_value=self._string(
                        item["candidate_value"],
                        f"{label}[{index}].candidate_value",
                        80,
                    ),
                )
            )
        return result

    def _recommendation_values(self, output: str) -> List[Any]:
        """读取通过根结构和数量边界校验的推荐原始列表。"""
        value = self._object(output)
        self._exact_keys(value, {"recommendations"}, "root")
        recommendations = value["recommendations"]
        if not isinstance(recommendations, list):
            raise AgentOutputError("recommendations must be a list")
        if len(recommendations) > self._max_recommendations:
            raise AgentOutputError(
                f"recommendations exceeds {self._max_recommendations} items"
            )
        return recommendations

    def _recommendation(
        self,
        item: Any,
        index: int,
        *,
        ignore_extra_keys: bool = False,
    ) -> ParsedRecommendation:
        """解析一条推荐，可在补选阶段忽略已记录的无关额外字段。"""
        if not isinstance(item, dict):
            raise AgentOutputError(f"recommendations[{index}] must be an object")
        normalized = dict(item)
        if "reason" not in normalized and "summary" in normalized:
            normalized["reason"] = normalized["summary"]
        if "summary" not in normalized and "reason" in normalized:
            normalized["summary"] = ""
        actual_keys = set(normalized)
        schema_keys = (
            self._RECOMMENDATION_KEYS
            if self._RECOMMENDATION_KEYS <= actual_keys
            else self._LEGACY_RECOMMENDATION_KEYS
            if self._LEGACY_RECOMMENDATION_KEYS <= actual_keys
            else None
        )
        if schema_keys is None:
            raise AgentOutputError(
                f"recommendations[{index}] must use the evidence schema"
            )
        if ignore_extra_keys:
            normalized = {
                key: normalized[key] for key in schema_keys
            }
        else:
            self._exact_keys(
                normalized,
                schema_keys,
                f"recommendations[{index}]",
            )
        confidence = normalized.get("confidence")
        if schema_keys == self._LEGACY_RECOMMENDATION_KEYS and (
            isinstance(confidence, bool) or not isinstance(confidence, int)
        ):
            raise AgentOutputError(
                f"recommendations[{index}].confidence must be an integer"
            )
        fit_score = (
            confidence
            if schema_keys == self._LEGACY_RECOMMENDATION_KEYS
            else normalized.get("fit_score")
        )
        if schema_keys == self._RECOMMENDATION_KEYS and (
            isinstance(fit_score, bool)
            or not isinstance(fit_score, int)
            or not 0 <= fit_score <= 100
        ):
            raise AgentOutputError(
                f"recommendations[{index}].fit_score must be an integer between 0 and 100"
            )
        return ParsedRecommendation(
            candidate_id=self._string(
                normalized["candidate_id"],
                f"recommendations[{index}].candidate_id",
                128,
            ),
            summary=self._string(
                normalized["summary"], f"recommendations[{index}].summary", 100
            ),
            reason=self._string(
                normalized["reason"], f"recommendations[{index}].reason", 100
            ),
            match_tags=self._tags(
                normalized["match_tags"],
                f"recommendations[{index}].match_tags",
                10,
            ),
            confidence=confidence,
            fit_score=fit_score,
            positive_evidence=(
                self._evidence_claims(
                    normalized["positive_evidence"],
                    f"recommendations[{index}].positive_evidence",
                )
                if schema_keys == self._RECOMMENDATION_KEYS
                else []
            ),
            counter_evidence=(
                self._evidence_claims(
                    normalized["counter_evidence"],
                    f"recommendations[{index}].counter_evidence",
                )
                if schema_keys == self._RECOMMENDATION_KEYS
                else []
            ),
        )

    def parse(self, output: str) -> ParsedRankingOutput:
        """解析推荐列表并拒绝任何画像字段。"""
        recommendations = [
            self._recommendation(item, index)
            for index, item in enumerate(self._recommendation_values(output))
        ]
        return ParsedRankingOutput(recommendations=recommendations)

    def parse_recoverable(
        self, output: str
    ) -> Tuple[ParsedRankingOutput, List[str]]:
        """逐条恢复补选输出，保留合法条目并返回结构告警。"""
        recommendations: List[ParsedRecommendation] = []
        warnings: List[str] = []
        for index, item in enumerate(self._recommendation_values(output)):
            extra_keys = (
                sorted(
                    set(item)
                    - (
                        self._RECOMMENDATION_KEYS
                        if self._RECOMMENDATION_KEYS <= set(item)
                        else self._LEGACY_RECOMMENDATION_KEYS
                    )
                )
                if isinstance(item, dict)
                else []
            )
            try:
                recommendation = self._recommendation(
                    item,
                    index,
                    ignore_extra_keys=True,
                )
            except AgentOutputError as error:
                warnings.append(str(error))
                continue
            if extra_keys:
                warnings.append(
                    f"recommendations[{index}] ignored extra keys {extra_keys}"
                )
            recommendations.append(recommendation)
        return ParsedRankingOutput(recommendations=recommendations), warnings
