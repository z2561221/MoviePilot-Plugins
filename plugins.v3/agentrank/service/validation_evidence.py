"""validation_evidence 子域操作；共享门面实例的状态、锁与兼容方法，不反向导入门面。"""

import re
from typing import Any, Iterable, List, Mapping, Sequence, Set, Tuple
from ..model.candidate import Candidate


from .validation_common import (
    EXPLICIT_PLAYBACK_TITLE_PATTERN,
    PLAYBACK_EXAMPLE_PATTERN,
    PERSON_HISTORY_PATTERN,
    USER_HISTORY_CUE_PATTERN,
    CANDIDATE_ROLE_CLAIM_PATTERN,
    PLAYBACK_CLAIM_SPLIT_PATTERN,
    CLAIM_DIGIT_ALIASES,
    CLAIM_NOISE_TERMS,
    CLAIM_CONNECTOR_TERMS,
    PLAYBACK_GENERIC_MARKER_PATTERN,
    PLAYBACK_DISPLAY_NOISE_TERMS,
    GENERIC_PLAYBACK_QUANTITY_TERMS,
    GENERIC_PLAYBACK_NOUN_TERMS,
    GENERIC_PLAYBACK_CATEGORY_TERMS,
    REGION_LABELS,
)


def _match_tags(tags: Sequence[str]) -> List[str]:
    """返回单项不超过五字、去重且保持顺序的标签。"""
    result: List[str] = []
    for item in tags or []:
        text = "".join(str(item or "").split()).strip("，。；、|/")[:5]
        text = REGION_LABELS.get(text.upper(), text)
        if text and text not in result:
            result.append(text)
    return result

def _supported_tag(tag: str, evidence: Sequence[str]) -> bool:
    """判断短标签能否回溯到一项明确证据。"""
    normalized = ["".join(str(item or "").split()) for item in evidence]
    return any(tag in item or item in tag for item in normalized if item)

def _mentioned_in_reason(label: str, reason: str) -> bool:
    """判断理由是否明确提到完整标签或其地区与主题组合。"""
    normalized_label = "".join(str(label or "").split())
    normalized_reason = "".join(str(reason or "").split())
    if not normalized_label or not normalized_reason:
        return False
    if normalized_label in normalized_reason:
        return True
    regions = tuple(REGION_LABELS.values()) + ("国产", "国漫")
    region = next((item for item in regions if item in normalized_label), "")
    theme = normalized_label.replace(region, "", 1) if region else ""
    return bool(region and len(theme) >= 2 and region in normalized_reason and theme in normalized_reason)

def _preference_label_in_reason(self, value: str, reason: str) -> str:
    """从画像证据与理由共同提炼不超过五字的偏好标签。"""
    label = self._evidence_label(value)
    if label and self._mentioned_in_reason(label, reason):
        return label
    evidence = "".join(str(value or "").split())
    normalized_reason = "".join(str(reason or "").split())
    region_groups = (
        (("日本", "日式"), "日本"),
        (("中国香港", "香港", "港式"), "港式"),
        (("韩国", "韩式", "韩剧"), "韩国"),
        (("中国", "国产", "国漫"), "国产"),
    )
    has_region = any(
        alias in evidence
        for aliases, _ in region_groups
        for alias in aliases
    )
    themes = (
        "修仙玄幻",
        "真人秀",
        "纪录片",
        "科幻",
        "奇幻",
        "悬疑",
        "复仇",
        "古装",
        "动画",
        "动作",
        "喜剧",
        "剧情",
    )
    for aliases, region_label in region_groups:
        if not any(alias in evidence for alias in aliases):
            continue
        if not any(alias in normalized_reason for alias in aliases):
            continue
        for theme in themes:
            if theme in evidence and theme in normalized_reason:
                combined = f"{region_label}{theme}"
                if len(combined) <= 5:
                    return combined
    if has_region:
        return ""
    for theme in themes:
        if theme in evidence and theme in normalized_reason:
            return theme[:5]
    return ""

