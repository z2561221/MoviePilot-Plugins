"""豆瓣中心桌面卡：只读已保存记录，不识别媒体或清理观察状态。"""

from time import strftime, strptime


def get_widgets():
    """声明订阅记录摘要。"""
    return [{"key": "main", "name": "豆瓣订阅记录", "kind": "metrics",
             "description": "已保存的订阅及观察日志数量与最近订阅"}]


def _records(plugin, key):
    value = plugin.get_data(key)
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError("invalid saved records")
    return value


def _date(value):
    try:
        return strftime("%Y-%m-%d %H:%M:%S", strptime(str(value or ""), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, TypeError):
        return ""


def get_widget_data(plugin, key=""):
    """投影有限字段，不把保留记录数称为全部或当前订阅数。"""
    if key not in ("", "main"):
        return None
    records = _records(plugin, "subscribe_records")
    logs = _records(plugin, "anti_cheat_logs")
    payload = {"kind": "metrics", "title": "豆瓣中心",
               "subtitle": "已保存记录，非当前全部订阅", "metrics": [], "items": []}
    if not records and not logs:
        payload["subtitle"] = "尚无已保存的订阅或观察日志"
        return payload
    payload["metrics"] = [
        {"id": "subscriptions", "label": "订阅记录", "value": str(len(records))},
        {"id": "observations", "label": "观察日志", "value": str(len(logs))},
    ]
    recent = sorted(records, key=lambda item: _date(item.get("time")), reverse=True)[:5]
    for index, item in enumerate(recent):
        title = str(item.get("title") or "未命名条目")[:80]
        payload["items"].append({"id": f"record-{index}", "title": title,
                                 "subtitle": _date(item.get("time"))[:16] or "记录时间未知"})
    if recent and _date(recent[0].get("time")):
        payload["subtitle"] = f"已保存记录 · 最新订阅 {_date(recent[0].get('time'))[:16]}"
    return payload

