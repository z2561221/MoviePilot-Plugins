"""执行受限的在线选择性恢复，并委托宿主管理数据库恢复点。"""

import re
import shutil
import tempfile
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

from version import APP_VERSION

from ..adapter.host import HostAdapter
from ..model.backup import BackupScope, RestoreSelection, normalize_plugin_ids
from ..model.restore import RestorePayloadPlan, RestoreServiceError, RestoreTransaction
from .backup_service import BackupService
from .manifest_service import ManifestService
from .plugin_data import normalize_plugin_data_rows
from .restore_archive import RestoreArchive
from .restore_directories import RestoreDirectories
from .restore_payload import RestorePayloadReader


class RestoreService(RestoreArchive, RestoreDirectories):
    """将明文或加密负载恢复为受限的在线逻辑数据。"""

    def __init__(self, plugin: Any, backup_service: BackupService) -> None:
        """绑定插件和创建应急备份所需的备份服务。"""
        self.plugin = plugin
        self.backup_service = backup_service
        self.host = HostAdapter(plugin, getattr(backup_service, "settings", None))

    @staticmethod
    def _major_version(value: Any) -> str:
        """提取 MoviePilot 版本中的主版本号。"""
        match = re.search(r"(?:^|v)(\d+)", str(value or ""), re.IGNORECASE)
        return match.group(1) if match else ""

    def _verify_compatibility(self, public_manifest: dict[str, Any]) -> None:
        """阻断跨 MoviePilot 主版本的在线恢复。"""
        source_major = self._major_version(public_manifest.get("source_mp_version"))
        target_major = self._major_version(APP_VERSION)
        if not source_major or not target_major or source_major != target_major:
            raise RestoreServiceError("在线恢复只允许相同 MoviePilot 主版本")

    @staticmethod
    def _read_optional_json(path: Path) -> dict[str, Any]:
        """读取可选 JSON 文件，缺失时返回空对象。"""
        return RestorePayloadReader.read_optional_json(path) or {}

    def _config_payload(
        self, payload_root: Path | RestorePayloadPlan, filename: str
    ) -> dict[str, Any]:
        """旧 Path 调用按需读取；恢复编排使用本次已经解析的配置。"""
        if isinstance(payload_root, RestorePayloadPlan):
            if filename == "system_config.json":
                return payload_root.system_settings or {}
            return payload_root.plugin_configs or {}
        return self._read_optional_json(payload_root / filename)

    def preview(self, backup_id: Any) -> dict[str, Any]:
        """返回不读取负载内容的恢复预检结果。"""
        verification = self.backup_service.verify_backup(backup_id)
        manifest = verification["manifest"]
        source_major = self._major_version(manifest.get("source_mp_version"))
        target_major = self._major_version(APP_VERSION)
        return {
            "manifest": manifest,
            "excluded_plugin_ids": sorted(set(manifest.get("selected_plugin_ids") or []) & self.backup_service.backup_family_ids()),
            "verified_files": verification["verified_files"],
            "online_restore_allowed": source_major == target_major and bool(source_major),
            "database_restore_mode": (
                "legacy_offline"
                if (manifest.get("database") or {}).get("included")
                else "host_managed"
            ),
            "encrypted": bool((manifest.get("encryption") or {}).get("enabled")),
        }

    @staticmethod
    def _resolve_selected_plugin_ids(
        available_ids: Iterable[str], requested_ids: Iterable[Any] | None
    ) -> list[str]:
        """从备份中选择恢复目标插件，并拒绝不存在的 ID。"""
        available = normalize_plugin_ids(available_ids)
        if requested_ids is None:
            return available
        requested = normalize_plugin_ids(requested_ids)
        unknown = sorted(set(requested).difference(available))
        if unknown:
            raise RestoreServiceError(f"备份中不存在插件：{', '.join(unknown)}")
        return requested

    @staticmethod
    def _verify_private_manifest(
        public_manifest: dict[str, Any], private_manifest: dict[str, Any]
    ) -> None:
        """核对公开摘要与明文负载中的恢复边界字段。"""
        comparable_fields = [
            "format_version",
            "backup_id",
            "source_mp_version",
            "scope",
            "selected_plugin_ids",
            "selected_plugins",
            "content_counts",
            "emergency",
            "backup_kind",
            "manual_target",
            "encrypted",
        ]
        if int(private_manifest.get("format_version") or 0) < 3:
            comparable_fields.append("database")
        for field in comparable_fields:
            if private_manifest.get(field) != public_manifest.get(field):
                raise RestoreServiceError("备份公开摘要与负载不匹配")

    def _restore_system_settings(self, payload_root: Path | RestorePayloadPlan) -> int:
        """恢复非插件系统配置，不在线替换 app.env 或插件安装清单。"""
        settings_data = self._config_payload(payload_root, "system_config.json")
        restored = 0
        excluded = {"UserInstalledPlugins"}
        for key, value in settings_data.items():
            if str(key).startswith("plugin.") or str(key) in excluded:
                continue
            self.host.write_system_setting(str(key), value)
            restored += 1
        return restored

    def _system_settings_snapshot(self, payload_root: Path | RestorePayloadPlan) -> dict[str, tuple[bool, Any]]:
        """记录恢复涉及的系统配置原值，供失败时精确回滚。"""
        settings_data = self._config_payload(payload_root, "system_config.json")
        current = self.host.system_settings()
        excluded = {"UserInstalledPlugins"}
        return {
            str(key): (str(key) in current, deepcopy(current.get(key)))
            for key in settings_data
            if not str(key).startswith("plugin.") and str(key) not in excluded
        }

    def _rollback_system_settings(
        self, snapshot: dict[str, tuple[bool, Any]]
    ) -> None:
        """恢复系统配置快照，缺失项优先走宿主删除接口。"""
        for key, (present, value) in snapshot.items():
            if present:
                self.host.write_system_setting(key, value)
                continue
            self.host.delete_system_setting(key)

    def _read_plugin_config(self, plugin_id: str) -> Any:
        """通过稳定插件配置入口读取指定实例配置。"""
        return self.host.plugin_config(plugin_id)

    def _write_plugin_config(self, plugin_id: str, value: Any) -> None:
        """通过稳定插件配置入口写入指定实例配置。"""
        self.host.write_plugin_config(plugin_id, value)

    def _delete_plugin_config(self, plugin_id: str) -> None:
        """删除恢复前不存在的插件配置，优先使用宿主实例管理器。"""
        self.host.delete_plugin_config(plugin_id)

    def _restore_plugin_settings(self, payload_root: Path | RestorePayloadPlan, plugin_ids: Iterable[str]) -> int:
        """恢复指定插件的持久化配置键。"""
        configs = self._config_payload(payload_root, "plugin_configs.json")
        restored = 0
        for plugin_id in plugin_ids:
            if plugin_id not in configs:
                continue
            self._write_plugin_config(plugin_id, configs[plugin_id])
            restored += 1
        return restored

    def _plugin_config_snapshot(
        self, payload_root: Path | RestorePayloadPlan, plugin_ids: Iterable[str]
    ) -> dict[str, tuple[bool, Any]]:
        """记录备份中目标插件配置的原值和存在性。"""
        configs = self._config_payload(payload_root, "plugin_configs.json")
        snapshot: dict[str, tuple[bool, Any]] = {}
        for plugin_id in plugin_ids:
            if plugin_id not in configs:
                continue
            current = self._read_plugin_config(plugin_id)
            snapshot[plugin_id] = (current is not None, deepcopy(current))
        return snapshot

    def _rollback_plugin_configs(
        self, snapshot: dict[str, tuple[bool, Any]]
    ) -> None:
        """恢复插件配置快照，包含恢复前不存在的键。"""
        for plugin_id, (present, value) in snapshot.items():
            if present:
                self._write_plugin_config(plugin_id, value)
            else:
                self._delete_plugin_config(plugin_id)

    def _validated_plugin_data_rows(
        self, payload_root: Path | RestorePayloadPlan, plugin_ids: Iterable[str]
    ) -> tuple[list[str], list[tuple[str, str, Any]]]:
        """在修改宿主数据前验证并展开全部 PluginData 行。"""
        if isinstance(payload_root, RestorePayloadPlan):
            selected = set(plugin_ids)
            return (
                [plugin_id for plugin_id in payload_root.data_plugin_ids if plugin_id in selected],
                [row for row in payload_root.data_rows if row[0] in selected],
            )
        return RestorePayloadReader.validate_plugin_data(
            self._read_optional_json(payload_root / "plugin_data.json"), plugin_ids
        )

    def _read_plugin_data_rows(self, plugin_id: str) -> list[tuple[str, Any]]:
        """通过宿主公开插件接口读取一个插件的全部数据。"""
        try:
            return normalize_plugin_data_rows(
                self.host.plugin_data(plugin_id), plugin_id
            )
        except ValueError as error:
            raise RestoreServiceError(str(error)) from error

    def _clear_plugin_data(self, plugin_ids: Iterable[str]) -> None:
        """通过宿主公开插件接口删除目标插件的全部数据键。"""
        for plugin_id in plugin_ids:
            for key, _ in self._read_plugin_data_rows(plugin_id):
                self.host.delete_plugin_data(plugin_id, key)

    def _write_plugin_data(self, rows: Iterable[tuple[str, str, Any]]) -> None:
        """通过宿主公开插件接口逐项写入已经验证的数据。"""
        for plugin_id, key, value in rows:
            self.host.write_plugin_data(plugin_id, key, value)

    def _restore_plugin_data(self, payload_root: Path | RestorePayloadPlan, plugin_ids: Iterable[str]) -> int:
        """替换目标插件数据，失败时使用写入前快照补偿回滚。"""
        included_ids, rows = self._validated_plugin_data_rows(payload_root, plugin_ids)
        existing = payload_root.data_snapshot if isinstance(payload_root, RestorePayloadPlan) else None
        snapshots = (
            {plugin_id: existing[plugin_id] for plugin_id in included_ids}
            if existing is not None else {
                plugin_id: self._read_plugin_data_rows(plugin_id) for plugin_id in included_ids
            }
        )
        try:
            self._clear_plugin_data(included_ids)
            self._write_plugin_data(rows)
        # 任意宿主写入异常都必须进入补偿回滚。
        except Exception as error:  # pylint: disable=broad-exception-caught
            try:
                self._clear_plugin_data(included_ids)
                rollback_rows = (
                    (plugin_id, key, value)
                    for plugin_id in included_ids
                    for key, value in snapshots[plugin_id]
                )
                self._write_plugin_data(rollback_rows)
            except Exception as rollback_error:
                raise RestoreServiceError(
                    "插件数据恢复失败且自动回滚失败，请使用应急备份回退"
                ) from rollback_error
            raise RestoreServiceError("插件数据恢复失败，已自动回滚") from error
        return len(rows)

    def _plugin_data_snapshot(
        self, plugin_ids: Iterable[str]
    ) -> dict[str, list[tuple[str, Any]]]:
        """记录目标插件的 PluginData 快照，供跨范围失败回滚。"""
        if not callable(getattr(self.plugin, "get_data", None)):
            # 旧宿主测试桩或仅提供数据库恢复点的适配器没有公开数据入口；
            # 生产 V3 基类始终具备该方法。
            return {}
        return {
            plugin_id: self._read_plugin_data_rows(plugin_id)
            for plugin_id in plugin_ids
        }

    def _rollback_plugin_data_snapshot(
        self, snapshot: dict[str, list[tuple[str, Any]]]
    ) -> None:
        """恢复全部目标插件的 PluginData 快照。"""
        plugin_ids = list(snapshot)
        self._clear_plugin_data(plugin_ids)
        self._write_plugin_data(
            (plugin_id, key, value)
            for plugin_id, rows in snapshot.items()
            for key, value in rows
        )

    @staticmethod
    def _stop_target_plugins(plugin_ids: Iterable[str]) -> tuple[Any, list[str]]:
        """停止当前运行中的目标插件，并返回管理器与实际停止列表。"""
        manager = HostAdapter.manager()
        stopped: list[str] = []
        for plugin_id in plugin_ids:
            if not HostAdapter.is_running(manager, plugin_id):
                continue
            try:
                HostAdapter.stop(manager, plugin_id)
            except Exception as error:
                _, reload_failed = RestoreService._reload_target_plugins(manager, stopped)
                suffix = f"；且插件重载失败：{'、'.join(reload_failed)}" if reload_failed else ""
                raise RestoreServiceError(f"无法停止目标插件：{plugin_id}{suffix}") from error
            if HostAdapter.is_running(manager, plugin_id):
                _, reload_failed = RestoreService._reload_target_plugins(manager, stopped)
                suffix = f"；且插件重载失败：{'、'.join(reload_failed)}" if reload_failed else ""
                raise RestoreServiceError(f"无法停止目标插件：{plugin_id}{suffix}")
            stopped.append(plugin_id)
        return manager, stopped

    @staticmethod
    def _reload_target_plugins(
        manager: Any, plugin_ids: Iterable[str]
    ) -> tuple[list[str], list[str]]:
        """重新加载恢复前处于运行态的插件，并分别返回成功与失败列表。"""
        reloaded: list[str] = []
        failed: list[str] = []
        for plugin_id in plugin_ids:
            try:
                status = HostAdapter.reload(manager, plugin_id)
                if status is not None and getattr(status, "value", status) != "active":
                    failed.append(plugin_id)
                    continue
                if not HostAdapter.is_running(manager, plugin_id):
                    failed.append(plugin_id)
                    continue
                HostAdapter.refresh_registrations(plugin_id)
            except Exception:
                failed.append(plugin_id)
                continue
            reloaded.append(plugin_id)
        return reloaded, failed

    def _rollback_restore_state(
        self,
        *,
        system_snapshot: dict[str, tuple[bool, Any]],
        config_snapshot: dict[str, tuple[bool, Any]],
        data_snapshot: dict[str, list[tuple[str, Any]]],
        file_snapshots: dict[str, Path | None],
    ) -> list[str]:
        """按范围恢复写入前快照，并返回无法回滚的范围。"""
        failures: list[str] = []
        for label, callback, value in (
            ("插件目录", self._rollback_plugin_files, file_snapshots),
            ("PluginData", self._rollback_plugin_data_snapshot, data_snapshot),
            ("插件配置", self._rollback_plugin_configs, config_snapshot),
            ("系统配置", self._rollback_system_settings, system_snapshot),
        ):
            if not value:
                continue
            try:
                callback(value)
            except Exception:
                failures.append(label)
        return failures

    @staticmethod
    def _create_host_database_backup() -> str:
        """请求宿主创建数据库恢复点，只返回不含路径的制品名。"""
        return HostAdapter.create_database_backup()

    def _check_restore_request(self, backup_id: Any, selection: RestoreSelection, plugin_ids: Iterable[Any] | None):
        """核对版本、所选范围与实例家族，在任何恢复点和写入前拒绝越界。"""
        normalized_backup_id = ManifestService.validate_backup_id(backup_id)
        public_manifest = self.backup_service.read_public_manifest(normalized_backup_id)
        self._verify_compatibility(public_manifest)
        scope = public_manifest.get("scope") or {}
        requested_scope = selection.to_dict()
        unavailable = [
            key for key, enabled in requested_scope.items()
            if enabled and not bool(scope.get(key))
        ]
        if unavailable:
            raise RestoreServiceError("所选内容不在这份备份中")
        selected_plugin_ids = self._resolve_selected_plugin_ids(
            public_manifest.get("selected_plugin_ids") or [], plugin_ids
        )
        if set(selected_plugin_ids) & self.backup_service.backup_family_ids():
            raise RestoreServiceError("不允许在线恢复备份中心本体或同源分身；请选择其他插件")
        if (
            selection.plugin_settings
            or selection.plugin_data
            or selection.plugin_files
        ) and not selected_plugin_ids:
            raise RestoreServiceError("至少选择一个需要恢复的插件")
        return normalized_backup_id, public_manifest, selected_plugin_ids

    def _prepare_restore_transaction(self, state: RestoreTransaction, selection: RestoreSelection, plugin_ids: list[str]) -> None:
        """先检查回滚能力，再建立恢复点并在目标停止后取得现场快照。"""
        if selection.mp_settings:
            state.system_snapshot = self._system_settings_snapshot(state.payload)
            if any(not present for present, _ in state.system_snapshot.values()):
                self.host.require_system_setting_deletion()
        host_backup = self._create_host_database_backup()
        plugin_selection = plugin_ids if selection.plugin_settings or selection.plugin_data or selection.plugin_files else []
        state.manager, state.stopped_plugins = self._stop_target_plugins(plugin_selection)
        if selection.mp_settings:
            # 创建恢复点和停止插件可能耗时；补偿必须使用写入前的新鲜现场。
            state.system_snapshot = self._system_settings_snapshot(state.payload)
            if any(not present for present, _ in state.system_snapshot.values()):
                self.host.require_system_setting_deletion()
        if selection.plugin_settings:
            state.config_snapshot = self._plugin_config_snapshot(state.payload, plugin_ids)
        if selection.plugin_data:
            state.data_snapshot = self._plugin_data_snapshot(plugin_ids)
            state.payload = replace(state.payload, data_snapshot=state.data_snapshot)
        if selection.plugin_files:
            state.rollback_root = Path(tempfile.mkdtemp(prefix=".restore-rollback-", dir=self.backup_service.get_backup_root()))
            state.file_snapshots = self._snapshot_plugin_files(plugin_ids, state.rollback_root)
        emergency_scope = BackupScope(
            mp_settings=selection.mp_settings,
            plugin_settings=selection.plugin_settings,
            plugin_data=selection.plugin_data,
            plugin_files=selection.plugin_files,
            app_env=False,
            cookies=False,
        )
        try:
            emergency = self.backup_service.create_backup(
                emergency_scope, plugin_ids, emergency=True, backup_kind="emergency",
                password=self.plugin.get_backup_password(),
            )
        except Exception as error:
            raise RestoreServiceError("创建恢复前应急备份失败") from error
        state.result = {
            "emergency_backup_id": emergency["backup_id"], "selection": selection.to_dict(),
            "restored": {"mp_settings": 0, "plugin_settings": 0, "plugin_data": 0, "plugin_files": []},
            "reload_required": [], "reloaded": [], "host_database_backup_name": host_backup,
        }

    def _apply_restore_plan(self, state: RestoreTransaction, selection: RestoreSelection, plugin_ids: list[str]) -> None:
        """逐范围标记写入并及时释放已消费配置，目录阶段只保留现场快照。"""
        payload_plan = state.payload
        state.payload = None
        payload_root = payload_plan.root
        restored = state.result["restored"]
        if selection.mp_settings:
            state.modified_scopes.add("system")
            restored["mp_settings"] = self._restore_system_settings(payload_plan)
            payload_plan = replace(payload_plan, system_settings=None)
        if selection.plugin_settings:
            state.modified_scopes.add("config")
            restored["plugin_settings"] = self._restore_plugin_settings(payload_plan, plugin_ids)
            payload_plan = replace(payload_plan, plugin_configs=None)
        if selection.plugin_data:
            state.modified_scopes.add("data")
            restored["plugin_data"] = self._restore_plugin_data(payload_plan, plugin_ids)
        del payload_plan
        if selection.plugin_files:
            state.modified_scopes.add("files")
            restored["plugin_files"] = self._restore_plugin_files(payload_root, plugin_ids)

    def _compensate_restore_failure(self, state: RestoreTransaction, error: Exception) -> RestoreServiceError:
        """仅补偿已开始写入的范围并重载已停止目标，保留已知与未知错误语义。"""
        failures = self._rollback_restore_state(
            system_snapshot=state.system_snapshot if "system" in state.modified_scopes else {},
            config_snapshot=state.config_snapshot if "config" in state.modified_scopes else {},
            data_snapshot=state.data_snapshot if "data" in state.modified_scopes else {},
            file_snapshots=state.file_snapshots if "files" in state.modified_scopes else {},
        )
        state.retain_rollback = bool(failures)
        if state.manager is not None and state.stopped_plugins:
            _, reload_failed = self._reload_target_plugins(state.manager, state.stopped_plugins)
            failures.extend(reload_failed)
        recovery = ""
        if state.result.get("emergency_backup_id"):
            recovery = f"；应急备份：{state.result['emergency_backup_id']}"
        if state.retain_rollback and state.rollback_root is not None:
            recovery += f"；已保留回滚快照：{state.rollback_root.name}"
        message = str(error) if isinstance(error, RestoreServiceError) else "选择性恢复失败"
        if failures:
            message += f"；恢复回滚失败：{'、'.join(failures)}；请使用应急备份回退"
        if isinstance(error, RestoreServiceError) and not failures and not recovery:
            return error
        return RestoreServiceError(message + recovery)

    def restore_logical(self, backup_id: Any, selection: RestoreSelection, plugin_ids: Iterable[Any] | None, password: Any = None) -> dict[str, Any]:
        """执行门禁、负载规划、恢复点准备、写入与补偿的完整在线事务。"""
        normalized_id, manifest, selected_ids = self._check_restore_request(backup_id, selection, plugin_ids)
        state = RestoreTransaction()
        try:
            with self._payload_directory(normalized_id, manifest, password=password) as payload_root:
                self._verify_private_manifest(manifest, ManifestService.read_json(payload_root / "manifest.json"))
                state.payload = RestorePayloadReader.load(payload_root, selection, selected_ids)
                self._prepare_restore_transaction(state, selection, selected_ids)
                self._apply_restore_plan(state, selection, selected_ids)
        except Exception as error:
            state.retain_rollback = True
            failure = self._compensate_restore_failure(state, error)
            if failure is error:
                raise
            raise failure from error
        finally:
            state.payload = None
            if state.rollback_root is not None and not state.retain_rollback:
                shutil.rmtree(state.rollback_root, ignore_errors=True)
        if state.manager is not None and state.stopped_plugins:
            reloaded, failed = self._reload_target_plugins(state.manager, state.stopped_plugins)
            state.result["reloaded"] = sorted(reloaded)
            state.result["reload_required"] = sorted(failed)
        return state.result
