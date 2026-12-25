"""辅种结果投影与轻量分页索引，原始结果和回执继续由存储层维护。"""

import hashlib
import json
from collections import Counter

from ..storage import reseed_history
from ..utils.reseed_diagnostics import ACTIONABLE, CAUSES, fields
from .reseed_state import task_lock

GROUPS = ("added", "failed", "pending", "skipped")

_REASONS = {
    "already_exists": "任务已存在，无需重复添加", "duplicate": "本轮已处理，无需重复添加",
    "limit": "本轮名额已满，下轮继续扫描", "site_wait": "站点冷却中，本轮暂缓处理",
    "torrent_hash_mismatch": "种子与站点候选不一致", "site_credentials": "站点认证失败",
    "site_rate_limited": "站点限制访问", "site_unavailable": "站点暂时不可用",
    "torrent_fetch_failed": "未取到种子文件", "torrent_unavailable": "站点资源不可用",
    "postprocess_completed": "下载器已确认添加", "submission_unknown": "提交结果待核实",
    "submission_rejected": "下载器拒绝添加", "source_changed": "源任务已变化，本轮跳过",
    "failure_cache": "上次处理失败", "torrent_decode_error": "种子文件编码无效",
}
_RESPONSES = {
    "html_login": "站点要求重新登录", "html_waf": "站点要求人机验证", "html_deleted": "站点资源已失效",
    "html_other": "站点返回网页", "empty": "站点返回空内容", "invalid_torrent": "种子文件无效",
}
_HOLDS = {"configuration": "等待配置更新", "disabled": "自动重试已关闭", "stopped": "已停止重试"}
_SHORT_REASONS = {
    **_REASONS,
    "already_exists": "下载任务已存在", "duplicate": "本轮已经处理",
    "limit": "本轮名额已满", "site_wait": "站点冷却中",
    "torrent_fetch_failed": "未获取种子文件", "postprocess_completed": "下载器已添加",
}
_LEGACY_REASONS = {
    "目标任务已存在": "下载任务已存在",
    "torrent 包含不安全的文件路径": "文件路径异常",
}


def _reason_label(row):
    """直接投影结构化原因；只有缺码的旧记录使用已知原始消息兜底。"""
    state = row.get("state")
    if state == "added":
        return "下载器已添加"
    if state in {"checking", "seeding", "verified", "verification_failed"}:
        return {"checking": "正在校验文件", "seeding": "校验完成，已开始做种",
                "verified": "文件校验完成", "verification_failed": "文件校验失败"}[state]
    code = row.get("reason_code")
    if code in {"already_exists", "duplicate", "limit", "site_wait", "failure_cache"}:
        return _SHORT_REASONS[code]
    return (_RESPONSES.get(row.get("response_kind")) or _SHORT_REASONS.get(code)
            or _LEGACY_REASONS.get(row.get("message")) or row.get("message") or "未记录具体原因")


def _retry_tier(row):
    """重试档位只读原记录的时间与停止状态，不拆解中文摘要、不推测重试策略。"""
    group = result_group(row)
    if group == "added" or (group == "skipped" and row.get("reason_code") in {
        "already_exists", "duplicate", "limit", "site_wait", "source_changed", "preview", "stopped",
    }):
        return ""
    if row.get("retry_state") in _HOLDS:
        return _HOLDS[row["retry_state"]]
    start, end = row.get("recorded_at"), row.get("retry_at")
    if type(start) in (int, float) and type(end) in (int, float) and 0 < start < end < 1e12:
        seconds = end - start
        hours = round(seconds / 3600)
        if hours < 1 or abs(seconds - hours * 3600) > 2:
            return "到期后"
        return f"{hours // 24} 天后" if hours > 24 and hours % 24 == 0 else f"{hours} 小时后"
    return "未记录" if group == "failed" or row.get("retry_state") or end is not None else ""


def _retry_text(row):
    state = row.get("retry_state")
    if state in _HOLDS:
        return _HOLDS[state]
    if not row.get("retry_at") or not row.get("recorded_at"):
        return ""
    if row.get("reason_code") == "failure_cache":
        return "等待重试"
    if type(row["recorded_at"]) not in (float, int) or not 0 < row["recorded_at"] < row["retry_at"]:
        return ""
    seconds = row["retry_at"] - row["recorded_at"]
    hours = round(seconds / 3600)
    if hours < 1 or abs(seconds - hours * 3600) > 2:
        return "到期后可重试"
    interval = f"{hours // 24} 天" if hours > 24 and hours % 24 == 0 else f"{hours} 小时"
    return f"{interval}后可重试"


