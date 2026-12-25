"""下载速度异常通知与 Telegram 回调的轻量协议。"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any

from .notification_format import (
    Card,
    DeliveryError,
    field,
    retire_telegram,
    send_card,
    telegram_refs,
)

SPEED_MONITOR_CALLBACK_PREFIX = "dmsm"
TELEGRAM_CALLBACK_LIMIT_BYTES = 64
MESSAGE_ACTION_FIELDS = (
    "plugin_id",
    "channel",
    "userid",
    "text",
    "source",
    "original_message_id",
    "original_chat_id",
)
SPEED_ALERT_TTL_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class CallbackValidation:
    """Telegram 回调契约校验结果。"""

    accepted: bool
    reason: str
    token: str = ""
    action: str = ""


def build_speed_monitor_callback(plugin_id: str, token: str, action: str, *, nonce: str = "") -> str:
    """生成符合 MoviePilot 插件格式且不超过 64 字节的回调数据。"""
    clean_plugin_id = str(plugin_id or "").strip()
    clean_token = str(token or "").strip()
    clean_action = str(action or "").strip()
    if nonce:
        if not str(nonce).isascii() or not all(char.isalnum() or char in "_-" for char in str(nonce)):
            raise ValueError("invalid confirmation nonce")
        clean_action = f"{clean_action}.{nonce}"
    if not clean_plugin_id or not clean_token or not clean_action:
        raise ValueError("plugin_id、token 和 action 不能为空")
    if ":" in clean_token or ":" in clean_action or "|" in clean_plugin_id:
        raise ValueError("callback 字段包含保留分隔符")
    callback_data = (
        f"[PLUGIN]{clean_plugin_id}|"
        f"{SPEED_MONITOR_CALLBACK_PREFIX}:{clean_token}:{clean_action}"
    )
    if len(callback_data.encode("utf-8")) > TELEGRAM_CALLBACK_LIMIT_BYTES:
        raise ValueError("telegram callback_data exceeds 64 bytes")
    return callback_data


def parse_speed_monitor_callback(text: Any) -> tuple[str, str] | None:
    """解析 MoviePilot MessageAction 已拆出的速度监控回调正文。"""
    parts = str(text or "").split(":", 2)
    if len(parts) != 3 or parts[0] != SPEED_MONITOR_CALLBACK_PREFIX:
        return None
    token = parts[1].strip()
    action = parts[2].strip()
    if not token or not action:
        return None
    return token, action


def is_telegram_channel(channel: Any) -> bool:
    """兼容 NotificationChannel 枚举和值字符串判断 Telegram 渠道。"""
    value = getattr(channel, "value", channel)
    return str(value or "").strip().lower() == "telegram"


def validate_speed_monitor_callback(
    event_data: dict,
    *,
    plugin_id: str,
    telegram_userid: str,
    token: str,
    expires_at: float,
    now: float,
) -> CallbackValidation:
    """按 MP 目标用户、短 token 和过期时间校验 Telegram 回调。"""
    data = event_data if isinstance(event_data, dict) else {}
    if data.get("plugin_id") != plugin_id:
        return CallbackValidation(False, "foreign_plugin")
    if not is_telegram_channel(data.get("channel")):
        return CallbackValidation(False, "non_telegram")
    parsed = parse_speed_monitor_callback(data.get("text"))
    if not parsed:
        return CallbackValidation(False, "foreign_callback")
    callback_token, action = parsed
    if callback_token != str(token or ""):
        return CallbackValidation(False, "token_mismatch")
    if str(data.get("userid") or "") != str(telegram_userid or ""):
        return CallbackValidation(False, "unauthorized_user")
    if float(now) >= float(expires_at):
        return CallbackValidation(False, "expired")
    return CallbackValidation(True, "accepted", callback_token, action)


def original_message_kwargs(event_data: dict) -> dict:
    """返回通过 post_message 原地编辑 Telegram 卡片所需字段。"""
    data = event_data if isinstance(event_data, dict) else {}
    return {
        "source": data.get("source"),
        "original_message_id": data.get("original_message_id"),
        "original_chat_id": data.get("original_chat_id"),
    }


def _human_bytes(value: Any) -> str:
    """把字节或字节每秒数转换为紧凑可读文本。"""
    try:
        number = max(0.0, float(value or 0.0))
    except (TypeError, ValueError):
        number = 0.0
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    unit = units[0]
    for candidate in units:
        unit = candidate
        if number < 1024 or candidate == units[-1]:
            break
        number /= 1024
    return f"{number:.1f} {unit}"


def _human_duration(value: Any) -> str:
    """把秒数转换为稳定的时分秒文本。"""
    try:
        seconds = max(0, int(float(value or 0.0)))
    except (TypeError, ValueError):
        seconds = 0
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}小时{minutes}分{seconds}秒"
    if minutes:
        return f"{minutes}分{seconds}秒"
    return f"{seconds}秒"


def task_identity(downloader, name):
    """构造两种渠道及交互卡共用的短任务身份。"""
    return f"[{field(downloader, 48) or '未知下载器'}] {field(name, 56) or '未命名任务'}"


def _speed_card(session, decision):
    """首屏展示判断依据，把长身份和风险分别放入不同层。"""
    details = decision if isinstance(decision, dict) else {}
    progress = max(0.0, min(1.0, float(details.get("progress") or 0.0)))
    name = getattr(session, "name", "")
    return Card("🚨 下载中心 · 速度异常告警", (
        task_identity(session.downloader_id, name),
        f"当前速度：{_human_bytes(details.get('current_speed_bps'))}/s · 参考速度：{_human_bytes(details.get('reference_speed_bps'))}/s",
        f"进度：{progress:.1%} · 体积：{_human_bytes(session.total_bytes)}",
        f"有效时长：{_human_duration(details.get('effective_seconds'))} · 允许时限：{_human_duration(details.get('allowed_seconds'))}",
    ), (f"完整任务：{name}",) if name else (), "删除会同时清理该种子的全部数据且不可恢复。", session.torrent_hash,
        notice_type='speed_monitor', details_title='任务身份',
        fields=(('下载器', field(session.downloader_id, 48), False), ('任务', field(name, 96), True),
                ('当前速度', _human_bytes(details.get('current_speed_bps')) + '/s', False),
                ('参考速度', _human_bytes(details.get('reference_speed_bps')) + '/s', False),
                ('任务进度', f'{progress:.1%}', False), ('任务体积', _human_bytes(session.total_bytes), False),
                ('有效时长', _human_duration(details.get('effective_seconds')), False),
                ('允许时限', _human_duration(details.get('allowed_seconds')), False)),
        variables={"status": 'alert', "downloader": field(session.downloader_id, 48), "task_name": field(name, 96),
                       "current_speed": _human_bytes(details.get('current_speed_bps')) + '/s',
                       "reference_speed": _human_bytes(details.get('reference_speed_bps')) + '/s', "progress": f'{progress:.1%}',
                       "duration": _human_duration(details.get('effective_seconds')), "retract_status": '',
                       "size": _human_bytes(session.total_bytes), "allowed_duration": _human_duration(details.get('allowed_seconds'))})


def format_speed_alert_text(session: Any, decision: dict, *, html_mode: bool = False) -> str:
    """按渠道输出一次速度告警正文。"""
    return _speed_card(session, decision).render(html_mode)


def _notification_stopped(plugin: Any, generation: int) -> bool:
    """通知请求回包后按原代次停止后续渠道和告警派发。"""
    event = getattr(plugin, "_event", None)
    return (generation != int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
            or (event is not None and event.is_set()))


def _resolve_telegram_userid(plugin: Any) -> str:
    """按 MP 超级管理员通知设置解析 Telegram 用户 ID。"""
    injected = str(
        getattr(plugin, "_speed_monitor_telegram_userid", "") or ""
    ).strip()
    if injected:
        return injected
    try:
        from ..adapter.telegram_target import resolve_admin_telegram_userid

        return resolve_admin_telegram_userid()
    except (AttributeError, ImportError, RuntimeError, TypeError, ValueError):
        return ""


def _speed_alert_buttons(plugin_id: str, token: str) -> list[list[dict]]:
    """生成关闭和进入删除确认流程的 Telegram 按钮。"""
    return [[
        {
            "text": "关闭",
            "callback_data": build_speed_monitor_callback(
                plugin_id, token, "close"
            ),
        },
        {
            "text": "删除种子及全部数据",
            "callback_data": build_speed_monitor_callback(
                plugin_id, token, "delete"
            ),
        },
    ]]


def send_speed_alert(
    plugin: Any,
    alert: dict,
    session: Any,
    *,
    now: float,
    token_factory: Callable[[], str] | None = None,
    notification_type: Any = None,
    runtime: Any = None,
) -> bool:
    """按开关发送插件异常通知并把交互身份写入告警状态。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    if not getattr(plugin, "_speed_monitor_notify", True) or _notification_stopped(plugin, generation):
        return False
    key = f"{session.downloader_id}:{session.torrent_hash}"
    guard = runtime.session_lock(key) if hasattr(runtime, "session_lock") else nullcontext()
    with guard:
        if alert.get("status", "pending") != "pending" or _io_count(runtime, alert):
            return False
        change_speed_io(runtime, alert, 1)
    try:
        return _send_claimed_alert(plugin, alert, session, now, token_factory, notification_type, generation, guard)
    finally:
        with guard:
            change_speed_io(runtime, alert, -1)
            if alert.get("terminal_delivery", {}).get("sent") is False:
                alert.pop("terminal_delivery", None)


