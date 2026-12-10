"""速度会话的纯 JSON 数据模型与字段转换，不启动扫描或后台资源。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..utils.torrent_adapter import TORRENT_ACTIVE
from .state import SPEED_MONITOR_SCHEMA_VERSION, SpeedMonitorStateMigrationError

SESSION_ACTIVE = "active"


@dataclass
class SpeedMonitorSession:
    """可持久化且从插件首次观察开始计时的下载任务会话。"""

    downloader_id: str
    downloader_type: str
    torrent_hash: str
    name: str
    total_bytes: int
    start_downloaded_bytes: int
    start_remaining_bytes: int
    last_downloaded_bytes: int
    first_observed_at: float
    last_observed_at: float
    last_effective_at: float
    last_valid_sample_at: float
    last_success_poll_at: float
    effective_seconds: float
    last_state: str
    target_identity: list = field(default_factory=list)
    anomaly_epoch: int = 0
    anomaly_active: bool = False
    status: str = SESSION_ACTIVE
    terminal_at: float = 0.0
    terminal_reason: str = ""
    had_error: bool = False
    had_anomaly: bool = False
    sample_eligible: bool = False
    completion_stats: dict = field(default_factory=dict)
    current_speed_bps: float = 0.0
    consecutive_abnormal_samples: int = 0
    decision: dict = field(default_factory=dict)
    schema_version: int = SPEED_MONITOR_SCHEMA_VERSION

    def to_dict(self) -> dict:
        """转换为可由 MoviePilot 插件数据接口保存的字典。"""
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict) -> "SpeedMonitorSession":
        """从已迁移字典恢复速度监控会话。"""
        if not isinstance(value, dict):
            raise SpeedMonitorStateMigrationError("session item must be a dict")
        downloader_id = str(value.get("downloader_id") or "").strip()
        torrent_hash = str(value.get("torrent_hash") or "").strip().lower()
        if not downloader_id or not torrent_hash:
            raise SpeedMonitorStateMigrationError("session identity is incomplete")
        first_observed_at = _float(value.get("first_observed_at"))
        last_observed_at = _float(value.get("last_observed_at"), first_observed_at)
        last_effective_at = _float(value.get("last_effective_at"), last_observed_at)
        last_state = str(value.get("last_state") or TORRENT_ACTIVE)
        return cls(
            downloader_id=downloader_id,
            downloader_type=str(value.get("downloader_type") or ""),
            torrent_hash=torrent_hash,
            name=str(value.get("name") or ""),
            total_bytes=_int(value.get("total_bytes")),
            start_downloaded_bytes=_int(value.get("start_downloaded_bytes")),
            start_remaining_bytes=_int(value.get("start_remaining_bytes")),
            last_downloaded_bytes=_int(value.get("last_downloaded_bytes")),
            first_observed_at=first_observed_at,
            last_observed_at=last_observed_at,
            last_effective_at=last_effective_at,
            last_valid_sample_at=_float(value.get("last_valid_sample_at")),
            last_success_poll_at=_float(value.get("last_success_poll_at"), last_observed_at),
            effective_seconds=_float(value.get("effective_seconds")),
            last_state=last_state,
            target_identity=list(value.get("target_identity") or []),
            anomaly_epoch=_int(value.get("anomaly_epoch")),
            anomaly_active=bool(value.get("anomaly_active", False)),
            status=str(value.get("status") or SESSION_ACTIVE),
            terminal_at=_float(value.get("terminal_at")),
            terminal_reason=str(value.get("terminal_reason") or ""),
            had_error=bool(value.get("had_error", False)),
            had_anomaly=bool(value.get("had_anomaly", False)),
            sample_eligible=bool(value.get("sample_eligible", False)),
            completion_stats=(
                dict(value.get("completion_stats"))
                if isinstance(value.get("completion_stats"), dict)
                else {}
            ),
            current_speed_bps=_float(value.get("current_speed_bps")),
            consecutive_abnormal_samples=_int(
                value.get("consecutive_abnormal_samples")
            ),
            decision=(
                dict(value.get("decision"))
                if isinstance(value.get("decision"), dict)
                else {}
            ),
            schema_version=SPEED_MONITOR_SCHEMA_VERSION,
        )


def _float(value: Any, default: float = 0.0) -> float:
    """安全转换持久化浮点字段。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _int(value: Any, default: int = 0) -> int:
    """安全转换持久化整数字段。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)