def result_summary(row):
    """展示和精确筛选共用同一短句，历史记录只按当时的回执展示。"""
    code = row.get("reason_code")
    message = row.get("message", "")
    state = row.get("state")
    if state in {"checking", "seeding", "verified", "verification_failed"}:
        return {"checking": "正在校验文件", "seeding": "校验完成，已开始做种",
                "verified": "文件校验完成", "verification_failed": "文件校验失败"}[state]
    if message == "目标任务已存在":
        return _REASONS["already_exists"]
    if "元数据与来源种子" in message:
        reason = "种子信息与源任务不一致"
    elif state == "added":
        return _REASONS["postprocess_completed"]
    elif code in {"already_exists", "duplicate", "site_wait", "limit", "failure_cache"}:
        reason = _REASONS[code]
    else:
        reason = _RESPONSES.get(row.get("response_kind")) or _REASONS.get(code) or message or "未记录具体原因"
    return "，".join(filter(None, (reason, _retry_text(row))))[:500]


def result_group(row):
    """各状态投影到原有互斥筛选分组。"""
    state = row.get("state")
    if state in {"failed", "verification_failed"}:
        return "failed"
    if state in {"added", "checking", "verified", "seeding"}:
        return "added"
    return "skipped" if state == "skipped" else "pending"


def project_row(row, task, receipts, verifications, position=0, *, duplicate=False):
    """合并明确回执后脱敏，既不修改存储页，也不猜旧布尔结果。"""
    if row.get("message") in {"已存在或未提交", "已存在或等待核对提交结果"}:
        row.update(state="pending", message="旧记录未保存具体原因，提交结果待核实", reason_code="legacy_unknown")
    identity = f"{row.get('downloader', '')}::{row.get('target_hash', '')}"
    receipt = receipts.get(identity)
    if receipt and row.get("state") in {"pending", "added", "checking", "verified", "seeding", "verification_failed"}:
        row.update(retry_at=None, failure_count=0, retry_state="")
        row.update(receipt)
        row["cause_category"] = receipt.get("cause_category", "")
        row["action_hint"] = receipt.get("action_hint", "")
    if duplicate:
        row.update(state="skipped", message="同一目标已结算，忽略重复回执", reason_code="duplicate",
                   cause_category="already_present", action_hint="")
    verification = verifications.get(identity)
    if (row.get("state") == "added" and verification and not receipt
            and verification.get("updated_at", 0) >= task.get("created_at", 0)):
        row.update(state=verification["state"], message=verification["message"], stage="verification")
        row["cause_category"] = ""
        row["action_hint"] = ""
    if type(row.get("retry_at")) not in (float, int) or not 0 < row["retry_at"] < 1e12:
        row["retry_at"] = None
    if row.get("retry_state") in _HOLDS:
        row["retry_at"] = None
        row["action_hint"] = {"stopped": "清除失败记录后可重试", "configuration": "更新站点配置后可重试",
                              "disabled": "开启自动重试或清除失败记录"}[row["retry_state"]]
    row.update(fields(row))
    row["result_id"] = row.get("result_id") or hashlib.sha256(
        f"{task['task_id']}:{position}".encode()).hexdigest()[:32]
    for key in ("message", "source_name", "site", "downloader", "source_downloader", "action_hint"):
        row[key] = reseed_history.safe_text(row.get(key, ""))
    row["summary"] = result_summary(row)
    row["reason_label"] = _reason_label(row)
    row["retry_tier"] = _retry_tier(row)
    return row


def history_counts(plugin, task, archived, verifications):
    """复用完整的结束摘要；后续回执变化时仅重算该轮的轻量计数。"""
    receipts = reseed_history.receipts(plugin, task["task_id"])
    revision = hashlib.sha256(json.dumps(
        [task, archived, receipts, verifications], sort_keys=True, ensure_ascii=False,
    ).encode()).digest()
    summaries = getattr(plugin, "_reseed_history_summaries", {})
    cached = summaries.get(task["task_id"])
    if cached is not None and cached[0] == revision:
        return dict(cached[1]), dict(cached[2])
    counts = {key: task.get(key, 0) for key in GROUPS}
    causes = {key: task.get("cause_counts", {}).get(key, 0) for key in CAUSES}
    count = int(task.get("result_count", 0))
    saved_summary = (task.get("status") in {"completed", "failed", "cancelled", "interrupted", "partial"}
                     and not receipts and not verifications
                     and sum(counts.values()) == count and sum(causes.values()) == count)
    if not saved_summary:
        _, _, counts, causes, _, _ = page_results(plugin, task, archived, 0, 0, "all", verifications,
                                                   receipt_snapshot=receipts, history_snapshot=True)
    summaries = {key: value for key, value in summaries.items() if key != task["task_id"]}
    summaries[task["task_id"]] = (revision, dict(counts), dict(causes))
    plugin._reseed_history_summaries = dict(list(summaries.items())[-reseed_history.MAX_RUNS:])
    return counts, causes


def _history_page(plugin, task, page, archived):
    """当前轮次可能刚被归档；只在读取单页副本时占用任务锁。"""
    if archived:
        return reseed_history.page_rows(plugin, task, page, True)
    with task_lock(plugin):
        current = plugin.get_data("reseed_task") or {}
        return reseed_history.page_rows(plugin, task, page, current.get("task_id") != task["task_id"])