def _evidence_label(value: str) -> str:
    """把结构化证据收束为不超过五字的可读标签。"""
    text = "".join(str(value or "").split()).strip("，。；、|/")
    text = REGION_LABELS.get(text.upper(), text)
    original_text = text
    for suffix in ("偏好", "题材", "类型", "作品"):
        if text.endswith(suffix) and len(text) - len(suffix) >= 2:
            text = text[: -len(suffix)]
    if len(text) > 5:
        for suffix in ("动画", "电影", "剧集"):
            if text.endswith(suffix) and len(text) - len(suffix) >= 2:
                text = text[: -len(suffix)]
                break
    if len(text) > 5 and text == original_text:
        return ""
    return text[:5]

def _evidence_tags(
    self,
    tags: Sequence[str],
    reason: str,
    candidate: Candidate,
    preference_evidence: Sequence[str],
) -> List[str]:
    """固定收束为一枚用户证据标签和一枚作品事实标签。"""
    normalized = self._match_tags(tags)
    if not preference_evidence:
        return normalized[:2]
    preference_tag_evidence = [
        item for item in preference_evidence if self._evidence_label(item)
    ]
    candidate_evidence = [
        *candidate.genres,
        *candidate.regions,
        *candidate.actors,
        *candidate.directors,
        candidate.title,
        candidate.overview,
        str(candidate.year or ""),
    ]
    if not any(
        str(item or "").strip()
        for item in [
            *candidate.genres,
            *candidate.regions,
            *candidate.actors,
            *candidate.directors,
            candidate.overview,
        ]
    ):
        return normalized[:2]
    preference = next(
        (
            label
            for item in preference_tag_evidence
            if (label := self._preference_label_in_reason(item, reason))
        ),
        "",
    )
    if not preference:
        preference = next(
            (
                tag
                for tag in normalized
                if self._supported_tag(tag, preference_tag_evidence)
                and self._mentioned_in_reason(tag, reason)
            ),
            "",
        )
    fact = next(
        (
            tag
            for tag in normalized
            if tag != preference
            and not self._supported_tag(tag, preference_tag_evidence)
            and self._supported_tag(tag, candidate_evidence)
            and self._mentioned_in_reason(tag, reason)
        ),
        "",
    )
    if not fact:
        structured_facts = [
            *candidate.genres,
            *candidate.regions,
            *candidate.actors,
            *candidate.directors,
        ]
        fact = next(
            (
                label
                for item in structured_facts
                if (label := self._evidence_label(item))
                and label != preference
                and self._mentioned_in_reason(label, reason)
            ),
            "",
        )
    if not preference:
        preference = ""
    return [tag for tag in (preference, fact) if tag]

def _evidence_claim_key(claim: Any) -> Tuple[str, str, str]:
    """把证据声明规范为可与宿主冻结选项比较的三元组。"""
    source = claim if isinstance(claim, Mapping) else None
    return tuple(
        str(
            (
                source.get(field_name)
                if source is not None
                else getattr(claim, field_name, "")
            )
            or ""
        ).strip()
        for field_name in ("dimension", "user_value", "candidate_value")
    )

