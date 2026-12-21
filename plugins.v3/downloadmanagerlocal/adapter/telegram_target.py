"""MoviePilot 管理员 Telegram 通知目标适配器。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..utils.operation_errors import STORAGE_ERRORS


def resolve_admin_telegram_userid(
    user_oper_factory: Callable[[], Any] | None = None,
    username: str = "",
) -> str:
    """从 MoviePilot 用户通知设置读取管理员 Telegram 用户 ID。"""
    if user_oper_factory is None:
        from app.db.oper.user import UserOper
        from app.sdk.config import settings

        user_oper_factory = UserOper
        username = username or settings.SUPERUSER
    try:
        targets = user_oper_factory().get_settings(str(username or "").strip())
    except STORAGE_ERRORS:
        return ""
    if not isinstance(targets, dict):
        return ""
    return str(targets.get("telegram_userid") or "").strip()


__all__ = ("resolve_admin_telegram_userid",)
