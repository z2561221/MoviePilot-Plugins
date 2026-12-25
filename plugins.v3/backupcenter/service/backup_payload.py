"""收集备份逻辑数据和标准目录，生成包含空目录的一致性负载。"""

import shutil
import zipfile
from pathlib import Path

from ..adapter.host import HostAdapter
from ..adapter.sqlite_snapshot import create_sqlite_snapshot, is_sqlite_database
from ..model.backup import BackupCreationContext, BackupScope, BackupServiceError
from .manifest_service import ManifestService
from .plugin_data import normalize_plugin_data_rows


class BackupPayloadCollector:
    """只消费本次创建上下文，备份配置筛选独立于恢复排除规则。"""

    def __init__(self, host: HostAdapter) -> None:
        """绑定宿主适配器，不另行读取系统配置或安装清单。"""
        self.host = host

    @staticmethod
    def copy_tree(source: Path, destination: Path) -> int:
        """拒绝符号链接，快照 SQLite 并排除日志侧车，保留存在的空目录。"""
        if not source.exists():
            return 0
        if source.is_symlink():
            raise BackupServiceError("不允许备份符号链接目录")
        destination.mkdir(parents=True, exist_ok=True)
        items = list(source.rglob("*"))
        databases: set[Path] = set()
        for item in items:
            if item.is_symlink():
                raise BackupServiceError(f"不允许备份符号链接：{item.name}")
            if item.is_file() and is_sqlite_database(item):
                databases.add(item)
        sidecars = {database.with_name(database.name + suffix)
                    for database in databases for suffix in ("-wal", "-shm", "-journal")}
        count = 0
        for item in items:
            if item in sidecars:
                continue
            target = destination / item.relative_to(source)
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif item.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                if item in databases:
                    create_sqlite_snapshot(item, target)
                else:
                    shutil.copy2(item, target)
                count += 1
        return count

    @staticmethod
    def zip_payload(payload_root: Path, destination: Path) -> None:
        """压缩负载的文件与空目录，不直接发布最终备份。"""
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for source in sorted(payload_root.rglob("*")):
                if source.is_file() or source.is_dir():
                    archive.write(source, source.relative_to(payload_root.parent).as_posix())

    def _collect_plugin_data(self, plugin_ids: list[str], payload_root: Path) -> int:
        """规范化所选实例的数据行并保留显式空数据列表。"""
        data = {}
        for plugin_id in plugin_ids:
            try:
                rows = normalize_plugin_data_rows(self.host.plugin_data(plugin_id), plugin_id)
            except ValueError as error:
                raise BackupServiceError(str(error)) from error
            data[plugin_id] = [{"key": key, "value": value} for key, value in rows]
        ManifestService.write_json(payload_root / "plugin_data.json", data)
        return sum(len(rows) for rows in data.values())

    def collect(self, scope: BackupScope, context: BackupCreationContext, payload_root: Path) -> dict[str, int]:
        """按本次选择收集配置、公开数据和目录，不采用恢复安装清单排除规则。"""
        config, plugin_ids = context.config, context.plugin_ids
        counts = dict.fromkeys(("mp_settings", "plugin_settings", "plugin_data", "plugin_files", "cookies"), 0)
        if scope.mp_settings:
            system_settings = {key: value for key, value in config.items() if not str(key).startswith("plugin.")}
            ManifestService.write_json(payload_root / "system_config.json", system_settings)
            counts["mp_settings"] = len(system_settings)
        if scope.plugin_settings:
            plugin_settings = {}
            for plugin_id in plugin_ids:
                value = self.host.plugin_config(plugin_id, config)
                if value is not None:
                    plugin_settings[plugin_id] = value
            ManifestService.write_json(payload_root / "plugin_configs.json", plugin_settings)
            counts["plugin_settings"] = len(plugin_settings)
        if scope.plugin_data:
            counts["plugin_data"] = self._collect_plugin_data(plugin_ids, payload_root)
        if scope.app_env:
            source = Path(self.host.settings.CONFIG_PATH) / "app.env"
            if source.is_file():
                destination = payload_root / "files" / "app.env"
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        if scope.plugin_files:
            counts["plugin_files"] = sum(self.copy_tree(self.host.data_path(plugin_id), payload_root / "files/plugins" / plugin_id)
                                         for plugin_id in plugin_ids)
        if scope.cookies:
            counts["cookies"] = self.copy_tree(Path(self.host.settings.COOKIE_PATH), payload_root / "files/cookies")
        return counts