def _verified_evidence_tags(
    cls,
    claims: Sequence[Any],
) -> List[str]:
    """从已验证正向证据投影一枚用户标签和一枚作品标签。"""
    type_labels = {"movie": "电影", "tv": "剧集", "anime": "动画"}
    dimension_labels = {
        "type": ("类型偏好", "类型匹配"),
        "theme": ("题材偏好", "题材匹配"),
        "actor": ("演员偏好", "演员契合"),
        "director": ("导演偏好", "导演契合"),
        "region": ("地区偏好", "地区匹配"),
        "year": ("年代偏好", "年代匹配"),
        "rating": ("评分偏好", "评分匹配"),
        "heat": ("热度偏好", "热度匹配"),
        "freshness": ("新片偏好", "新片匹配"),
        "similarity": ("相似偏好", "相似匹配"),
    }
    user_labels: List[str] = []
    candidate_labels: List[str] = []
    user_fallbacks: List[str] = []
    candidate_fallbacks: List[str] = []
    for claim in claims or ():
        key = cls._evidence_claim_key(claim)
        dimension = key[0].removesuffix("_weight").casefold()
        user_fallback, candidate_fallback = dimension_labels.get(
            dimension,
            ("偏好证据", "作品事实"),
        )
        if user_fallback not in user_fallbacks:
            user_fallbacks.append(user_fallback)
        if candidate_fallback not in candidate_fallbacks:
            candidate_fallbacks.append(candidate_fallback)
        for raw_value, target in (
            (key[1], user_labels),
            (key[2], candidate_labels),
        ):
            localized = type_labels.get(raw_value.casefold(), raw_value)
            label = cls._evidence_label(localized)
            if label and label not in target:
                target.append(label)

    selected: List[str] = []
    for label in [*user_labels, *user_fallbacks]:
        if label not in selected:
            selected.append(label)
            break
    for label in [*candidate_labels, *candidate_fallbacks]:
        if label not in selected:
            selected.append(label)
        if len(selected) >= 2:
            break
    for label in [
        *user_labels,
        *candidate_labels,
        *user_fallbacks,
        *candidate_fallbacks,
    ]:
        if label not in selected:
            selected.append(label)
        if len(selected) >= 2:
            break
    return selected[:2]

def _playback_field(value: Any, name: str) -> Any:
    """兼容播放样本字典与领域对象读取单个安全字段。"""
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)

def _claim_text(value: Any) -> str:
    """移除片名与理由中的展示符号，生成确定性比较文本。"""
    return re.sub(
        r"[\s《》〈〉「」『』【】\[\]（）()，,。.!！?？；;：:、/\\·•_\-]+",
        "",
        str(value or ""),
    ).casefold()

def _claim_alias_text(cls, value: Any) -> str:
    """生成支持常见数字简称的比较文本。"""
    return cls._claim_text(value).translate(CLAIM_DIGIT_ALIASES)

def _is_subsequence(needle: str, haystack: str) -> bool:
    """判断较短片名是否按顺序出现在完整片名中。"""
    if len(needle) < 3 or not haystack:
        return False
    cursor = 0
    for character in needle:
        cursor = haystack.find(character, cursor)
        if cursor < 0:
            return False
        cursor += 1
    return True

def _playback_claim_parts(cls, value: Any) -> List[str]:
    """按明确连接词拆分一段可能包含多个播放片名的声明。"""
    text = str(value or "").strip()
    if not text:
        return []
    return [
        part.strip()
        for part in PLAYBACK_CLAIM_SPLIT_PATTERN.split(text)
        if part.strip()
    ]

def _claim_person_text(cls, value: Any) -> str:
    """移除人物经历或主创短语中的叙述噪声。"""
    text = cls._claim_text(value)
    normalized_terms = [
        cls._claim_text(term)
        for term in sorted(CLAIM_NOISE_TERMS, key=len, reverse=True)
    ]
    changed = True
    while text and changed:
        changed = False
        for term in normalized_terms:
            if term and text.startswith(term):
                text = text[len(term) :]
                changed = True
            if term and text.endswith(term):
                text = text[: -len(term)]
                changed = True
    return text

def _playback_evidence(cls, samples: Iterable[Any]) -> tuple[Set[str], str]:
    """汇总真实播放片名及样本明确文本，供理由声明回溯。"""
    titles: Set[str] = set()
    searchable: List[str] = []
    for sample in samples or ():
        title = str(cls._playback_field(sample, "title") or "").strip()
        normalized_title = cls._claim_text(title)
        if normalized_title:
            titles.add(normalized_title)
            searchable.append(normalized_title)
        overview = cls._claim_text(cls._playback_field(sample, "overview"))
        if overview:
            searchable.append(overview)
        genres = cls._playback_field(sample, "genres") or []
        for genre in genres if isinstance(genres, (list, tuple, set)) else [genres]:
            normalized_genre = cls._claim_text(genre)
            if normalized_genre:
                searchable.append(normalized_genre)
    return titles, "|".join(searchable)

