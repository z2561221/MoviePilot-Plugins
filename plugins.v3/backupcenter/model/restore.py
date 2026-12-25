"""本次已解包恢复负载的规划模型。"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class RestoreServiceError(RuntimeError):
    """表示恢复预检、兼容性或写入失败。"""


@dataclass(frozen=True)
class RestorePayloadPlan:
    """配置缺失用 None；数据保留文件存在性、目标身份和已验证行。"""

    root: Path
    system_settings: dict[str, Any] | None
    plugin_configs: dict[str, Any] | None
    plugin_data_present: bool
    data_plugin_ids: tuple[str, ...]
    data_rows: tuple[tuple[str, str, Any], ...]
    data_snapshot: dict[str, list[tuple[str, Any]]] | None = None


@dataclass
class RestoreTransaction:
    """仅持有本次恢复的现场快照、写入阶段和运行收尾状态。"""

    payload: RestorePayloadPlan | None = None
    manager: Any = None
    stopped_plugins: list[str] = field(default_factory=list)
    system_snapshot: dict[str, tuple[bool, Any]] = field(default_factory=dict)
    config_snapshot: dict[str, tuple[bool, Any]] = field(default_factory=dict)
    data_snapshot: dict[str, list[tuple[str, Any]]] = field(default_factory=dict)
    file_snapshots: dict[str, Path | None] = field(default_factory=dict)
    rollback_root: Path | None = None
    retain_rollback: bool = False
    modified_scopes: set[str] = field(default_factory=set)
    result: dict[str, Any] = field(default_factory=dict)
