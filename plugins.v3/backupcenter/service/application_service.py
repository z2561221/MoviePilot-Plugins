"""收口用户操作编排、日志和共享锁，控制器只负责传输。"""

from typing import Any

from ..adapter.host import HostAdapter
from ..model.backup import (
    BackupScope,
    ManualBackupSelection,
    RestoreSelection,
    ScopeError,
    normalize_plugin_ids,
)


class BackupApplicationService:
    """统一协调手动、周期、恢复、删除和导出取材期。"""

    def __init__(self, plugin: Any) -> None:
        """绑定实例，使用入口初始化时创建的同一操作锁。"""
        self.plugin = plugin

    @staticmethod
    def _plugin_name_map(plugin_ids: list[str]) -> dict[str, str]:
        """按创建上下文选择读取宿主名称，不另取插件清单。"""
        return HostAdapter.plugin_names(plugin_ids)

    @classmethod
    def _plugin_options(cls, plugin_ids: list[str]) -> list[dict[str, str]]:
        """把名称映射转换为按显示名排序的选项。"""
        return sorted(
            [{"title": name, "value": plugin_id} for plugin_id, name in cls._plugin_name_map(plugin_ids).items()],
            key=lambda item: item["title"].casefold(),
        )

    def overview(self) -> dict[str, Any]:
        """组装只读概览与宿主插件选项，不缓存创建上下文。"""
        backups = self.plugin._backup_service.list_backups()
        installed = self.plugin._backup_service.available_plugin_ids()
        encryption_configured = self.plugin._secret_service.has_password()
        return {
            "enabled": self.plugin.get_state(),
            "backup_root": "插件数据目录/BackupCenter/backups",
            "backup_count": len(backups),
            "backups": backups,
            "database_management": "由 MoviePilot 主程序管理",
            "encryption_configured": encryption_configured,
            "encryption_active": encryption_configured,
            "installed_plugin_ids": installed,
            "plugin_options": self._plugin_options(installed),
            "online_restore": "仅设置、PluginData 与插件标准数据目录",
            "database_restore": "在线恢复前自动创建宿主数据库恢复点；整库恢复使用主程序命令",
        }

    def create_backup(self, payload: Any) -> dict[str, Any]:
        """记录手动备份操作并委托锁内创建流程。"""
        return self.plugin._operation_log_service.execute("manual_backup", self._create_backup, payload)

    def _create_backup(self, payload: Any) -> dict[str, Any]:
        """清洗选择后在锁内形成唯一新鲜上下文和名称。"""
        target = payload.target
        selection = ManualBackupSelection.from_payload(payload.selection.model_dump(), target)
        scope = selection.to_backup_scope()
        if target == "plugin":
            plugin_ids = normalize_plugin_ids(payload.plugin_ids)
            if len(plugin_ids) != 1:
                raise ScopeError("插件备份必须选择一个插件")
        else:
            plugin_ids = None if scope.plugin_settings or scope.plugin_data or scope.plugin_files else []
        with self.plugin._operation_lock:
            return self.plugin._backup_service.create_backup(
                scope, plugin_ids=plugin_ids, password=self.plugin.get_backup_password(),
                plugin_names=self._plugin_name_map, manual_target=target,
            )

    def run_automatic_backup(self) -> dict[str, Any]:
        """记录周期操作，创建与自动保留共用一次锁作用域。"""
        return self.plugin._operation_log_service.execute("automatic_backup", self._run_automatic_backup)

    def _run_automatic_backup(self) -> dict[str, Any]:
        """在操作锁内按保存范围创建周期包并保护新包后清理。"""
        with self.plugin._operation_lock:
            manifest = self.plugin._backup_service.create_backup(
                BackupScope.from_payload(self.plugin._config.get("auto_backup_scope")),
                backup_kind="automatic", password=self.plugin.get_backup_password(),
                plugin_names=self._plugin_name_map,
            )
            deleted = self.plugin._backup_service.prune_automatic_backups(
                self.plugin._config["retention_count"], preserve_backup_ids=[manifest["backup_id"]],
            )
            return {"backup": manifest, "deleted_backup_ids": deleted}

    def verify_backup(self, backup_id: str) -> dict[str, Any]:
        """记录校验操作，并防止校验期间目录被删除。"""
        return self.plugin._operation_log_service.execute("verify_backup", self._verify_backup, backup_id)

    def _verify_backup(self, backup_id: str) -> dict[str, Any]:
        """在共享锁内校验完整外层文件。"""
        with self.plugin._operation_lock:
            return self.plugin._backup_service.verify_backup(backup_id)

    def delete_backup(self, backup_id: str) -> dict[str, Any]:
        """记录删除操作，删除不能穿过备份或导出取材期。"""
        return self.plugin._operation_log_service.execute("delete_backup", self._delete_backup, backup_id)

    def _delete_backup(self, backup_id: str) -> dict[str, Any]:
        """在共享锁内删除包和索引。"""
        with self.plugin._operation_lock:
            return self.plugin._backup_service.delete_backup(backup_id)

    def create_export_archive(self, backup_id: str):
        """锁覆盖校验、清单读取到临时 ZIP 完成，不覆盖响应传输。"""
        with self.plugin._operation_lock:
            return self.plugin._backup_service.create_export_archive(backup_id)

    def read_guide(self, backup_id: str) -> dict[str, str]:
        """在共享锁内读取教程，避免删除造成半份读取。"""
        with self.plugin._operation_lock:
            return self.plugin._backup_service.catalog.read_guide(backup_id)

    def preview_restore(self, backup_id: str) -> dict[str, Any]:
        """在共享锁内取得恢复预检，不创建恢复点或修改现场。"""
        with self.plugin._operation_lock:
            return self.plugin._restore_service.preview(backup_id)

    def restore_logical(self, payload: Any) -> dict[str, Any]:
        """记录选择性恢复，并统一互斥生命周期。"""
        return self.plugin._operation_log_service.execute("restore_logical", self._restore_logical, payload)

    def _restore_logical(self, payload: Any) -> dict[str, Any]:
        """在共享锁内执行已清洗选择的完整恢复事务。"""
        selection = RestoreSelection.from_payload(payload.selection.model_dump())
        with self.plugin._operation_lock:
            return self.plugin._restore_service.restore_logical(
                backup_id=payload.backup_id, selection=selection,
                plugin_ids=payload.plugin_ids, password=payload.password,
            )