def _generic_playback_claim_supported(
    cls, value: Any, searchable: str
) -> bool:
    """仅接受可由播放字段回溯的泛题材或泛作品类别声明。"""
    claim = cls._claim_alias_text(value)
    if not cls._generic_playback_claim_shape(claim):
        return False
    normalized_categories = [
        cls._claim_alias_text(term)
        for term in GENERIC_PLAYBACK_CATEGORY_TERMS
        if cls._claim_alias_text(term) in claim
    ]
    if not normalized_categories:
        return True
    evidence = cls._claim_alias_text(searchable)
    return bool(evidence) and all(term in evidence for term in normalized_categories)

def _generic_playback_claim_shape(cls, value: Any) -> bool:
    """判断文本是否只是泛类别表达，而不是残留了具体片名。"""
    claim = cls._claim_alias_text(value)
    if not claim:
        return True
    normalized_nouns = tuple(
        cls._claim_alias_text(term) for term in GENERIC_PLAYBACK_NOUN_TERMS
    )
    if claim in normalized_nouns:
        return True
    quantities = tuple(
        cls._claim_alias_text(term) for term in GENERIC_PLAYBACK_QUANTITY_TERMS
    )
    categories = [
        cls._claim_alias_text(term)
        for term in GENERIC_PLAYBACK_CATEGORY_TERMS
        if cls._claim_alias_text(term) in claim
    ]
    has_generic_noun = any(term in claim for term in normalized_nouns)
    has_quantity = any(term in claim for term in quantities)
    if not has_generic_noun and not has_quantity:
        return False
    remainder = claim
    removable = sorted(
        {
            *normalized_nouns,
            *quantities,
            *categories,
            cls._claim_alias_text("相关"),
            cls._claim_alias_text("这类"),
            cls._claim_alias_text("一类"),
            cls._claim_alias_text("等"),
            cls._claim_alias_text("的"),
        },
        key=len,
        reverse=True,
    )
    for term in removable:
        if term:
            remainder = remainder.replace(term, "")
    return not remainder

def _display_noise_only(cls, value: Any) -> bool:
    """判断片名后剩余文本是否仅是“这部作品”等展示性套话。"""
    residual = cls._claim_text(value)
    for term in sorted(
        (
            *PLAYBACK_DISPLAY_NOISE_TERMS,
            *GENERIC_PLAYBACK_CATEGORY_TERMS,
            *CLAIM_CONNECTOR_TERMS,
        ),
        key=len,
        reverse=True,
    ):
        normalized = cls._claim_text(term)
        if normalized:
            residual = residual.replace(normalized, "")
    return not residual

def _single_title_alias_match(cls, value: Any, titles: Set[str]) -> bool:
    """判断一段独立文本是否是播放快照中的片名或保守简称。"""
    claim = cls._claim_alias_text(value)
    if not claim:
        return False
    for title in titles:
        normalized_title = cls._claim_alias_text(title)
        if len(normalized_title) < 2:
            continue
        if (
            claim == normalized_title
            or claim in normalized_title
            or cls._is_subsequence(claim, normalized_title)
        ):
            return True
    return False

def _explicit_title_sequence_supported(
    cls, value: Any, titles: Set[str]
) -> bool:
    """逐项核对没有连接词但连续列出的多个播放片名。"""
    remaining = cls._claim_alias_text(value)
    if not remaining:
        return False
    aliases = sorted(
        {
            cls._claim_alias_text(title)
            for title in titles
            if len(cls._claim_alias_text(title)) >= 2
        },
        key=len,
        reverse=True,
    )
    while remaining:
        matches = [
            (remaining.find(alias), alias)
            for alias in aliases
            if alias and alias in remaining
        ]
        if not matches:
            return cls._single_title_alias_match(remaining, titles)
        start, alias = min(matches, key=lambda item: (item[0], -len(item[1])))
        if start > 0:
            return False
        remaining = remaining[len(alias) :]
    return True

