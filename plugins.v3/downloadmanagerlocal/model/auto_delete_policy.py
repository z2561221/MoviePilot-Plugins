"""自动删除确认的纯数据指纹，不依赖扫描或执行服务。"""

from .auto_delete import Job, digest


class ApprovalInvalid(ValueError):
    """正式确认与当前规则或下载器绑定不一致。"""


def condition_signature(settings, rule):
    """关键条件变化使确认失效，名称和总运行周期不改变规则语义。"""
    return digest({"rule": rule.model_dump(exclude={"name", "mode", "enabled", "revision"}),
                   "order": [item.id for item in settings.rules],
                   "source_paths": settings.source_paths if rule.action == "data" else [],
                   "exclude_paths": settings.exclude_paths if rule.action == "data" else []})


def rule_fingerprint(settings, rule, bindings):
    """规则、优先级、下载器地址与删除范围共同约束正式确认。"""
    payload = rule.model_dump(exclude={"name", "mode", "enabled", "revision"})
    return digest({"rule": payload, "order": [item.id for item in settings.rules],
                   "bindings": {name: bindings[name] for name in rule.downloaders},
                   "source_paths": settings.source_paths if rule.action == "data" else [],
                   "exclude_paths": settings.exclude_paths if rule.action == "data" else []})


def evidence_digest(job):
    """命中前证据单独固定，UI 确认时不得用旧响应替代新证据。"""
    payload = Job.model_validate(job).model_dump(mode="json")
    return digest({key: payload[key] for key in ("identity", "snapshot", "evidence", "rule_fingerprint",
                                               "revision", "sample_evidence", "matches", "debug_rule_ids")})