def _result_index_revision(task, archived, receipts, verifications):
    """索引只依赖投影与分页面真正使用的任务字段，不依赖进度心跳。"""
    identity = {
        "projection_version": 2,
        "task_id": task.get("task_id"),
        "created_at": task.get("created_at", 0),
        "result_count": task.get("result_count", 0),
    }
    return hashlib.sha256(json.dumps(
        [identity, archived, receipts, verifications], sort_keys=True, ensure_ascii=False,
    ).encode()).digest()


def page_results(plugin, task, archived, offset, limit, state, verifications, cause="all", *,
                 receipt_snapshot=None, history_snapshot=False, site="", keyword="", reason="", order="asc",
                 reason_label="", retry_tier="", facets=None):
    """按轮次建立一份脱敏检索索引，翻页时只回读选中记录的详情。"""
    receipts = reseed_history.receipts(plugin, task["task_id"]) if receipt_snapshot is None else receipt_snapshot
    revision = _result_index_revision(task, archived, receipts, verifications)
    cached = getattr(plugin, "_reseed_result_index", None)
    if cached is None or cached[0] != revision:
        codes = bytearray()
        settled, duplicates = set(), set()
        counts = dict.fromkeys(GROUPS, 0)
        causes = bytearray()
        cause_counts = dict.fromkeys(CAUSES, 0)
        search_rows = []
        reasons = Counter()
        breakdown = Counter()
        sites = set()
        for page in range((int(task.get("result_count", 0)) + 99) // 100):
            rows = (_history_page(plugin, task, page, archived) if history_snapshot
                    else reseed_history.page_rows(plugin, task, page, archived))
            for row in rows:
                row = project_row(row, task, receipts, verifications, len(codes))
                identity = (row.get("downloader"), row.get("target_hash"))
                if all(identity) and result_group(row) == "added":
                    if identity in settled:
                        duplicates.add(len(codes))
                        row = project_row(row, task, receipts, verifications, len(codes), duplicate=True)
                    settled.add(identity)
                group = result_group(row)
                codes.append(GROUPS.index(group))
                counts[group] += 1
                causes.append(CAUSES.index(row["cause_category"]))
                cause_counts[row["cause_category"]] += 1
                if row["site"]:
                    sites.add(row["site"])
                reasons[group, row["summary"]] += 1
                breakdown[group, row["reason_label"], row["retry_tier"]] += 1
                searchable = " ".join((row["source_name"], row["message"], row["summary"], row["site"],
                                       row["reason_label"], row["retry_tier"],
                                       str(row.get("http_status") or ""), str(row.get("provider") or "")))
                search_rows.append((row["site"], row["summary"], searchable.casefold(),
                                    row["reason_label"], row["retry_tier"]))
        cached = (revision, codes, counts, causes, cause_counts, duplicates, search_rows, reasons, sorted(sites), breakdown)
        plugin._reseed_result_index = cached
    _, codes, counts, causes, cause_counts, duplicates, search_rows, reasons, sites, breakdown = cached
    allowed = (set(range(4)) if state == "all" else {0, 1, 2} if state == "important"
               else {GROUPS.index(state)})
    positions = []
    selected_total = 0
    terms = keyword.casefold().split()
    reason_counts, site_counts = Counter(), Counter()
    state_counts = dict.fromkeys(GROUPS, 0)
    indices = range(len(codes))
    for position in reversed(indices) if order == "desc" else indices:
        code = codes[position]
        category = CAUSES[causes[position]]
        if cause != "all" and not (category in ACTIONABLE if cause == "actionable" else category == cause):
            continue
        row_site, summary, search_text, label, tier = search_rows[position]
        if terms and not all(word in search_text for word in terms):
            continue
        matches_state = code in allowed or (state == "important" and category == "configuration")
        matches_site = not site or site == row_site
        matches_reason = ((not reason or reason == summary) and (not reason_label or reason_label == label)
                          and (not retry_tier or retry_tier == tier))
        if matches_site:
            state_counts[GROUPS[code]] += 1
            if matches_state:
                reason_counts[label] += 1
        if matches_state and matches_reason and row_site:
            site_counts[row_site] += 1
        if not (matches_state and matches_site and matches_reason):
            continue
        if selected_total >= offset and len(positions) < limit:
            positions.append(position)
        selected_total += 1
    pages = {}
    selected = []
    for position in positions:
        page, row_offset = divmod(position, 100)
        if page not in pages:
            pages[page] = reseed_history.page_rows(plugin, task, page, archived)
        row = project_row(pages[page][row_offset], task, receipts, verifications, position, duplicate=position in duplicates)
        if GROUPS.index(result_group(row)) != codes[position]:
            plugin._reseed_result_index = None
            raise ValueError("辅种记录已变化，请刷新后核对")
        selected.append(row)
    groups = [{"state": kind, "reason": text, "count": count} for (kind, text), count in reasons.most_common()]
    if facets is not None:
        facets.update(
            breakdown=[{"state": kind, "reason": text, "tier": tier, "count": count}
                       for (kind, text, tier), count in breakdown.most_common()],
            reason_counts=dict(reason_counts), site_counts=dict(site_counts), state_counts=state_counts,
        )
    return selected, selected_total, dict(counts), dict(cause_counts), list(sites), groups