def _title_claim_supported(
    cls, value: str, titles: Set[str], searchable: str = ""
) -> bool:
    """判断观看声明中的具体片名是否存在于真实播放快照。"""
    claim = cls._claim_alias_text(value)
    if not claim:
        return True
    for title in titles:
        normalized_title = cls._claim_alias_text(title)
        if len(normalized_title) < 2:
            continue
        if (
            claim == normalized_title
            or claim in normalized_title
            or cls._is_subsequence(claim, normalized_title)
        ):
            return True
        if normalized_title in claim:
            residual = claim.replace(normalized_title, "", 1)
            if cls._display_noise_only(residual):
                return True
    return cls._generic_playback_claim_supported(value, searchable)

def _playback_claim_supported(
    cls, value: Any, titles: Set[str], searchable: str = ""
) -> bool:
    """判断一段单片名或多片名播放声明是否可回溯。"""
    parts = cls._playback_claim_parts(value)
    if len(parts) > 1:
        return all(
            cls._playback_claim_supported(part, titles, searchable)
            for part in parts
        )
    raw = str(value or "").strip()
    marker = PLAYBACK_GENERIC_MARKER_PATTERN.search(raw)
    if marker:
        explicit_titles = raw[: marker.start()]
        generic_tail = raw[marker.end() :]
        if cls._explicit_title_sequence_supported(explicit_titles, titles):
            return cls._generic_playback_claim_shape(
                f"多部{generic_tail}"
            ) or cls._generic_playback_claim_shape(generic_tail)
        return False
    return cls._title_claim_supported(raw, titles, searchable)

def _role_claim_supported(
    cls, value: Any, known_people: Iterable[Any]
) -> bool:
    """判断主创短语中的人物是否全部存在于候选结构化证据。"""
    text = cls._claim_person_text(value)
    for marker in ("执导", "导演", "主演", "参演", "出演"):
        normalized_marker = cls._claim_text(marker)
        if normalized_marker in text:
            text = text.rsplit(normalized_marker, 1)[-1]
    for person in sorted(
        (cls._claim_alias_text(item) for item in known_people or () if item),
        key=len,
        reverse=True,
    ):
        if person:
            text = text.replace(person, "")
    for connector in CLAIM_CONNECTOR_TERMS:
        text = text.replace(cls._claim_text(connector), "")
    return not text

def _unsupported_candidate_claim(
    cls, reason: str, candidate: Candidate
) -> bool:
    """拒绝无法从冻结候选演员或导演字段回溯的主创断言。"""
    actors = list(getattr(candidate, "actors", None) or ())
    directors = list(getattr(candidate, "directors", None) or ())
    for matched in CANDIDATE_ROLE_CLAIM_PATTERN.finditer(reason):
        clause, role = matched.groups()
        known_people = directors if role in {"执导", "导演"} else actors
        if not cls._role_claim_supported(clause, known_people):
            return True
    return False

def _unsupported_playback_claim(
    cls, reason: str, playback_samples: Iterable[Any]
) -> bool:
    """拒绝无法从真实播放片名或样本字段回溯的用户经历。"""
    samples = list(playback_samples or ())
    if not samples:
        # 兼容直接调用验证器的旧测试与离线工具；运行主链始终传入真实快照。
        return False
    titles, searchable = cls._playback_evidence(samples)
    for matched in EXPLICIT_PLAYBACK_TITLE_PATTERN.finditer(reason):
        if not cls._playback_claim_supported(
            matched.group(1), titles, searchable
        ):
            return True
    if USER_HISTORY_CUE_PATTERN.search(reason):
        for matched in PLAYBACK_EXAMPLE_PATTERN.finditer(reason):
            examples = cls._playback_claim_parts(matched.group(1))
            for example in examples:
                if not cls._title_claim_supported(example, titles, searchable):
                    return True
    for matched in PERSON_HISTORY_PATTERN.finditer(reason):
        person = cls._claim_person_text(matched.group(1))
        if person and person not in searchable:
            return True
    return False
