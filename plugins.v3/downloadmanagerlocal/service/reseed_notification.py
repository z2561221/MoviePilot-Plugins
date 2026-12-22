"""新旧辅种执行器共用的单轮通知门禁。"""

from app.sdk.logging import logger

from ..storage.reseed_history import safe_text
from .notification_format import Card, DeliveryError, send_card

_RETRY = {"scheduled": "等待重试", "configuration": "等待配置更新", "stopped": "已停止重试", "disabled": "自动重试已关闭"}
_CAUSES = {"configuration": "配置待修", "transient": "临时故障", "compatibility": "兼容待查",
           "not_applicable": "无法匹配", "unknown": "原因待查"}


def build_reseed_card(*, status, added, failed, skipped, source, details=(), scanned=None, pending=0,
                      cause_counts=None, matched=None, retry_counts=None, scan_pending=False,
                      addition_limit=None, submission_count=0):
    """模板预览与运行结果共用字段，来源、候选和处理结果分别计数。"""
    if status == "completed" and (failed or pending):
        status = "partial"
    if status == "failed":
        title = "❌ 下载中心 · 辅种失败"
    elif status == "cancelled":
        title = "⏹ 下载中心 · 辅种已停止"
    elif failed or pending or status == "partial":
        title = "⚠️ 下载中心 · 辅种部分完成"
    else:
        title = "✅ 下载中心 · 辅种完成"
    fields = [("辅种来源", source, False)]
    if scanned is not None:
        fields.append(("扫描任务", f"{scanned} 个源任务", False))
    if matched is not None:
        fields.append(("站点候选", f"{matched} 条", False))
    fields.extend((("添加成功", f"{added} 条", False), ("添加失败", f"{failed} 条", False),
                   ("本轮跳过", f"{skipped} 条", False)))
    lines = [f"新增 {added} · 失败 {failed} · 跳过 {skipped}", f"来源：{source}"]
    if pending:
        fields.append(("待核实", pending, False))
        lines.append(f"待核实 {pending} 条")
    if scan_pending:
        full = addition_limit and submission_count >= addition_limit
        resume = "本轮名额已满，下轮继续扫描" if full else "已保存进度，下轮继续扫描"
        fields.append(("下轮扫描", resume, True))
        lines.append(resume)
    retries = {key: retry_counts[key] for key in _RETRY if retry_counts and retry_counts.get(key, 0) > 0}
    if retries:
        actions = " · ".join(f"{_RETRY[key]} {count} 条" for key, count in retries.items())
        fields.append(("后续处理", actions, True))
        lines.append(actions)
    counts = {key: count for key, count in (cause_counts or {}).items() if type(count) is int and count > 0}
    issues = " · ".join(f"{label} {counts[key]}" for key, label in _CAUSES.items() if key in counts)
    if issues:
        fields.append(("异常归因", issues, True))
        lines.append(issues)
    return Card(title, tuple(lines), tuple(safe_text(item) for item in details),
                notice_type='reseed', details_title='辅种明细', fields=tuple(fields),
                variables={"status": status, "mode": source, "added": added, "failed": failed, "skipped": skipped,
                           "scanned": scanned, "matched": matched, "pending": pending, "cause_counts": counts,
                           "retry_counts": retries, "scan_pending": scan_pending, "addition_limit": addition_limit,
                           "submission_count": submission_count})


def notify_reseed_result(plugin, *, status, added, failed, skipped, source, pending=0, **summary):
    """缺省开启；仅跳过的普通轮次保持静默。"""
    if getattr(plugin, "_iyuu_notify", True) is False or not (added or failed or pending or status == "failed"):
        return
    try:
        send_card(plugin, build_reseed_card(status=status, added=added, failed=failed, skipped=skipped,
                                             source=source, pending=pending, **summary))
    except DeliveryError as error:
        logger.warning(f"辅种结果通知失败：{error}")
