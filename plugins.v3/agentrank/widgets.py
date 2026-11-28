"""默认画像的桌面榜单快照；不生成榜单、不触发恢复日志。"""

from datetime import datetime
from urllib.parse import quote


def get_widgets():
    """声明与网页仪表盘同键的独立桌面投影。"""
    return [{"key": "main", "name": "默认画像推荐榜单", "kind": "list",
             "description": "仅展示插件所选默认 Emby 画像已生成的榜单，最多五项"}]


def _generated_at(value):
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed.strftime("%Y-%m-%d %H:%M") + (f" {parsed.tzname()}" if parsed.tzinfo else "")
    except (ValueError, TypeError):
        return "时间未知"


def get_widget_data(plugin, key=""):
    """严格核对默认画像归属，仅输出标题、类型和已保存的生成时间。"""
    if key not in ("", "main"):
        return None
    config = plugin._config or {}
    profile_id = str(config.get("default_profile_id") or "").strip()
    identity = next((item for item in config.get("emby_identities") or []
                     if isinstance(item, dict) and item.get("profile_id") == profile_id), None)
    payload = {"kind": "list", "title": "Agent榜单中心",
               "subtitle": "尚未选择默认画像", "metrics": [], "items": []}
    if not profile_id or identity is None:
        return payload
    name = str(identity.get("username") or "默认画像")[:48]
    payload["subtitle"] = f"{name} · 尚未生成榜单"
    # 不调用容错仓库：它在坏数据/串画像时会写恢复日志。
    board = plugin.get_data(key=f"recommendation_board:profile:{quote(profile_id, safe='@._-')}")
    if board is None:
        return payload
    if not isinstance(board, dict) or board.get("profile_id") != profile_id:
        raise ValueError("invalid board ownership")
    items = board.get("recommendations")
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError("invalid saved board")
    payload["subtitle"] = f"{name} · 生成于 {_generated_at(board.get('generated_at'))}"
    for index, item in enumerate(items[:5]):
        media_type = {"movie": "电影", "tv": "剧集", "电影": "电影", "电视剧": "剧集"}.get(item.get("media_type"), "影视")
        payload["items"].append({
            "id": f"rank-{index + 1}", "title": str(item.get("title") or "未命名条目")[:80],
            "subtitle": media_type, "trailing": f"#{index + 1}",
        })
    return payload

