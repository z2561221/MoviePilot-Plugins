"""创建 MoviePilot 逻辑备份包。"""

import re
import shutil
import tempfile
import uuid
import zipfile
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from app.schemas.types import SystemConfigKey
from app.sdk.config import settings
from version import APP_VERSION

from ..adapter.host import HostAdapter
from ..model.backup import (
    BackupCreationContext,
    BackupScope,
    BackupServiceError,
    ScopeError,
    normalize_plugin_ids,
)
from .backup_catalog import BackupCatalog
from .backup_payload import BackupPayloadCollector
from .crypto_service import CryptoService
from .manifest_service import ManifestService
from .offline_guide_service import OfflineGuideService


class BackupService:
    """从宿主配置、插件数据和标准目录构造可选加密备份包。"""

    _format_version = 3
    _backup_kind_labels: ClassVar[dict[str, str]] = {
        "manual": "手动备份",
        "automatic": "自动备份",
        "emergency": "恢复前应急备份",
    }

    def __init__(self, plugin: Any, settings_obj: Any = None) -> None:
        """绑定运行中的插件与可注入的宿主配置。"""
        self.plugin = plugin
        self.settings = settings_obj or settings
        self.host = HostAdapter(plugin, self.settings)
        self.catalog = BackupCatalog(plugin, self._normalize_public_manifest)
        self.payload_collector = BackupPayloadCollector(self.host)

    def get_backup_root(self) -> Path:
        """返回备份中心自有数据目录中的备份根目录。"""
        return self.catalog.root()

    def get_backup_path(self, backup_id: Any) -> Path:
        """返回经过安全校验的备份目录。"""
        return self.catalog.path(backup_id)

    @staticmethod
    def _plugin_instances() -> dict:
        """读取宿主实例目录；旧宿主无入口时兼容，读取异常时停止备份。"""
        return HostAdapter.plugin_instances()

    def backup_family_ids(self, instances: dict | None = None) -> set[str]:
        """按真实来源排除备份中心整个实例家族，不按名称前缀猜测。"""
        instances = self._plugin_instances() if instances is None else instances
        source = str(getattr(self.plugin, "plugin_source_id", "") or "BackupCenter")
        family = {"BackupCenter", source, str(self.plugin.__class__.__name__)}
        for instance_id, instance in instances.items():
            owner = instance.get("source_plugin_id") if isinstance(instance, dict) else getattr(instance, "source_plugin_id", None)
            if not isinstance(owner, str) or not owner:
                raise BackupServiceError("插件实例来源不明确，无法安全选择备份范围")
            if owner in {"BackupCenter", source}:
                family.add(instance_id)
        return family

    def _installed_plugin_ids(self, config: dict[str, Any]) -> list[str]:
        """读取物理插件及分身，排除备份中心本体与全部同源分身。"""
        raw = config.get(SystemConfigKey.UserInstalledPlugins.value, [])
        installed = normalize_plugin_ids(raw) if isinstance(raw, list) else []
        instances = self._plugin_instances()
        family = self.backup_family_ids(instances)
        return [plugin_id for plugin_id in dict.fromkeys([*installed, *instances]) if plugin_id not in family]

    def _plugin_data_path(self, plugin_id: str) -> Path:
        """返回按运行实例隔离的插件数据目录，兼容旧宿主回退路径。"""
        return self.host.data_path(plugin_id)

    def _plugin_config(self, plugin_id: str, config: dict[str, Any]) -> Any:
        """通过宿主插件配置入口读取指定实例配置，旧宿主回退系统配置快照。"""
        return self.host.plugin_config(plugin_id, config)

    def available_plugin_ids(self) -> list[str]:
        """返回当前允许纳入逻辑备份的已安装插件 ID。"""
        installed = self.host.system_setting(SystemConfigKey.UserInstalledPlugins)
        return self._installed_plugin_ids({SystemConfigKey.UserInstalledPlugins.value: installed})

    def _creation_context(
        self,
        plugin_ids: Iterable[Any] | None,
        plugin_names: Mapping[str, str] | Callable[[list[str]], Mapping[str, str]] | None,
    ) -> BackupCreationContext:
        """在调用者的操作锁内读取一次新鲜现场，随后仅供本次负载使用。"""
        config = self.host.system_settings()
        selected_ids = self._select_plugin_ids(self._installed_plugin_ids(config), plugin_ids)
        names = plugin_names(selected_ids) if callable(plugin_names) else plugin_names
        return BackupCreationContext(config, selected_ids, dict(names or {}))

    @staticmethod
    def _select_plugin_ids(
        installed_ids: Iterable[str], requested_ids: Iterable[Any] | None
    ) -> list[str]:
        """选择需要包含的已安装插件，并拒绝未知插件。"""
        installed = list(installed_ids)
        if requested_ids is None:
            return installed
        requested = normalize_plugin_ids(requested_ids)
        unknown = sorted(set(requested).difference(installed))
        if unknown:
            raise BackupServiceError(f"请求了未安装的插件：{', '.join(unknown)}")
        return requested

    @staticmethod
    def _write_payload_json(path: Path, value: Any) -> None:
        """写入备份负载内的结构化 JSON 数据。"""
        ManifestService.write_json(path, value)

    @staticmethod
    def _copy_tree(source: Path, destination: Path) -> int:
        """复制普通文件目录并拒绝符号链接，返回复制文件数量。"""
        return BackupPayloadCollector.copy_tree(source, destination)

    @staticmethod
    def _zip_payload(payload_root: Path, destination: Path) -> None:
        """将已准备的负载目录压缩为临时 ZIP，不暴露到最终备份包。"""
        BackupPayloadCollector.zip_payload(payload_root, destination)

    def _append_index(self, public_manifest: dict[str, Any]) -> None:
        """将不含秘密的备份摘要保存到备份中心自身数据中。"""
        self.catalog.append_index(public_manifest)

    @classmethod
    def _normalize_display_name(
        cls,
        value: Any,
        backup_kind: str,
        created_at: datetime,
        scope: BackupScope | None = None,
        selected_plugin_ids: Iterable[str] | None = None,
        plugin_names: Mapping[str, str] | None = None,
        manual_target: str = "plugin",
    ) -> str:
        """清洗可读名称，留空时按备份类型、内容和本地时间生成。"""
        normalized = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", str(value or ""))
        normalized = re.sub(r"\s+", " ", normalized).strip(" .")[:60].strip(" .")
        if normalized:
            return normalized
        local_time = created_at.astimezone().strftime("%Y%m%d-%H%M%S")
        if backup_kind != "manual":
            return f"{cls._backup_kind_labels[backup_kind]}-{local_time}"
        selected_ids = list(selected_plugin_ids or [])
        if manual_target == "moviepilot":
            subject_name = "MoviePilot"
        else:
            plugin_id = selected_ids[0] if selected_ids else "未命名插件"
            subject_name = str((plugin_names or {}).get(plugin_id) or plugin_id).strip()
        has_configuration = bool(
            scope
            and (
                scope.mp_settings
                or scope.plugin_settings
                or scope.app_env
                or scope.cookies
            )
        )
        has_data = bool(scope and (scope.plugin_data or scope.plugin_files))
        if has_configuration and has_data:
            content_label = "配置和数据"
        elif has_configuration:
            content_label = "配置"
        else:
            content_label = "数据"
        return f"{subject_name}-{content_label}-{local_time}"

    @classmethod
    def _normalize_public_manifest(
        cls,
        manifest: dict[str, Any],
    ) -> dict[str, Any]:
        """为旧公开清单补齐只影响展示的兼容字段。"""
        normalized = dict(manifest or {})
        backup_kind = str(normalized.get("backup_kind") or "manual")
        if backup_kind not in cls._backup_kind_labels:
            backup_kind = "manual"
        try:
            created_at = datetime.fromisoformat(
                str(normalized.get("created_at") or "")
            )
        except ValueError:
            created_at = datetime.now(timezone.utc)
        try:
            scope = BackupScope.from_payload(normalized.get("scope"))
        except ScopeError:
            scope = None
        selected_plugin_ids = normalize_plugin_ids(
            normalized.get("selected_plugin_ids")
        )
        selected_plugins = normalized.get("selected_plugins") or []
        plugin_names = {
            str(item.get("id")): str(item.get("name") or item.get("id"))
            for item in selected_plugins
            if isinstance(item, dict) and item.get("id")
        }
        manual_target = str(
            normalized.get("manual_target")
            or ("plugin" if selected_plugin_ids else "moviepilot")
        )
        normalized["display_name"] = cls._normalize_display_name(
            normalized.get("display_name"),
            backup_kind,
            created_at,
            scope=scope,
            selected_plugin_ids=selected_plugin_ids,
            plugin_names=plugin_names,
            manual_target=manual_target,
        )
        return normalized

    def _prepare_creation(
        self,
        scope: BackupScope,
        plugin_ids: Iterable[Any] | None,
        emergency: bool,
        backup_kind: str,
        password: Any,
        display_name: Any,
        plugin_names: Mapping[str, str] | Callable[[list[str]], Mapping[str, str]] | None,
        manual_target: str,
    ):
        """验证选择、读取一次创建上下文并形成公私清单的共同字段。"""
        if backup_kind not in {"manual", "automatic", "emergency"}:
            raise BackupServiceError("备份类型无效")
        if scope.database:
            raise BackupServiceError("完整数据库备份由 MoviePilot 主程序管理")
        if emergency:
            backup_kind = "emergency"
        context = self._creation_context(plugin_ids, plugin_names)
        selected_ids = context.plugin_ids
        names = context.plugin_names
        normalized_manual_target = str(manual_target or "").strip().lower()
        if normalized_manual_target not in {"moviepilot", "plugin"}:
            raise BackupServiceError("手动备份对象无效")
        if (
            backup_kind == "manual"
            and normalized_manual_target == "plugin"
            and len(selected_ids) != 1
        ):
            raise BackupServiceError("插件备份必须选择一个插件")
        created_at = datetime.now(timezone.utc)
        normalized_display_name = self._normalize_display_name(
            display_name,
            backup_kind,
            created_at,
            scope=scope,
            selected_plugin_ids=selected_ids,
            plugin_names=names,
            manual_target=normalized_manual_target,
        )
        selected_plugins = [
            {
                "id": plugin_id,
                "name": str(names.get(plugin_id) or plugin_id),
            }
            for plugin_id in selected_ids
        ]
        backup_id = f"backup-{created_at.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        normalized_password = CryptoService.validate_password(password)
        manifest = {
            "format_version": self._format_version,
            "backup_id": backup_id,
            "display_name": normalized_display_name,
            "created_at": created_at.isoformat(),
            "source_mp_version": APP_VERSION,
            "scope": scope.to_dict(),
            "selected_plugin_ids": selected_ids,
            "selected_plugins": selected_plugins,
            "emergency": bool(emergency),
            "backup_kind": backup_kind,
            "manual_target": normalized_manual_target if backup_kind == "manual" else None,
            "encrypted": bool(normalized_password),
            "encryption": {"enabled": bool(normalized_password)},
        }
        return context, manifest, normalized_password

    def _package_payload(self, payload_root: Path, backup_path: Path, manifest: dict, password: str):
        """写入私有清单和教程，将临时 ZIP 明文或加密发布到包内。"""
        self._write_payload_json(payload_root / "manifest.json", manifest)
        guide = OfflineGuideService.build_guide(manifest)
        checklist = OfflineGuideService.build_checklist(manifest)
        docs_root = payload_root / "docs"
        docs_root.mkdir(parents=True, exist_ok=True)
        (docs_root / "RECOVERY-GUIDE.md").write_text(guide, encoding="utf-8")
        (docs_root / "RECOVERY-CHECKLIST.txt").write_text(checklist, encoding="utf-8")
        temporary_zip = payload_root.parent / "payload.zip"
        self._zip_payload(payload_root, temporary_zip)
        if password:
            encryption = CryptoService.encrypt_file(temporary_zip, backup_path / "payload.enc", password)
            payload_name = "payload.enc"
        else:
            shutil.copy2(temporary_zip, backup_path / "payload.zip")
            encryption, payload_name = {"enabled": False, "format": "none"}, "payload.zip"
        return encryption, payload_name, guide, checklist

    def _publish_backup(self, backup_path: Path, manifest: dict, payload_name: str, guide: str, checklist: str) -> None:
        """写入公开清单、离线工具、校验和与稳定索引，完成最终发布。"""
        ManifestService.write_json(backup_path / "manifest.public.json", manifest)
        (backup_path / "RECOVERY-GUIDE.md").write_text(guide, encoding="utf-8")
        (backup_path / "RECOVERY-CHECKLIST.txt").write_text(checklist, encoding="utf-8")
        copied_tools = OfflineGuideService.copy_tools(backup_path / "tools")
        checksum_paths = [Path(payload_name), Path("manifest.public.json"), Path("RECOVERY-GUIDE.md"), Path("RECOVERY-CHECKLIST.txt")]
        ManifestService.write_checksums(backup_path, checksum_paths + [tool.relative_to(backup_path) for tool in copied_tools])
        self._append_index(manifest)

    def create_backup(
        self, scope: BackupScope, plugin_ids: Iterable[Any] | None = None,
        emergency: bool = False, backup_kind: str = "manual", password: Any = None,
        display_name: Any = None,
        plugin_names: Mapping[str, str] | Callable[[list[str]], Mapping[str, str]] | None = None,
        manual_target: str = "plugin",
    ) -> dict[str, Any]:
        """按准备、负载收集和封装发布三阶段创建备份，失败清除未完成包。"""
        context, manifest, normalized_password = self._prepare_creation(
            scope, plugin_ids, emergency, backup_kind, password, display_name, plugin_names, manual_target,
        )
        backup_root = self.get_backup_root()
        backup_path = backup_root / manifest["backup_id"]
        if backup_path.exists():
            raise BackupServiceError("备份目录已存在")
        backup_path.mkdir(parents=True)
        try:
            with tempfile.TemporaryDirectory(prefix=".payload-", dir=backup_root) as temporary:
                payload_root = Path(temporary) / "payload"
                payload_root.mkdir()
                manifest["content_counts"] = self.payload_collector.collect(scope, context, payload_root)
                encryption, payload_name, guide, checklist = self._package_payload(payload_root, backup_path, manifest, normalized_password)
            manifest["encryption"] = encryption
            self._publish_backup(backup_path, manifest, payload_name, guide, checklist)
            return manifest
        except Exception:
            shutil.rmtree(backup_path, ignore_errors=True)
            raise

    def list_backups(self) -> list[dict[str, Any]]:
        """读取本地备份目录中的公开摘要。"""
        return self.catalog.list_backups()

    def prune_automatic_backups(
        self, retention_count: int, preserve_backup_ids: Iterable[Any] | None = None
    ) -> list[str]:
        """按数量删除最旧的自动备份，并保留应急和手动备份。"""
        return self.catalog.prune_automatic(retention_count, preserve_backup_ids)

    def delete_backup(self, backup_id: Any) -> dict[str, Any]:
        """删除指定备份并从本地索引移除。"""
        return self.catalog.delete(backup_id)

    def read_public_manifest(self, backup_id: Any) -> dict[str, Any]:
        """读取指定备份的公开 manifest。"""
        return self.catalog.read_manifest(backup_id)

    def verify_backup(self, backup_id: Any) -> dict[str, Any]:
        """校验备份外层文件并返回公开摘要。"""
        backup_path = self.get_backup_path(backup_id)
        verified_files = ManifestService.verify_checksums(backup_path)
        manifest = self._normalize_public_manifest(
            ManifestService.read_json(backup_path / "manifest.public.json")
        )
        return {"manifest": manifest, "verified_files": verified_files}

    def create_export_archive(self, backup_id: Any) -> tuple[Path, str]:
        """将完整备份目录打包为临时 ZIP，并返回路径和下载文件名。"""
        backup_path = self.get_backup_path(backup_id)
        ManifestService.verify_checksums(backup_path)
        manifest = ManifestService.read_json(backup_path / "manifest.public.json")
        try:
            created_at = datetime.fromisoformat(str(manifest.get("created_at") or ""))
        except ValueError:
            created_at = datetime.now(timezone.utc)
        backup_kind = str(manifest.get("backup_kind") or "manual")
        if backup_kind not in self._backup_kind_labels:
            backup_kind = "manual"
        display_name = self._normalize_display_name(
            manifest.get("display_name"), backup_kind, created_at
        )
        archive_root = display_name
        with tempfile.NamedTemporaryFile(
            prefix=".backupcenter-export-", suffix=".zip",
            dir=self.get_backup_root(), delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with zipfile.ZipFile(
                temporary_path,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            ) as archive:
                for source in sorted(backup_path.rglob("*")):
                    if source.is_file():
                        relative = source.relative_to(backup_path).as_posix()
                        archive.write(source, f"{archive_root}/{relative}")
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
        return temporary_path, f"{display_name}.zip"
