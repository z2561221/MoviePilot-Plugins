"""榜单黑名单文本聚合与纯匹配规则。"""

import re
from typing import Any


def _match_blacklist_line(line: str, haystack: str) -> bool:
    """判断一行黑名单规则是否命中文本。"""
    rule = line.strip()
    if not rule:
        return False
    case_sensitive = False
    if rule.lower().startswith("case:"):
        case_sensitive = True
        rule = rule[5:].strip()
    flags = 0 if case_sensitive else re.IGNORECASE
    if rule.lower().startswith("regex:"):
        pattern = rule[6:].strip()
        try:
            return bool(pattern and re.search(pattern, haystack, flags))
        except re.error:
            rule = pattern
    source = haystack if case_sensitive else haystack.lower()
    tokens = [token for token in re.split(r"\s+", rule) if token]
    if not tokens:
        return False
    if not case_sensitive:
        tokens = [token.lower() for token in tokens]
    return all(token in source for token in tokens)


def _blacklist_description(*sources: Any) -> str:
    """汇总 RSS 原名、摘要、分类、地区与类型字段供黑名单匹配。"""
    values: list[str] = []
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in ("original_title", "description", "category", "regions", "genres"):
            value = source.get(key)
            if isinstance(value, (list, tuple, set)):
                text = " ".join(str(item).strip() for item in value if str(item).strip())
            else:
                text = str(value or "").strip()
            if text:
                values.append(text)
    return "\n".join(values)