def _io_count(runtime, alert):
    """瞬时认领不写入持久化状态，重载不会留下占用标记。"""
    return getattr(runtime, "notification_io", {}).get(id(alert), 0)


def change_speed_io(runtime, alert, delta):
    """调用者仅在原会话锁内修改计数，不带锁等待 Telegram。"""
    if runtime is None:
        return
    if not hasattr(runtime, "notification_io"):
        runtime.notification_io = {}
    count = _io_count(runtime, alert) + delta
    if count:
        runtime.notification_io[id(alert)] = count
    else:
        runtime.notification_io.pop(id(alert), None)


def _send_claimed_alert(plugin, alert, session, now, token_factory, notification_type, generation, guard):
    """发送过程中可能已恢复或完成，收到回执不能把终态翻回 notified。"""
    token_factory = token_factory or (lambda: secrets.token_urlsafe(6))
    telegram_userid = _resolve_telegram_userid(plugin)
    kwargs = {}
    with guard:
        if alert.get("status", "pending") != "pending" or alert.get("notification_uncertain"):
            return False
        if telegram_userid:
            token = str(alert.get("token") or token_factory() or "").strip()
            if not token or ":" in token:
                raise ValueError("invalid speed alert callback token")
            alert.update(token=token, telegram_userid=telegram_userid, expires_at=float(now) + SPEED_ALERT_TTL_SECONDS)
            kwargs["targets"] = {"telegram_userid": telegram_userid}
            kwargs["buttons"] = _speed_alert_buttons(plugin.__class__.__name__, token)
        card = _speed_card(session, alert.get("decision"))

    def receipt(ref, retained):
        """先记下直发回执再挂按钮；已补偿撤回时只移除对应的地址。"""
        with guard:
            refs = telegram_refs(*alert.get("telegram_messages", []), ref)
            if not retained:
                refs = [item for item in refs if len(telegram_refs(item, ref)) != 1]
            alert["telegram_messages"] = refs
            if retained and alert.get("status", "pending") == "pending":
                alert["status"] = "notified"
            elif retained and alert.get("terminal_delivery") is not None:
                alert["terminal_delivery"]["sent"] = True
            elif not retained and not refs and alert.get("status") == "notified" and "notified_at" not in alert:
                alert["status"] = "pending"

    refs = send_card(plugin, card, **kwargs, return_tg_refs=True,
                     on_reference=receipt, stopped=lambda: _notification_stopped(plugin, generation), notification_type=notification_type)
    with guard:
        alert["telegram_messages"] = telegram_refs(*alert.get("telegram_messages", []), *refs)
        if _notification_stopped(plugin, generation):
            return False
        if alert.get("status", "pending") == "pending":
            alert.update(status="notified", updated_at=float(now))
        elif alert.get("terminal_delivery") is not None:
            alert["terminal_delivery"]["sent"] = True
        alert["notified_at"] = float(now)
        alert.pop("notification_error", None)
    return True


