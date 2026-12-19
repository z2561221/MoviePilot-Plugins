"""辅种结果投影与轻量分页索引，原始结果和回执继续由存储层维护。"""

import hashlib
import json

from ..storage import reseed_history
from ..utils.reseed_diagnostics import ACTIONABLE, CAUSES, fields

GROUPS = ("added", "failed", "pending", "skipped")


def result_group(row):
    """各状态投影到原有互斥筛选分组。"""
    state = row.get("state")
    if state in {"failed", "verification_failed"}:
        return "failed"
    if state in {"added", "checking", "verified", "seeding"}:
        return "added"
    return "skipped" if state == "skipped" else "pending"


def project_row(row, task, receipts, verifications, position=0):
    """合并明确回执后脱敏，既不修改存储页，也不猜旧布尔结果。"""
    if row.get("message") in {"已存在或未提交", "已存在或等待核对提交结果"}:
        row.update(state="pending", message="旧记录未保存具体原因，提交结果待核实", reason_code="legacy_unknown")
    identity = f"{row.get('downloader', '')}::{row.get('target_hash', '')}"
    receipt = receipts.get(identity)
    if receipt and row.get("state") in {"pending", "added", "checking", "verified", "seeding", "verification_failed"}:
        row.update(receipt)
        row["cause_category"] = receipt.get("cause_category", "")
        row["action_hint"] = receipt.get("action_hint", "")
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


def page_results(plugin, task, archived, offset, limit, state, verifications, cause="all"):
    """首次逐页建字节索引，后续只读本页详情；实例最多保留一个索引。"""
    receipts = reseed_history.receipts(plugin, task["task_id"])
    revision = hashlib.sha256(json.dumps(
        [task, archived, receipts, verifications], sort_keys=True, ensure_ascii=False,
    ).encode()).digest()
    cached = getattr(plugin, "_reseed_result_index", None)
    if cached is None or cached[0] != revision:
        codes = bytearray()
        counts = dict.fromkeys(GROUPS, 0)
        causes = bytearray()
        cause_counts = dict.fromkeys(CAUSES, 0)
        for page in range((int(task.get("result_count", 0)) + 99) // 100):
            for row in reseed_history.page_rows(plugin, task, page, archived):
                row = project_row(row, task, receipts, verifications, len(codes))
                group = result_group(row)
                codes.append(GROUPS.index(group))
                counts[group] += 1
                causes.append(CAUSES.index(row["cause_category"]))
                cause_counts[row["cause_category"]] += 1
        cached = (revision, codes, counts, causes, cause_counts)
        plugin._reseed_result_index = cached
    _, codes, counts, causes, cause_counts = cached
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
        row = project_row(pages[page][row_offset], task, receipts, verifications, position)
        if GROUPS.index(result_group(row)) != codes[position]:
            plugin._reseed_result_index = None
            raise ValueError("辅种记录已变化，请刷新后核对")
        selected.append(row)
    return selected, selected_total, dict(counts), dict(cause_counts)
