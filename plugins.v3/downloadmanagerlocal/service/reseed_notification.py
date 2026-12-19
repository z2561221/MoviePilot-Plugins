"""新旧辅种执行器共用的单轮通知门禁。"""

from app.sdk.logging import logger

from ..storage.reseed_history import safe_text
from .notification_format import Card, DeliveryError, send_card


def notify_reseed_result(plugin, *, status, added, failed, skipped, source, details=(), scanned=None,
                         pending=0, cause_counts=None):
    """缺省开启，只结算有新增、有失败或整体失败的轮次。"""
    if getattr(plugin, "_iyuu_notify", True) is False or not (added or failed or pending or status == "failed"):
        return
    if status == "failed":
        title = "❌ 下载中心 · 辅种失败"
    elif status == "cancelled":
        title = "⏹ 下载中心 · 辅种已停止"
    elif failed or pending or status == "partial":
        title = "⚠️ 下载中心 · 辅种部分完成"
    else:
        title = "✅ 下载中心 · 辅种完成"
    try:
        fields = (('模式', source, False), ('状态', {'failed': '失败', 'cancelled': '已停止',
                  'partial': '部分完成'}.get(status, '部分完成' if failed else '完成'), False),
                  ('新增', added, False), ('失败', failed, False), ('跳过', skipped, False))
        if scanned is not None:
            fields += (('扫描', scanned, False),)
        if pending:
            fields += (('待核实', pending, False),)
        labels = {"configuration": "配置待修", "transient": "临时故障", "compatibility": "兼容待查",
                  "not_applicable": "无法匹配", "unknown": "原因待查"}
        raw_counts = {key: count for key, count in (cause_counts or {}).items()
                      if isinstance(count, int) and count > 0}
        issue_groups = tuple(f"{labels[key]} {raw_counts[key]}" for key in labels if key in raw_counts)
        if issue_groups:
            fields += (("异常归因", " · ".join(issue_groups), True),)
        send_card(plugin, Card(title, (f"新增 {added} · 失败 {failed} · 跳过 {skipped}",
                                       f"来源：{source}", *issue_groups, *((f"待核实 {pending}",) if pending else ())),
                               tuple(safe_text(item) for item in details),
                               notice_type='reseed', details_title='辅种明细', fields=fields,
                               variables={"status": status, "mode": source, "added": added, "failed": failed,
                                              "skipped": skipped, "scanned": scanned, "pending": pending,
                                              "cause_counts": raw_counts}))
    except DeliveryError as error:
        logger.warning(f"辅种结果通知失败：{error}")