def queue_speed_terminal(runtime, alert, session, status):
    """在转换前记下实际发送状态和本次速度，不扫描旧终态来猜测是否通知过。"""
    alert.pop("confirmation_nonce", None)
    sent = alert.get("status") in {"notified", "confirming"}
    if status in {"recovered", "completed"} and (sent or _io_count(runtime, alert)):
        alert["terminal_delivery"] = {"sent": sent, "sample": dict(session.decision), "retired": []}


def settle_speed_alert(plugin, runtime, alert, generation):
    """只认领一个周期的终态工作；所有渠道调用都位于锁外。"""
    def stopped():
        return _notification_stopped(plugin, generation) or getattr(plugin, "_speed_monitor_runtime", runtime) is not runtime

    key = f"{alert['downloader_id']}:{alert['torrent_hash']}"
    guard = runtime.session_lock(key)
    with guard:
        work = alert.get("terminal_delivery")
        if not work or not work["sent"] or _io_count(runtime, alert):
            return False
        change_speed_io(runtime, alert, 1)
        recovered = alert["status"] == "recovered"
        identity = task_identity(alert["downloader_id"], alert.get("name") or alert["torrent_hash"])
        refs = telegram_refs(*alert.get("telegram_messages", []), alert.get("confirmation_message"))
        done = list(work["retired"])
        sample = work["sample"]
    try:
        title = "✅ 下载中心 · 下载速度已恢复" if recovered else "✅ 下载中心 · 下载已完成"
        lines = (identity,)
        if recovered:
            lines += (f"当前速度：{_human_bytes(sample.get('current_speed_bps'))}/s · 参考速度：{_human_bytes(sample.get('reference_speed_bps'))}/s",
                      f"进度：{max(0, min(1, float(sample.get('progress') or 0))):.1%}")
        card = Card(title, lines)
        for ref in refs:
            if stopped():
                return False
            if ref not in telegram_refs(*done):
                result = retire_telegram(plugin, ref, card, marked="已标记恢复" if recovered else "已标记完成")
                if result == "未能更新":
                    with guard:
                        work["delivery_error"] = "telegram_retract_failed"
                    return True
                done.append({**ref, "result": result})
                with guard:
                    work["retired"] = list(done)
        if stopped():
            return False
        if recovered and getattr(plugin, "_speed_monitor_notify", True):
            outcomes = [item["result"] for item in done]
            summary = "、".join(f"{item} {outcomes.count(item)} 条" for item in dict.fromkeys(outcomes))
            retract_status = summary or '无可撤回的消息引用'
            send_card(plugin, Card(title, (*lines, "原异常告警" + retract_status), notice_type='speed_monitor',
                                   fields=(('下载器', field(alert['downloader_id'], 48), False),
                                           ('任务', field(alert.get('name') or alert['torrent_hash'], 96), True),
                                           ('当前速度', _human_bytes(sample.get('current_speed_bps')) + '/s', False),
                                           ('参考速度', _human_bytes(sample.get('reference_speed_bps')) + '/s', False),
                                           ('原告警处置', retract_status, True)),
                                   variables={"status": 'recovered', "downloader": field(alert['downloader_id'], 48),
                                       "task_name": field(alert.get('name') or alert['torrent_hash'], 96),
                                       "current_speed": _human_bytes(sample.get('current_speed_bps')) + '/s',
                                       "reference_speed": _human_bytes(sample.get('reference_speed_bps')) + '/s',
                                       "progress": f"{max(0, min(1, float(sample.get('progress') or 0))):.1%}",
                                       "duration": _human_duration(sample.get('effective_seconds')), "retract_status": retract_status}), stopped=stopped)
        if stopped():
            return False
        with guard:
            alert.pop("terminal_delivery", None)
        return True
    except DeliveryError as error:
        with guard:
            work["delivery_error"] = str(error)
        return True
    finally:
        with guard:
            change_speed_io(runtime, alert, -1)


