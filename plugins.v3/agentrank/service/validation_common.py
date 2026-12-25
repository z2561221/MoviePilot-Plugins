"""校验共享值类型、文案规则及严格解析基类；无门面反向依赖。"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set
from ..model.board import RecommendationItem
from ..model.candidate import Candidate
from ..model.constants import RANKING_OUTPUT_LIMIT, RECOMMENDATION_LIMIT


FILLER_END_PATTERN = re.compile(r"(?:哈|呀|嘛|哒|喂)[。！？!?]?$")
# 播放事件数不能被文案伪装成“看完 X 次”或“X 次看完”；电视剧的完成
# 语义只能由集数与整剧状态表达。
AMBIGUOUS_WATCH_COUNT_PATTERN = re.compile(
    r"(?:"
    r"(?:看完|看了|看过|追完|追过|重看|观看|播放)(?:了)?\s*\d+\s*(?:次|遍)"
    r"|\d+\s*(?:次|遍)\s*(?:看完|看了|看过|追完|追过|重看|观看|播放)"
    r")"
)
EXPLICIT_PLAYBACK_TITLE_PATTERN = re.compile(
    r"(?:你|用户)?(?:最近|此前|曾经|又|多次|反复|完整)?"
    r"(?:看过|看完|追完|追过|重看(?:过)?|反复看(?:过)?|播放(?:过)?|多次播放)"
    r"(?:了)?\s*([^，。；！？!?]{2,48})"
)
PLAYBACK_EXAMPLE_PATTERN = re.compile(r"(?:例如|比如|譬如|如)([^，。；！？!?]{2,48})")
PERSON_HISTORY_PATTERN = re.compile(
    r"(?:你|用户)?(?:最近|一直|经常|常常|常|爱|喜欢|偏爱|关注|看过)"
    r"\s*([^，。；！？!?、]{2,20}?)"
    r"(?:参演|主演|出演|执导|导演的作品|的作品)"
)
USER_HISTORY_CUE_PATTERN = re.compile(
    r"(?:你|用户).{0,8}(?:看过|看完|追完|追过|重看|反复看|常看|爱看|喜欢|偏爱|播放)"
)
CANDIDATE_ROLE_CLAIM_PATTERN = re.compile(
    r"([^，。；！？!?]{1,32}?)(执导|导演|主演|参演|出演)"
)
PLAYBACK_CLAIM_SPLIT_PATTERN = re.compile(r"(?:、|/|以及|还有|和|与|及|并且|并)")
CLAIM_DIGIT_ALIASES = str.maketrans(
    {"0": "零", "1": "一", "2": "二", "3": "三", "4": "四", "5": "五"}
)
CLAIM_NOISE_TERMS = (
    "用户",
    "最近",
    "此前",
    "曾经",
    "多次",
    "反复",
    "完整",
    "常常",
    "一直",
    "这部",
    "本片",
    "该片",
    "作品",
    "影片",
    "电影",
    "剧集",
    "动画",
    "由",
    "著名",
    "知名",
    "实力派",
    "老牌",
    "新锐",
    "演员",
    "明星",
    "阵容",
    "群星",
    "众多",
    "多位",
    "全员",
)
CLAIM_CONNECTOR_TERMS = (
    "和",
    "与",
    "及",
    "、",
    "以及",
    "还有",
    "并且",
    "并",
    "/",
    "联合",
    "携手",
    "等",
)
PLAYBACK_GENERIC_MARKER_PATTERN = re.compile(
    r"等(?:很多|多部|不少|若干|几部|多种|各种|多类|一类|这类|大量)?"
)
PLAYBACK_DISPLAY_NOISE_TERMS = (
    "这部",
    "本片",
    "该片",
    "作品",
    "影片",
    "电影",
    "剧集",
    "电视剧",
    "动画",
    "动漫",
    "番剧",
    "纪录片",
    "综艺",
)
GENERIC_PLAYBACK_QUANTITY_TERMS = (
    "很多",
    "多部",
    "不少",
    "若干",
    "几部",
    "多种",
    "各种",
    "多类",
    "一类",
    "这类",
    "大量",
)
GENERIC_PLAYBACK_NOUN_TERMS = (
    "题材",
    "类型",
    "风格",
    "作品",
    "电影",
    "影片",
    "剧集",
    "电视剧",
    "动画",
    "动漫",
    "番剧",
    "纪录片",
    "综艺",
    "片",
    "剧",
)
GENERIC_PLAYBACK_CATEGORY_TERMS = (
    "科幻",
    "悬疑",
    "犯罪",
    "动作",
    "冒险",
    "喜剧",
    "爱情",
    "恐怖",
    "惊悚",
    "奇幻",
    "动画",
    "动漫",
    "国漫",
    "日漫",
    "美漫",
    "历史",
    "战争",
    "家庭",
    "剧情",
    "纪录",
    "音乐",
    "体育",
    "修仙",
    "武侠",
    "古装",
    "校园",
    "职场",
    "推理",
    "侦探",
    "末日",
    "赛博",
    "机甲",
    "穿越",
    "异世界",
    "华语",
    "日系",
    "欧美",
    "韩剧",
    "美剧",
    "英剧",
    "短剧",
    "长剧",
)
VAGUE_REASON_PHRASES = (
    "神作",
    "必看",
    "肯定喜欢",
    "一定喜欢",
    "绝对喜欢",
    "不能错过",
    "不容错过",
    "不可错过",
    "值得一看",
    "强烈推荐",
    "非常推荐",
    "一定要看",
    "不看可惜",
)
PROCESS_REASON_PHRASES = (
    "画像检索",
    "画像标签",
    "匹配画像",
    "符合画像",
    "检索策略",
    "检索结果",
    "候选池",
    "召回来源",
    "来源名称",
    "Agent判断",
    "模型判断",
    "算法推荐",
    "安全过滤",
)
GENERIC_REASON_PATTERN = re.compile(
    r"^(?:这部|本片|作品)?(?:包含|具备|属于|符合|匹配).{1,14}(?:元素|要素|题材|类型|画像)?[。！？]?$"
)
REGION_LABELS = {
    "CN": "中国",
    "HK": "中国香港",
    "TW": "中国台湾",
    "JP": "日本",
    "KR": "韩国",
    "US": "美国",
    "GB": "英国",
    "FR": "法国",
    "DE": "德国",
    "IN": "印度",
    "TH": "泰国",
}
RECOMMENDATION_COPY_LIMIT = 30
INCOMPLETE_COPY_ENDINGS = ("，", "、", "；", "：")
COPY_PAIR_MARKS = (
    ("《", "》"),
    ("〈", "〉"),
    ("“", "”"),
    ("（", "）"),
    ("【", "】"),
    ("「", "」"),
    ("『", "』"),
    ("(", ")"),
    ("[", "]"),
)
COPY_TERMINAL_MARKS = ("。", "！", "？", ".", "!", "?")
INCOMPLETE_COPY_SUFFIXES = (
    "并且",
    "以及",
    "因为",
    "所以",
    "如果",
    "虽然",
    "但是",
    "并",
    "而",
    "且",
    "与",
    "和",
    "及",
    "或",
    "在",
    "从",
    "向",
    "对",
    "把",
    "将",
    "被",
    "为",
    "以",
    "由",
    "因",
    "但",
    "却",
    "让",
    "使",
    "给",
    "跟",
    "同",
    "像",
    "如",
    "若",
)
INCOMPLETE_LATIN_END_PATTERN = re.compile(
    r"(?i)(?:^|\s)(?:and|or|but|with|of|in|on|at|to|for|from|by|the|a|an)$"
)
COPY_REWRITE_REASON_CODES = frozenset(
    {
        "invalid_summary",
        "summary_too_long",
        "invalid_reason",
        "reason_too_long",
        "process_or_generic_reason",
        "missing_counter_evidence",
    }
)


def compact_profile_text(value: str, maximum: int) -> str:
    """仅对画像长摘要按自然标点收束，不用于推荐或简介文案。"""
    text = " ".join(str(value or "").split()).strip()
    if len(text) <= maximum:
        return text
    window = text[:maximum]
    boundary = max(window.rfind(mark) for mark in "。！？；，、")
    if boundary >= max(1, maximum // 2):
        return window[: boundary + 1].strip().rstrip("，、；：")
    return window.strip()


def is_process_or_generic_reason(value: str) -> bool:
    """拒绝以画像、检索过程或单个宽泛分类充当推荐理由。"""
    text = "".join(str(value or "").split())
    return any(phrase in text for phrase in PROCESS_REASON_PHRASES) or bool(
        GENERIC_REASON_PATTERN.fullmatch(text)
    )


def has_unbalanced_copy_pairs(value: str) -> bool:
    """判断推荐文案是否包含未闭合的常用成对标点。"""
    text = str(value or "")
    for left, right in COPY_PAIR_MARKS:
        depth = 0
        for character in text:
            if character == left:
                depth += 1
            elif character == right:
                depth -= 1
                if depth < 0:
                    return True
        if depth:
            return True
    return False


def is_complete_recommendation_copy(value: str) -> bool:
    """判断三十字内文案是否避开可确定识别的机械截断与残句。"""
    text = " ".join(str(value or "").split()).strip()
    if not text or len(text) > RECOMMENDATION_COPY_LIMIT:
        return False
    if text.endswith(INCOMPLETE_COPY_ENDINGS) or has_unbalanced_copy_pairs(text):
        return False
    if text.endswith(("…", "...", "—", "-", "/", "\\")):
        return False
    core = text.rstrip("。！？.!? ”》）】\"'").strip()
    if not core:
        return False
    if any(core.endswith(suffix) for suffix in INCOMPLETE_COPY_SUFFIXES):
        return False
    if INCOMPLETE_LATIN_END_PATTERN.search(core):
        return False
    terminal_text = text.rstrip("”》〉）】」』\"'")
    if len(text) == RECOMMENDATION_COPY_LIMIT and not terminal_text.endswith(
        COPY_TERMINAL_MARKS
    ):
        return False
    return True


class AgentOutputError(ValueError):
    """表示 Agent 输出不满足结构或资源边界。"""


@dataclass(frozen=True)
class ParsedProfile:
    """表示通过结构校验的 Agent 用户画像。"""

    summary: str
    tags: List[str]
    negative_tags: List[str]
    playback_count: int


@dataclass(frozen=True)
class ParsedProfilePlan:
    """表示通过结构和资源安全门的稳定画像。"""

    profile: ParsedProfile


# 兼容调用方对“画像输出”名称的语义引用，同时保持新 schema 名称明确。
ParsedProfileOutput = ParsedProfilePlan


@dataclass(frozen=True)
class ParsedEvidenceClaim:
    """表示排序 Agent 对用户证据与候选事实关系的结构化声明。"""

    dimension: str
    user_value: str
    candidate_value: str


@dataclass(frozen=True)
class ParsedRecommendation:
    """表示尚未经过候选池校验的 Agent 推荐。"""

    candidate_id: str
    summary: str
    reason: str
    match_tags: List[str]
    confidence: Optional[int]
    fit_score: Optional[int]
    positive_evidence: List[ParsedEvidenceClaim] = field(default_factory=list)
    counter_evidence: List[ParsedEvidenceClaim] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedRankingOutput:
    """表示排序 Agent 结构受限的推荐 JSON 对象。"""

    recommendations: List[ParsedRecommendation]


@dataclass(frozen=True)
class DroppedRecommendation:
    """记录被确定性安全门丢弃的推荐及原因。"""

    candidate_id: str
    reason: str
    index: int


@dataclass
class RecommendationValidationResult:
    """表示带 Agent 原始顺序的通过项与丢弃证据。"""

    accepted: List[RecommendationItem] = field(default_factory=list)
    dropped: List[DroppedRecommendation] = field(default_factory=list)
    support_warnings: List[str] = field(default_factory=list)


class _StrictOutputParser:
    """提供两个 Agent 输出 parser 共用的资源与字段边界。"""

    def __init__(
        self,
        max_bytes: int = 262_144,
        max_recommendations: int = RECOMMENDATION_LIMIT,
        max_tags: int = 20,
        max_string_chars: int = 200,
    ):
        """设置输出资源边界。"""
        self._max_bytes = max(1, int(max_bytes))
        self._max_recommendations = max(
            1, min(int(max_recommendations), RANKING_OUTPUT_LIMIT)
        )
        self._max_tags = max(1, int(max_tags))
        self._max_string_chars = max(10, int(max_string_chars))

    @staticmethod
    def _exact_keys(value: Mapping[str, Any], expected: Set[str], label: str) -> None:
        """要求对象键集合精确匹配 schema。"""
        actual = set(value)
        if actual != expected:
            raise AgentOutputError(
                f"{label} keys must be exactly {sorted(expected)}; got {sorted(actual)}"
            )

    def _object(self, output: str) -> Dict[str, Any]:
        """解析一个有界 JSON 对象，拒绝 Markdown、前缀和多值。"""
        if not isinstance(output, str):
            raise AgentOutputError("Agent output must be text")
        byte_count = len(output.encode("utf-8"))
        if byte_count > self._max_bytes:
            raise AgentOutputError(
                f"Agent output exceeds {self._max_bytes} bytes ({byte_count} bytes)"
            )
        try:
            value = json.loads(output)
        except json.JSONDecodeError as error:
            raise AgentOutputError(
                f"Agent output must be one JSON object: {error.msg}"
            ) from error
        if not isinstance(value, dict):
            raise AgentOutputError("Agent output root must be an object")
        return value

    def _string(self, value: Any, label: str, maximum: int = None) -> str:
        """读取有界字符串并拒绝非字符串值。"""
        if not isinstance(value, str):
            raise AgentOutputError(f"{label} must be a string")
        limit = maximum or self._max_string_chars
        if len(value) > limit:
            raise AgentOutputError(f"{label} exceeds {limit} characters")
        return value

    def _tags(self, value: Any, label: str, maximum: int = None) -> List[str]:
        """读取有界字符串标签列表。"""
        if not isinstance(value, list):
            raise AgentOutputError(f"{label} must be a list")
        limit = maximum or self._max_tags
        if len(value) > limit:
            raise AgentOutputError(f"{label} exceeds {limit} tags")
        return [self._string(item, f"{label} item", 20) for item in value]


def fallback_summary(candidate: Candidate) -> str:
    """按媒体类型返回确定、可读的中文作品简介。"""
    overview = " ".join(str(candidate.overview or "").split()).strip()
    if (
        overview
        and is_complete_recommendation_copy(overview)
    ):
        return overview
    genre = next(
        (
            "".join(str(item or "").split()).strip("，。；、|/")
            for item in candidate.genres or ()
            if "".join(str(item or "").split()).strip("，。；、|/")
        ),
        "",
    )
    if genre and len(genre) <= 8:
        return f"围绕{genre}题材展开的完整故事。"
    summaries = {
        "movie": "光影故事铺展人物命运的新篇章。",
        "tv": "连环剧情逐步揭开人物命运的新篇章。",
        "anime": "动画世界展开一段青春奇幻冒险。",
    }
    return summaries.get(candidate.media_type, "故事生动呈现人物命运的新篇章。")


def fallback_reason(tags: Sequence[str]) -> str:
    """根据已验证短标签生成三十字内且语义完整的保底理由。"""
    safe_tags = [str(item or "").strip() for item in tags or () if str(item or "").strip()]
    if safe_tags:
        return f"作品具备{safe_tags[-1]}要素，经安全过滤保底补位。"
    return "作品通过本轮安全过滤，作为榜单保底补位。"
