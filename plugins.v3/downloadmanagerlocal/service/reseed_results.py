"""辅种结果投影与轻量分页索引，原始结果和回执继续由存储层维护。"""

import hashlib
import json

from ..storage import reseed_history
from ..utils.reseed_diagnostics import ACTIONABLE, CAUSES, fields
from .reseed_state import task_lock

GROUPS = ("added", "failed", "pending", "skipped")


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
    row.update(fields(row))
    row["result_id"] = row.get("result_id") or hashlib.sha256(
        f"{task['task_id']}:{position}".encode()).hexdigest()[:32]
    for key in ("message", "source_name", "site", "downloader", "source_downloader", "action_hint"):
        row[key] = reseed_history.safe_text(row.get(key, ""))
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
        _, _, counts, causes = page_results(plugin, task, archived, 0, 0, "all", verifications,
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
        "task_id": task.get("task_id"),
        "created_at": task.get("created_at", 0),
        "result_count": task.get("result_count", 0),
    }
    return hashlib.sha256(json.dumps(
        [identity, archived, receipts, verifications], sort_keys=True, ensure_ascii=False,
    ).encode()).digest()


def page_results(plugin, task, archived, offset, limit, state, verifications, cause="all", *,
                 receipt_snapshot=None, history_snapshot=False):
    """首次逐页建字节索引，后续只读本页详情；实例最多保留一个索引。"""
    receipts = reseed_history.receipts(plugin, task["task_id"]) if receipt_snapshot is None else receipt_snapshot
    revision = _result_index_revision(task, archived, receipts, verifications)
    cached = getattr(plugin, "_reseed_result_index", None)
    if cached is None or cached[0] != revision:
        codes = bytearray()
        settled, duplicates = set(), set()
        counts = dict.fromkeys(GROUPS, 0)
        causes = bytearray()
        cause_counts = dict.fromkeys(CAUSES, 0)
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
        cached = (revision, codes, counts, causes, cause_counts, duplicates)
        plugin._reseed_result_index = cached
    _, codes, counts, causes, cause_counts, duplicates = cached
    allowed = (set(range(4)) if state == "all" else {0, 1, 2} if state == "important"
               else {GROUPS.index(state)})
    positions = []
    selected_total = 0
    skipped = 0
    for position, code in enumerate(codes):
        category = CAUSES[causes[position]]
        if code not in allowed and not (state == "important" and category == "configuration"):
            continue
        if cause != "all" and not (category in ACTIONABLE if cause == "actionable" else category == cause):
            continue
        selected_total += 1
        if skipped < offset:
            skipped += 1
            continue
        if len(positions) < limit:
            positions.append(position)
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
    return selected, selected_total, dict(counts), dict(cause_counts)
