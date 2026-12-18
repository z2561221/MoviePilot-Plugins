"""新旧辅种执行器共用的单轮通知门禁。"""

from app.sdk.logging import logger

from ..storage.reseed_history import safe_text
from .notification_format import Card, DeliveryError, send_card


def notify_reseed_result(plugin, *, status, added, failed, skipped, source, details=(), scanned=None):
    """缺省开启，只结算有新增、有失败或整体失败的轮次。"""
    if getattr(plugin, "_iyuu_notify", True) is False or not (added or failed or status == "failed"):
        return
    if status == "failed":
        title = "❌ 下载中心 · 辅种失败"
    elif status == "cancelled":
        title = "⏹ 下载中心 · 辅种已停止"
    elif failed or status == "partial":
        title = "⚠️ 下载中心 · 辅种部分完成"
    else:
        title = "✅ 下载中心 · 辅种完成"
    try:
        fields = (('模式', source, False), ('状态', {'failed': '失败', 'cancelled': '已停止',
                  'partial': '部分完成'}.get(status, '部分完成' if failed else '完成'), False),
                  ('新增', added, False), ('失败', failed, False), ('跳过', skipped, False))
        if scanned is not None:
            fields += (('扫描', scanned, False),)
        send_card(plugin, Card(title, (f"新增 {added} · 失败 {failed} · 跳过 {skipped}",
                                       f"来源：{source}"), tuple(safe_text(item) for item in details),
                               notice_type='reseed', details_title='辅种明细', fields=fields,
                               variables={"status": status, "mode": source, "added": added, "failed": failed,
                                              "skipped": skipped, "scanned": scanned}))
    except DeliveryError as error:
        logger.warning(f"辅种结果通知失败：{error}")