def dispatch_pending_speed_alerts(
    plugin: Any,
    runtime: Any,
    now: float,
    *,
    token_factory: Callable[[], str] | None = None,
    notification_type: Any = None,
) -> int:
    """派发全部 pending 告警，失败项保留以便下轮重试。"""
    if not getattr(plugin, "_speed_monitor_notify", True):
        return 0
    sent = 0
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    for alert in list(runtime.alerts.values()):
        if (_notification_stopped(plugin, generation)
                or getattr(plugin, "_speed_monitor_runtime", runtime) is not runtime):
            break
        if not isinstance(alert, dict) or alert.get("status") != "pending" or alert.get("notification_uncertain"):
            continue
        session_key = (
            f"{alert.get('downloader_id')}:{alert.get('torrent_hash')}"
        )
        session = runtime.sessions.get(session_key)
        if session is None or getattr(session, "status", "") != "active":
            continue
        try:
            if send_speed_alert(
                plugin,
                alert,
                session,
                now=now,
                token_factory=token_factory,
                notification_type=notification_type,
                runtime=runtime,
            ):
                sent += 1
        except DeliveryError as error:
            alert["notification_error"] = str(error)
            if error.uncertain:
                alert["notification_uncertain"] = True
            alert["updated_at"] = float(now)
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
            alert["notification_error"] = str(error)
            alert["updated_at"] = float(now)
    return sent
