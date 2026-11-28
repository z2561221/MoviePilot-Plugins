"""下载中心桌面卡：只读持久化计数，不连接下载器或运行任务。"""

from types import SimpleNamespace

from .model.state import load_iyuu_stats, load_pieces_stats, load_transfer_stats


def get_widgets():
    """声明独立于网页仪表盘的桌面状态卡。"""
    return [{"key": "main", "name": "转种与辅种", "kind": "metrics",
             "description": "当前实例已保存的转种、IYUU 与 Pieces 计数"}]


def get_widget_data(plugin, key=""):
    """读取已有计数；错误交给宿主标记不可用，不冒充零次成功。"""
    if key not in ("", "main"):
        return None
    names = ("transfer_stats", "iyuu_stats", "pieces_stats")
    values = {name: plugin.get_data(name) for name in names}
    for value in values.values():
        if value is not None and not isinstance(value, dict):
            raise ValueError("invalid saved task counters")
        for field in ("success_total", "fallback_success", "fail_total",
                      "today_success", "today_fallback", "today_fail"):
            count = (value or {}).get(field, 0)
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("invalid saved task counter")
    payload = {"kind": "metrics", "title": "下载中心",
               "subtitle": "已保存任务计数 · 今日按服务器日期", "metrics": [], "items": []}
    if not any(values.values()):
        payload["subtitle"] = "尚无已保存的转种或辅种记录"
        return payload
    source = SimpleNamespace(get_data=values.get)
    for identifier, label, stats in (
        ("transfer", "转种成功", load_transfer_stats(source)),
        ("iyuu", "IYUU 成功", load_iyuu_stats(source)),
        ("pieces", "Pieces 成功", load_pieces_stats(source)),
    ):
        if values[identifier + "_stats"]:
            payload["metrics"].append({
                "id": identifier, "label": label, "value": str(stats["success_total"]),
                "subValue": f"今日 {stats['today_success']}", "tone": "success",
            })
    return payload

