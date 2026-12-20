"""备份中心核心服务的隔离行为测试。"""

import copy
import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
import weakref
import zipfile
from contextlib import contextmanager
from pathlib import Path
from threading import Event, RLock, Thread, current_thread
from types import ModuleType, SimpleNamespace

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[2] / "plugins.v3" / "backupcenter"
PACKAGE_NAME = "backupcenter_under_test"


def _package(name: str, path: Path) -> ModuleType:
    """创建可加载相对导入模块的测试包。"""
    module = ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module
    return module


def _load(name: str, path: Path):
    """从指定路径加载测试模块。"""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class _SystemConfigKeyValue:
    """提供宿主 SystemConfigKey 的最小 value 契约。"""

    value = "UserInstalledPlugins"


class _SystemConfigKey:
    """提供备份服务导入所需的系统键枚举桩。"""

    UserInstalledPlugins = _SystemConfigKeyValue()


app_module = _package("app", PLUGIN_DIR)
_package("app.application", PLUGIN_DIR)
_package("app.application.plugin", PLUGIN_DIR)
management_module = ModuleType("app.application.plugin.management")
management_module.refresh_plugin_registrations = lambda _plugin_id: None
sys.modules["app.application.plugin.management"] = management_module
app_core_module = _package("app.core", PLUGIN_DIR)
app_core_config_module = ModuleType("app.core.config")
app_core_config_module.settings = SimpleNamespace(SECRET_KEY="backupcenter-test-secret")
sys.modules["app.core.config"] = app_core_config_module
app_core_module.config = app_core_config_module
app_log_module = ModuleType("app.log")
app_log_module.logger = SimpleNamespace(
    info=lambda *_args, **_kwargs: None,
    warning=lambda *_args, **_kwargs: None,
    error=lambda *_args, **_kwargs: None,
)
sys.modules["app.log"] = app_log_module
app_sdk_module = _package("app.sdk", PLUGIN_DIR)
app_sdk_config_module = ModuleType("app.sdk.config")
app_sdk_config_module.settings = app_core_config_module.settings
sys.modules["app.sdk.config"] = app_sdk_config_module
app_sdk_logging_module = ModuleType("app.sdk.logging")
app_sdk_logging_module.logger = app_log_module.logger
sys.modules["app.sdk.logging"] = app_sdk_logging_module
app_sdk_plugin_module = ModuleType("app.sdk.plugin")
app_sdk_plugin_manager_module = ModuleType("app.sdk.plugin.manager")
app_sdk_plugin_manager_module.PluginManager = SimpleNamespace
app_sdk_plugin_module.manager = app_sdk_plugin_manager_module
sys.modules["app.sdk.plugin"] = app_sdk_plugin_module
sys.modules["app.sdk.plugin.manager"] = app_sdk_plugin_manager_module
app_sdk_database_module = ModuleType("app.sdk.database")
app_sdk_database_module.create_backup = lambda: SimpleNamespace(
    name="db-backup-test.sqlite"
)
sys.modules["app.sdk.database"] = app_sdk_database_module
app_sdk_module.config = app_sdk_config_module
app_sdk_module.logging = app_sdk_logging_module
app_sdk_module.plugin = app_sdk_plugin_module
app_sdk_module.database = app_sdk_database_module
app_schemas_module = _package("app.schemas", PLUGIN_DIR)
app_schemas_types_module = ModuleType("app.schemas.types")
app_schemas_types_module.SystemConfigKey = _SystemConfigKey
sys.modules["app.schemas.types"] = app_schemas_types_module
app_schemas_module.types = app_schemas_types_module
app_module.core = app_core_module
app_module.sdk = app_sdk_module
app_module.schemas = app_schemas_module
apscheduler_module = _package("apscheduler", PLUGIN_DIR)
apscheduler_triggers_module = _package("apscheduler.triggers", PLUGIN_DIR)
apscheduler_cron_module = ModuleType("apscheduler.triggers.cron")


class _CronTrigger:
    """记录调度服务提交给 APScheduler 的 Cron 表达式。"""

    calls = []

    @classmethod
    def from_crontab(cls, expression):
        """记录并返回 Cron 表达式。"""
        cls.calls.append(expression)
        return expression


apscheduler_cron_module.CronTrigger = _CronTrigger
sys.modules["apscheduler.triggers.cron"] = apscheduler_cron_module
apscheduler_triggers_module.cron = apscheduler_cron_module
apscheduler_module.triggers = apscheduler_triggers_module

version_module = ModuleType("version")
version_module.APP_VERSION = "v3.0.0"
sys.modules["version"] = version_module

_package(PACKAGE_NAME, PLUGIN_DIR)
_package(f"{PACKAGE_NAME}.model", PLUGIN_DIR / "model")
_package(f"{PACKAGE_NAME}.service", PLUGIN_DIR / "service")
backup_model = _load(
    f"{PACKAGE_NAME}.model.backup", PLUGIN_DIR / "model" / "backup.py"
)
crypto_module = _load(
    f"{PACKAGE_NAME}.service.crypto_service",
    PLUGIN_DIR / "service" / "crypto_service.py",
)
secret_module = _load(
    f"{PACKAGE_NAME}.service.secret_service",
    PLUGIN_DIR / "service" / "secret_service.py",
)
manifest_module = _load(
    f"{PACKAGE_NAME}.service.manifest_service",
    PLUGIN_DIR / "service" / "manifest_service.py",
)
guide_module = _load(
    f"{PACKAGE_NAME}.service.offline_guide_service",
    PLUGIN_DIR / "service" / "offline_guide_service.py",
)
backup_module = _load(
    f"{PACKAGE_NAME}.service.backup_service",
    PLUGIN_DIR / "service" / "backup_service.py",
)
restore_module = _load(
    f"{PACKAGE_NAME}.service.restore_service",
    PLUGIN_DIR / "service" / "restore_service.py",
)
scheduler_module = _load(
    f"{PACKAGE_NAME}.service.scheduler",
    PLUGIN_DIR / "service" / "scheduler.py",
)
operation_log_module = _load(
    f"{PACKAGE_NAME}.service.operation_log_service",
    PLUGIN_DIR / "service" / "operation_log_service.py",
)
application_module = _load(
    f"{PACKAGE_NAME}.service.application_service",
    PLUGIN_DIR / "service" / "application_service.py",
)


class _SystemConfig:
    """提供备份创建所需的宿主配置快照。"""

    def get(self, key):
        """模拟宿主按枚举键读取已安装插件。"""
        return self.all().get(key.value)

    def all(self):
        """返回包含已安装插件的测试配置。"""
        return {"UserInstalledPlugins": ["DemoPlugin"], "Language": "zh-CN"}


class _Plugin:
    """提供备份服务所需的最小插件宿主接口。"""

    def __init__(self, root: Path):
        """初始化临时数据目录和持久化记录。"""
        self.root = root
        self.systemconfig = _SystemConfig()
        self.records = {}
        self.plugin_records = {}
        self.fail_on_save = None

    def get_data_path(self):
        """返回插件测试数据目录。"""
        path = self.root / "plugin-state"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_data(self, key=None, plugin_id=None):
        """读取自身记录或指定插件的公开数据行。"""
        if plugin_id is None:
            return self.records.get(key) if key is not None else []
        values = self.plugin_records.setdefault(plugin_id, {})
        if key is not None:
            return values.get(key)
        return [
            SimpleNamespace(key=item_key, value=value)
            for item_key, value in values.items()
        ]

    def save_data(self, key, value, plugin_id=None):
        """保存自身记录或指定插件数据，并支持注入失败。"""
        if key == self.fail_on_save:
            raise RuntimeError("injected save failure")
        if plugin_id is None:
            self.records[key] = value
        else:
            self.plugin_records.setdefault(plugin_id, {})[key] = value

    def del_data(self, key, plugin_id=None):
        """删除自身记录或指定插件数据。"""
        target = (
            self.records
            if plugin_id is None
            else self.plugin_records.setdefault(plugin_id, {})
        )
        target.pop(key, None)


def test_operation_log_records_success_failure_and_sanitizes(tmp_path, monkeypatch):
    """运行日志记录结果与耗时，且不会泄露秘密或绝对路径。"""
    plugin = _Plugin(tmp_path)
    service = operation_log_module.OperationLogService(plugin)
    host_logs = {"info": [], "error": []}
    monkeypatch.setattr(
        operation_log_module,
        "logger",
        SimpleNamespace(
            info=lambda message: host_logs["info"].append(message),
            error=lambda message: host_logs["error"].append(message),
            warning=lambda *_args, **_kwargs: None,
        ),
    )

    result = service.execute(
        "verify_backup",
        lambda backup_id: {"backup_id": backup_id, "verified_files": []},
        "backup-safe",
    )
    assert result["backup_id"] == "backup-safe"
    service.execute(
        "restore_logical",
        lambda backup_id: {
            "backup_id": backup_id,
            "emergency_backup_id": "backup-emergency",
        },
        "backup-source",
    )

    def fail(backup_id):
        """模拟包含敏感信息的校验失败。"""
        raise RuntimeError(
            r"password=plain-text token:abc123 C:\private\backup\manifest.json"
        )

    with pytest.raises(RuntimeError, match="password"):
        service.execute("verify_backup", fail, "backup-failed")

    records = service.list_logs()
    assert [item["status"] for item in records] == ["failure", "success", "success"]
    assert records[0]["backup_id"] == "backup-failed"
    assert records[1]["backup_id"] == "backup-source"
    assert records[2]["backup_id"] == "backup-safe"
    assert records[1]["message"] == "在线恢复完成，应急备份 backup-emergency"
    assert records[0]["duration_ms"] >= 0
    serialized = str(records)
    assert "plain-text" not in serialized
    assert "abc123" not in serialized
    assert "C:\\private" not in serialized
    assert "<路径>" in records[0]["message"]
    assert "operation=verify_backup status=success" in host_logs["info"][0]
    assert "operation=verify_backup status=failure" in host_logs["error"][0]


def test_operation_log_keeps_latest_200_and_skips_corrupt_data(tmp_path):
    """运行日志只保留最近 200 条，并对损坏的 PluginData 记录容错。"""
    plugin = _Plugin(tmp_path)
    service = operation_log_module.OperationLogService(plugin)

    for index in range(205):
        service.execute(
            "delete_backup",
            lambda backup_id: {"backup_id": backup_id, "deleted": True},
            f"backup-{index}",
        )

    records = service.list_logs()
    assert len(records) == 200
    assert records[0]["backup_id"] == "backup-204"
    assert records[-1]["backup_id"] == "backup-5"

    plugin.records["operation_logs"] = [
        "broken",
        {"operation": "manual_backup"},
        {
            **records[0],
            "message": r"secret=hidden-value /config/private/settings.json",
        },
    ]
    sanitized = service.list_logs()
    assert len(sanitized) == 1
    assert "hidden-value" not in sanitized[0]["message"]
    assert "/config/private" not in sanitized[0]["message"]


def _service_settings(root: Path):
    """构造不会访问真实 MoviePilot 数据的服务配置。"""
    config_path = root / "config"
    plugin_path = config_path / "plugins"
    cookie_path = config_path / "cookies"
    plugin_path.mkdir(parents=True)
    cookie_path.mkdir(parents=True)
    return SimpleNamespace(
        CONFIG_PATH=config_path,
        PLUGIN_DATA_PATH=plugin_path,
        COOKIE_PATH=cookie_path,
        DB_TYPE="sqlite",
    )


def test_backup_payload_and_export_keep_recovery_tutorials(tmp_path, monkeypatch):
    """加密负载与导出 ZIP 都保留完整离线教程和校验工具。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))

    def fake_encrypt(source, destination, password):
        """复制 ZIP 以便测试检查加密前负载结构。"""
        assert password == "correct horse battery staple"
        destination.write_bytes(source.read_bytes())
        return {
            "enabled": True,
            "format": "backupcenter-aesgcm-v1",
            "cipher": "AES-256-GCM",
            "kdf": {"name": "scrypt"},
            "nonce": "test",
            "tag": "test",
        }

    monkeypatch.setattr(backup_module.CryptoService, "encrypt_file", fake_encrypt)
    scope = backup_model.BackupScope(
        mp_settings=True,
        plugin_settings=False,
        plugin_data=False,
        plugin_files=False,
        app_env=False,
        cookies=False,
        database=False,
    )
    manifest = service.create_backup(
        scope,
        plugin_ids=["DemoPlugin"],
        password="correct horse battery staple",
        display_name="升级前备份",
    )
    assert manifest["display_name"] == "升级前备份"
    backup_path = service.get_backup_path(manifest["backup_id"])

    with zipfile.ZipFile(backup_path / "payload.enc") as payload:
        payload_names = set(payload.namelist())
        assert "payload/docs/RECOVERY-GUIDE.md" in payload_names
        assert "payload/docs/RECOVERY-CHECKLIST.txt" in payload_names
        assert "payload/manifest.json" in payload_names
        private_manifest = manifest_module.ManifestService.read_json(
            Path(payload.extract("payload/manifest.json", tmp_path))
        )
        assert private_manifest["format_version"] == 3
        assert "database" not in private_manifest
    assert "database" not in manifest

    archive_path, archive_name = service.create_export_archive(manifest["backup_id"])
    try:
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            prefix = "升级前备份/"
            for relative in (
                "RECOVERY-GUIDE.md",
                "RECOVERY-CHECKLIST.txt",
                "manifest.public.json",
                "payload.enc",
                "checksums.sha256",
                "tools/verify-backup.ps1",
                "tools/decrypt-backup.py",
            ):
                assert f"{prefix}{relative}" in names
        assert archive_name == "升级前备份.zip"
    finally:
        archive_path.unlink(missing_ok=True)


def test_empty_password_creates_plain_zip_backup(tmp_path):
    """未配置口令时创建普通 ZIP，且公开摘要明确标记未加密。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    scope = backup_model.BackupScope(
        mp_settings=True,
        plugin_settings=False,
        plugin_data=False,
        plugin_files=False,
        app_env=False,
        cookies=False,
        database=False,
    )

    manifest = service.create_backup(scope, plugin_ids=["DemoPlugin"])
    backup_path = service.get_backup_path(manifest["backup_id"])

    assert manifest["encrypted"] is False
    assert manifest["display_name"].startswith("DemoPlugin-配置-")
    assert manifest["encryption"] == {"enabled": False, "format": "none"}
    assert (backup_path / "payload.zip").is_file()
    assert not (backup_path / "payload.enc").exists()
    with zipfile.ZipFile(backup_path / "payload.zip") as payload:
        assert "payload/docs/RECOVERY-GUIDE.md" in payload.namelist()


def test_backup_display_name_removes_filename_control_characters(tmp_path):
    """自定义名称移除路径与控制字符，避免污染导出文件名。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    scope = backup_model.BackupScope(
        plugin_settings=False,
        plugin_data=False,
        plugin_files=False,
        app_env=False,
    )

    manifest = service.create_backup(
        scope,
        plugin_ids=["DemoPlugin"],
        display_name=' 升级前/<配置>:\n测试? ',
    )

    assert manifest["display_name"] == "升级前 配置 测试"


def test_legacy_public_manifest_without_display_name_is_normalized(tmp_path):
    """旧公开清单缺少展示名时只在读取结果中补齐兼容值。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    backup_path = service.get_backup_root() / "backup-legacy-emergency"
    backup_path.mkdir()
    manifest_path = backup_path / "manifest.public.json"
    manifest_module.ManifestService.write_json(
        manifest_path,
        {
            "backup_id": "backup-legacy-emergency",
            "backup_kind": "emergency",
            "created_at": "2026-08-13T14:11:28+00:00",
            "scope": {"plugin_data": True},
            "selected_plugin_ids": ["P115StrmHelper"],
        },
    )

    backups = service.list_backups()

    assert backups[0]["display_name"].startswith("恢复前应急备份-")
    assert "display_name" not in manifest_module.ManifestService.read_json(
        manifest_path
    )


def test_available_plugin_ids_include_virtual_instances(tmp_path, monkeypatch):
    """虚拟分身不在物理安装清单时也必须出现在备份范围。"""
    plugin = type("BackupCenter", (_Plugin,), {})(tmp_path)
    plugin.systemconfig.all = lambda: {
        "UserInstalledPlugins": ["DemoPlugin", "BackupCenter"]
    }
    manager_module = ModuleType("app.sdk.plugin.manager")
    manager_module.PluginManager = lambda: SimpleNamespace(
        get_plugin_instances=lambda: {"DemoPluginClone": SimpleNamespace(source_plugin_id="DemoPlugin")}
    )
    monkeypatch.setitem(sys.modules, "app.sdk.plugin.manager", manager_module)

    service = backup_module.BackupService(plugin, _service_settings(tmp_path))

    assert service.available_plugin_ids() == ["DemoPlugin", "DemoPluginClone"]


def test_plugin_listing_reads_only_installed_config(tmp_path, monkeypatch):
    """仅查询插件选项时不加载完整系统配置，仍核对一次实例来源。"""
    plugin = type("BackupCenter", (_Plugin,), {})(tmp_path)
    reads = []

    def get(key):
        reads.append(key)
        return ["DemoPlugin", "BackupCenter"]

    def forbidden_all():
        pytest.fail("插件清单不应读取完整系统配置")

    plugin.systemconfig.get = get
    plugin.systemconfig.all = forbidden_all
    service = backup_module.BackupService(plugin)
    monkeypatch.setattr(service, "_plugin_instances", lambda: {
        "DemoClone": {"source_plugin_id": "DemoPlugin"},
        "BackupSibling": {"source_plugin_id": "BackupCenter"},
    })
    assert service.available_plugin_ids() == ["DemoPlugin", "DemoClone"]
    assert reads == [_SystemConfigKey.UserInstalledPlugins]


def test_creation_uses_one_fresh_config_and_instance_selection(tmp_path, monkeypatch):
    """每包仅读取一次配置与实例目录，下一包重新读取并按相同选择取名。"""
    plugin = type("BackupCenter", (_Plugin,), {})(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    state = {"installed": "DemoPlugin", "all_reads": 0, "instance_reads": 0}
    names_read = []

    def config():
        state["all_reads"] += 1
        return {"UserInstalledPlugins": [state["installed"], "BackupCenter"],
                "Language": "zh-CN", f"plugin.{state['installed']}": {"enabled": True}}

    def instances():
        state["instance_reads"] += 1
        return {"BackupSibling": {"source_plugin_id": "BackupCenter"}}

    def names(ids):
        names_read.append(list(ids))
        return {plugin_id: f"名称-{plugin_id}" for plugin_id in ids}

    plugin.systemconfig.all = config
    monkeypatch.setattr(service, "_plugin_instances", instances)
    scope = backup_model.BackupScope(mp_settings=True, plugin_data=False, plugin_files=False)
    first = service.create_backup(scope, backup_kind="automatic", plugin_names=names)
    state["installed"] = "OtherPlugin"
    second = service.create_backup(scope, backup_kind="automatic", plugin_names=names)

    assert (state["all_reads"], state["instance_reads"]) == (2, 2)
    assert names_read == [["DemoPlugin"], ["OtherPlugin"]]
    for manifest, plugin_id in [(first, "DemoPlugin"), (second, "OtherPlugin")]:
        assert manifest["selected_plugins"] == [{"id": plugin_id, "name": f"名称-{plugin_id}"}]
        with zipfile.ZipFile(service.get_backup_path(manifest["backup_id"]) / "payload.zip") as payload:
            system_config = json.loads(payload.read("payload/system_config.json"))
            configs = json.loads(payload.read("payload/plugin_configs.json"))
        assert system_config == {"UserInstalledPlugins": [plugin_id, "BackupCenter"], "Language": "zh-CN"}
        assert configs == {plugin_id: {"enabled": True}}


def test_corrupt_manifest_is_skipped_when_listing_backups(tmp_path):
    """单个损坏的公开清单不得拖垮整个备份列表。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    backup_path = service.get_backup_root() / "backup-corrupt"
    backup_path.mkdir()
    manifest_module.ManifestService.write_json(
        backup_path / "manifest.public.json",
        {
            "backup_id": "backup-corrupt",
            "selected_plugin_ids": ["../outside"],
        },
    )

    assert service.list_backups() == []


def test_restore_rejects_zip_member_limits():
    """ZIP 条目数量和重复路径都必须在写入临时目录前被阻断。"""
    members = [zipfile.ZipInfo("payload/one"), zipfile.ZipInfo("payload/two")]
    with pytest.raises(restore_module.RestoreServiceError, match="条目数量"):
        original_limit = restore_module.RestoreService._max_zip_members
        restore_module.RestoreService._max_zip_members = 1
        try:
            restore_module.RestoreService._validate_zip_members(members)
        finally:
            restore_module.RestoreService._max_zip_members = original_limit

    duplicate = [zipfile.ZipInfo("payload/one"), zipfile.ZipInfo("payload/one")]
    with pytest.raises(restore_module.RestoreServiceError, match="重复路径"):
        restore_module.RestoreService._validate_zip_members(duplicate)


def test_manual_backup_selection_defaults_empty_and_maps_both_targets():
    """两种手动备份默认全空，选择后映射各自的明确范围。"""
    with pytest.raises(backup_model.ScopeError, match="至少选择配置或数据"):
        backup_model.ManualBackupSelection.from_payload(None)

    configuration = backup_model.ManualBackupSelection.from_payload(
        {"configuration": True}
    ).to_backup_scope()
    assert configuration.to_dict() == {
        "mp_settings": False,
        "plugin_settings": True,
        "plugin_data": False,
        "plugin_files": False,
        "app_env": False,
        "cookies": False,
    }

    data = backup_model.ManualBackupSelection.from_payload(
        {"data": True}
    ).to_backup_scope()
    assert data.plugin_settings is False
    assert data.plugin_data is True
    assert data.plugin_files is True

    with pytest.raises(backup_model.ScopeError, match="至少选择一项备份内容"):
        backup_model.ManualBackupSelection.from_payload(None, "moviepilot")

    moviepilot = backup_model.ManualBackupSelection.from_payload(
        {
            "mp_settings": True,
            "app_env": True,
            "plugin_settings": True,
            "cookies": True,
            "plugin_data": True,
            "plugin_files": True,
        },
        "moviepilot",
    ).to_backup_scope()
    assert all(moviepilot.to_dict().values())


def test_manual_backup_service_rejects_zero_or_multiple_plugins(tmp_path):
    """服务层只对插件手动包强制要求一个插件。"""
    plugin = _Plugin(tmp_path)
    plugin.systemconfig.all = lambda: {
        "UserInstalledPlugins": ["DemoPlugin", "OtherPlugin"]
    }
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    scope = backup_model.ManualBackupSelection.from_payload(
        {"configuration": True}
    ).to_backup_scope()

    for plugin_ids in ([], ["DemoPlugin", "OtherPlugin"]):
        with pytest.raises(backup_module.BackupServiceError, match="必须选择一个插件"):
            service.create_backup(scope, plugin_ids=plugin_ids)

    moviepilot = service.create_backup(
        backup_model.BackupScope(
            mp_settings=True,
            plugin_settings=False,
            plugin_data=False,
            plugin_files=False,
            app_env=False,
        ),
        plugin_ids=[],
        manual_target="moviepilot",
    )
    assert moviepilot["selected_plugin_ids"] == []
    assert moviepilot["manual_target"] == "moviepilot"


def test_generated_backup_names_cover_moviepilot_plugin_and_automatic(tmp_path):
    """手动包按对象命名，自动整包只使用自动备份和日期。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    manual_scope = backup_model.ManualBackupSelection.from_payload(
        {"configuration": True, "data": True}
    ).to_backup_scope()

    manual = service.create_backup(
        manual_scope,
        plugin_ids=["DemoPlugin"],
        plugin_names={"DemoPlugin": "演示插件"},
    )
    moviepilot = service.create_backup(
        backup_model.BackupScope(
            mp_settings=True,
            plugin_settings=False,
            plugin_data=False,
            plugin_files=False,
            app_env=False,
        ),
        plugin_ids=[],
        manual_target="moviepilot",
    )
    automatic = service.create_backup(
        backup_model.BackupScope(),
        plugin_ids=["DemoPlugin"],
        backup_kind="automatic",
        plugin_names={"DemoPlugin": "演示插件"},
    )

    assert manual["display_name"].startswith("演示插件-配置和数据-")
    assert manual["selected_plugins"] == [{"id": "DemoPlugin", "name": "演示插件"}]
    assert moviepilot["display_name"].startswith("MoviePilot-配置-")
    assert automatic["display_name"].startswith("自动备份-")
    assert "演示插件" not in automatic["display_name"]


def test_automatic_bundle_can_restore_one_plugins_data_only(tmp_path, monkeypatch):
    """自动整包允许只选择其中一个插件的数据在线恢复。"""
    public_manifest = {
        "format_version": 2,
        "backup_id": "backup-automatic",
        "display_name": "自动备份-20260813-030000",
        "created_at": "2026-08-13T03:00:00+00:00",
        "source_mp_version": "v3.0.0",
        "scope": {
            "mp_settings": True,
            "plugin_settings": True,
            "plugin_data": True,
            "plugin_files": True,
            "app_env": True,
            "cookies": False,
        },
        "selected_plugin_ids": ["PluginA", "PluginB"],
        "selected_plugins": [
            {"id": "PluginA", "name": "插件甲"},
            {"id": "PluginB", "name": "插件乙"},
        ],
        "content_counts": {
            "mp_settings": 1,
            "plugin_settings": 2,
            "plugin_data": 2,
            "plugin_files": 2,
            "cookies": 0,
        },
        "database": {"type": "none", "included": False},
        "emergency": False,
        "backup_kind": "automatic",
        "encrypted": False,
    }
    payload = tmp_path / "payload"
    payload.mkdir()
    manifest_module.ManifestService.write_json(
        payload / "manifest.json", public_manifest
    )
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"},
        read_public_manifest=lambda backup_id: public_manifest,
        create_backup=lambda *_args, **_kwargs: {"backup_id": "backup-emergency"},
    )
    plugin = SimpleNamespace(get_backup_password=lambda: "")
    service = restore_module.RestoreService(plugin, backup_service)

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        """返回测试私有清单目录。"""
        yield payload

    restored_plugins = []
    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(
        service, "_stop_target_plugins", lambda plugin_ids: (object(), list(plugin_ids))
    )
    monkeypatch.setattr(
        service,
        "_restore_plugin_data",
        lambda _payload, plugin_ids: restored_plugins.extend(plugin_ids) or 1,
    )
    monkeypatch.setattr(
        service,
        "_reload_target_plugins",
        lambda _manager, plugin_ids: (list(plugin_ids), []),
    )

    result = service.restore_logical(
        backup_id="backup-automatic",
        selection=backup_model.RestoreSelection(plugin_data=True),
        plugin_ids=["PluginA"],
    )

    assert restored_plugins == ["PluginA"]
    assert result["restored"]["plugin_data"] == 1
    assert result["reloaded"] == ["PluginA"]
    assert result["host_database_backup_name"] == "db-backup-test.sqlite"


def test_restore_stops_before_plugin_emergency_backup_when_host_backup_fails(
    tmp_path, monkeypatch
):
    """宿主数据库恢复点失败时，不应开始插件应急备份或写入。"""
    manifest = {
        "backup_id": "backup-host-failure",
        "source_mp_version": "v3.0.0",
        "scope": {"plugin_data": True},
        "selected_plugin_ids": ["PluginA"],
    }
    calls = []
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"},
        read_public_manifest=lambda _backup_id: manifest,
        create_backup=lambda *_args, **_kwargs: calls.append("plugin")
        or {"backup_id": "backup-emergency"},
    )
    service = restore_module.RestoreService(SimpleNamespace(), backup_service)

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        yield tmp_path

    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(
        restore_module.ManifestService,
        "read_json",
        lambda _path: manifest,
    )
    def fail_host_backup():
        """模拟宿主管理恢复点创建失败。"""
        raise restore_module.RestoreServiceError("宿主失败")

    monkeypatch.setattr(
        restore_module.RestoreService,
        "_create_host_database_backup",
        staticmethod(fail_host_backup),
    )

    with pytest.raises(restore_module.RestoreServiceError, match="宿主失败"):
        service.restore_logical(
            backup_id="backup-host-failure",
            selection=backup_model.RestoreSelection(plugin_data=True),
            plugin_ids=["PluginA"],
        )
    assert not calls


def test_restore_rejects_content_missing_from_backup():
    """部分恢复不能请求自动包未保存的内容。"""
    manifest = {
        "backup_id": "backup-config-only",
        "source_mp_version": "v3.0.0",
        "scope": {"plugin_settings": True, "plugin_data": False},
        "selected_plugin_ids": ["PluginA"],
        "database": {"included": False},
    }
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"}, read_public_manifest=lambda _backup_id: manifest)
    service = restore_module.RestoreService(SimpleNamespace(), backup_service)

    with pytest.raises(restore_module.RestoreServiceError, match="不在这份备份中"):
        service.restore_logical(
            backup_id="backup-config-only",
            selection=backup_model.RestoreSelection(plugin_data=True),
            plugin_ids=["PluginA"],
        )


def test_encrypted_preview_does_not_require_password_before_dialog():
    """加密备份可先完成公开预检，再由恢复对话框收集历史口令。"""
    manifest = {
        "backup_id": "backup-encrypted",
        "source_mp_version": "v3.0.0",
        "database": {"included": False},
        "encryption": {"enabled": True},
    }
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"},
        verify_backup=lambda backup_id: {
            "manifest": manifest,
            "verified_files": ["payload.enc", "manifest.public.json"],
        }
    )
    service = restore_module.RestoreService(SimpleNamespace(), backup_service)

    preview = service.preview("backup-encrypted")

    assert preview["encrypted"] is True
    assert preview["online_restore_allowed"] is True
    assert preview["verified_files"] == ["payload.enc", "manifest.public.json"]


def test_optional_crypto_round_trip_and_wrong_password_cleanup(tmp_path):
    """流式 AES-GCM 可往返解密，错误口令不会留下部分明文。"""
    source = tmp_path / "payload.zip"
    encrypted = tmp_path / "payload.enc"
    restored = tmp_path / "restored.zip"
    source.write_bytes((b"backupcenter" * 100000) + b"end")

    manifest = crypto_module.CryptoService.encrypt_file(
        source, encrypted, "correct horse battery staple"
    )
    assert manifest["enabled"] is True
    assert manifest["tag"]
    crypto_module.CryptoService.decrypt_file(
        encrypted, restored, "correct horse battery staple", manifest
    )
    assert restored.read_bytes() == source.read_bytes()

    with pytest.raises(crypto_module.BackupCryptoError, match="口令错误"):
        crypto_module.CryptoService.decrypt_file(
            encrypted, restored, "incorrect horse battery staple", manifest
        )
    assert not restored.exists()


def test_backup_password_accepts_four_characters_and_rejects_three():
    """加密口令允许四位，三位仍明确拒绝。"""
    assert crypto_module.CryptoService.validate_password(
        "1234", allow_empty=False
    ) == "1234"
    with pytest.raises(crypto_module.BackupCryptoError, match="至少需要 4 个字符"):
        crypto_module.CryptoService.validate_password("123", allow_empty=False)


def test_backup_password_is_encrypted_at_rest_and_can_be_cleared(tmp_path):
    """配置页口令仅以密文持久化并支持清除。"""
    plugin = _Plugin(tmp_path)
    service = secret_module.SecretService(plugin)
    password = "correct horse battery staple"

    service.set_password(password)

    record = plugin.records[service._data_key]
    assert record["version"] == 1
    assert password not in str(record)
    assert service.has_password() is True
    assert service.get_password() == password

    service.clear_password()
    assert service.has_password() is False
    assert service.get_password() == ""


def test_standard_saturday_cron_is_converted_for_apscheduler():
    """UI 的标准 Cron 周六值转换为 APScheduler 的周六值。"""
    plugin = SimpleNamespace(
        get_state=lambda: True,
        _config={
            "auto_backup_enabled": True,
            "auto_backup_cron": "0 3 * * 6",
        },
        run_automatic_backup=lambda: None,
    )

    services = scheduler_module.build_services(plugin)

    assert len(services) == 1
    assert services[0]["trigger"] == "0 3 * * 5"
    assert _CronTrigger.calls[-1] == "0 3 * * 5"


def test_standard_cron_weekday_lists_and_ranges_convert_consistently():
    """标准 Cron 的星期列表、范围和周日七值均稳定转换。"""
    convert = scheduler_module._to_apscheduler_crontab

    assert convert("15 4 * * 1-5") == "15 4 * * 0,1,2,3,4"
    assert convert("0 0 * * 0,6") == "0 0 * * 5,6"
    assert convert("0 0 * * 7") == "0 0 * * 6"
    assert convert("*/5 * * * *") == "*/5 * * * *"


def test_automatic_retention_deletes_only_old_automatic_backups(tmp_path):
    """按数量清理只删除最旧自动备份并保留手动备份。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    records = [
        ("backup-auto-new", "2026-08-12T03:00:00+00:00", "automatic"),
        ("backup-manual", "2026-08-11T03:00:00+00:00", "manual"),
        ("backup-auto-mid", "2026-08-10T03:00:00+00:00", "automatic"),
        ("backup-auto-old", "2026-08-09T03:00:00+00:00", "automatic"),
    ]
    for backup_id, created_at, backup_kind in records:
        backup_path = service.get_backup_root() / backup_id
        backup_path.mkdir()
        manifest_module.ManifestService.write_json(
            backup_path / "manifest.public.json",
            {
                "backup_id": backup_id,
                "created_at": created_at,
                "backup_kind": backup_kind,
            },
        )
    plugin.records["backup_index"] = [
        {"backup_id": backup_id} for backup_id, _, _ in records
    ]

    deleted = service.prune_automatic_backups(2)

    assert deleted == ["backup-auto-old"]
    assert (service.get_backup_root() / "backup-manual").is_dir()
    assert (service.get_backup_root() / "backup-auto-mid").is_dir()
    assert not (service.get_backup_root() / "backup-auto-old").exists()


def test_retention_skips_package_size_and_protects_other_kinds(tmp_path, monkeypatch):
    """公开列表保留准确体积；自动保留不递归读取负载且保留手动、应急与指定包。"""
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin)
    kinds = ["automatic", "manual", "emergency", "automatic", "automatic", "automatic"]
    for index, kind in enumerate(kinds):
        path = service.get_backup_root() / f"backup-{index}"
        path.mkdir()
        manifest_module.ManifestService.write_json(path / "manifest.public.json", {
            "backup_id": path.name, "backup_kind": kind, "created_at": f"2026-08-{20-index:02d}T00:00:00+00:00"
        })
        nested = path / "nested"
        nested.mkdir()
        (nested / "payload.bin").write_bytes(b"payload")
    corrupt = service.get_backup_root() / "backup-corrupt"
    corrupt.mkdir()
    (corrupt / "manifest.public.json").write_text("{broken", encoding="utf-8")
    listed = service.list_backups()
    assert len(listed) == 6
    for item in listed:
        path = service.get_backup_path(item["backup_id"])
        assert item["package_size"] == (path / "manifest.public.json").stat().st_size + 7
    plugin.records["backup_index"] = listed

    def forbidden_rglob(*_args, **_kwargs):
        pytest.fail("自动保留不应遍历包内负载")

    monkeypatch.setattr(Path, "rglob", forbidden_rglob)
    assert service.prune_automatic_backups(1, ["backup-5"]) == ["backup-3", "backup-4"]
    assert [item["backup_id"] for item in plugin.records["backup_index"]] == ["backup-0", "backup-1", "backup-2", "backup-5"]
    assert all(service.get_backup_path(f"backup-{index}").exists() for index in (0, 1, 2, 5))


def test_plugin_data_restore_replaces_all_selected_plugins_via_public_api(tmp_path):
    """多个插件的数据通过公开接口替换，未选插件保持不变。"""
    payload = tmp_path / "payload"
    manifest_module.ManifestService.write_json(
        payload / "plugin_data.json",
        {
            "PluginA": [{"key": "one", "value": {"count": 1}}],
            "PluginB": [{"key": "two", "value": [1, 2]}],
        },
    )
    plugin = _Plugin(tmp_path)
    plugin.plugin_records = {
        "PluginA": {"old": 1},
        "PluginB": {"old": 2},
        "PluginC": {"keep": 3},
    }
    service = restore_module.RestoreService(plugin, SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"}, ))

    restored = service._restore_plugin_data(payload, ["PluginA", "PluginB"])

    assert restored == 2
    assert plugin.plugin_records == {
        "PluginA": {"one": {"count": 1}},
        "PluginB": {"two": [1, 2]},
        "PluginC": {"keep": 3},
    }


def test_plugin_data_restore_rolls_back_when_any_write_fails(tmp_path):
    """任一公开接口写入失败时恢复所有目标插件快照。"""
    payload = tmp_path / "payload"
    manifest_module.ManifestService.write_json(
        payload / "plugin_data.json",
        {
            "PluginA": [
                {"key": "one", "value": 1},
                {"key": "fail", "value": 2},
            ]
        },
    )
    plugin = _Plugin(tmp_path)
    plugin.plugin_records = {"PluginA": {"old": {"enabled": True}}}
    original = copy.deepcopy(plugin.plugin_records)
    plugin.fail_on_save = "fail"
    service = restore_module.RestoreService(plugin, SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"}, ))

    with pytest.raises(restore_module.RestoreServiceError, match="已自动回滚"):
        service._restore_plugin_data(payload, ["PluginA"])

    assert plugin.plugin_records == original


def test_invalid_plugin_data_is_rejected_before_public_api_writes(tmp_path):
    """插件数据格式错误时不得修改宿主公开数据。"""
    payload = tmp_path / "payload"
    manifest_module.ManifestService.write_json(
        payload / "plugin_data.json",
        {"PluginA": [{"key": "", "value": "invalid"}]},
    )
    plugin = _Plugin(tmp_path)
    plugin.plugin_records = {"PluginA": {"old": 1}}
    original = copy.deepcopy(plugin.plugin_records)
    service = restore_module.RestoreService(plugin, SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"}, ))

    with pytest.raises(restore_module.RestoreServiceError, match="插件数据项无效"):
        service._restore_plugin_data(payload, ["PluginA"])

    assert plugin.plugin_records == original


def test_restore_selection_and_private_manifest_are_boundary_checked():
    """明确空选与公开/私有 manifest 不一致都会阻断恢复。"""
    service = restore_module.RestoreService(SimpleNamespace(), SimpleNamespace())
    assert service._resolve_selected_plugin_ids(["PluginA"], None) == ["PluginA"]
    assert service._resolve_selected_plugin_ids(["PluginA"], []) == []
    with pytest.raises(backup_model.ScopeError, match="插件 ID 无效"):
        service._resolve_selected_plugin_ids(["../PluginA"], None)

    public_manifest = {
        "format_version": 1,
        "backup_id": "backup-test",
        "source_mp_version": "v3.0.0",
        "scope": {"plugin_data": True},
        "selected_plugin_ids": ["PluginA"],
        "content_counts": {"plugin_data": 1},
        "database": {"type": "none", "included": False},
        "emergency": False,
    }
    private_manifest = copy.deepcopy(public_manifest)
    service._verify_private_manifest(public_manifest, private_manifest)
    private_manifest["selected_plugin_ids"] = ["PluginB"]
    with pytest.raises(restore_module.RestoreServiceError, match="不匹配"):
        service._verify_private_manifest(public_manifest, private_manifest)


def test_explicit_empty_plugin_selection_stays_empty_and_excludes_self(tmp_path):
    """显式空选不退化为全部插件，且备份中心自身永不进入范围。"""
    plugin = type("BackupCenter", (_Plugin,), {})(tmp_path)
    plugin.systemconfig.all = lambda: {
        "UserInstalledPlugins": ["DemoPlugin", "BackupCenter"]
    }
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))

    assert service.available_plugin_ids() == ["DemoPlugin"]
    assert service._select_plugin_ids(["DemoPlugin"], None) == ["DemoPlugin"]
    assert service._select_plugin_ids(["DemoPlugin"], []) == []


def test_windows_style_traversal_paths_are_rejected():
    """反斜杠穿越与盘符路径不得绕过 POSIX 路径校验。"""
    for value in (r"..\outside", r"C:outside", r"folder\outside"):
        with pytest.raises(manifest_module.ManifestError, match="不安全路径"):
            manifest_module.ManifestService._safe_relative(value)
        with pytest.raises(restore_module.RestoreServiceError, match="不安全路径"):
            restore_module.RestoreService._safe_zip_path(value)


def test_plugin_file_restore_removes_successful_rollback_directory(tmp_path):
    """插件目录成功原子替换后不遗留恢复前临时副本。"""
    payload = tmp_path / "payload"
    source = payload / "files" / "plugins" / "PluginA"
    source.mkdir(parents=True)
    (source / "state.txt").write_text("new", encoding="utf-8")
    settings = _service_settings(tmp_path)
    target = settings.PLUGIN_DATA_PATH / "PluginA"
    target.mkdir()
    (target / "state.txt").write_text("old", encoding="utf-8")
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"}, settings=settings)
    service = restore_module.RestoreService(SimpleNamespace(), backup_service)

    assert service._restore_plugin_files(payload, ["PluginA"]) == ["PluginA"]
    assert (target / "state.txt").read_text(encoding="utf-8") == "new"
    assert list(settings.PLUGIN_DATA_PATH.glob(".PluginA.pre-restore-*")) == []


def test_restore_rolls_back_config_data_and_files_together(tmp_path, monkeypatch):
    """后续文件恢复失败时，配置、PluginData 和目录必须恢复原值。"""

    class _Config:
        """提供可删除的系统配置快照。"""

        def __init__(self):
            self.values = {"UserInstalledPlugins": ["PluginA"], "Language": "old"}

        def all(self):
            return copy.deepcopy(self.values)

        def set(self, key, value):
            self.values[key] = copy.deepcopy(value)

        def delete(self, key):
            self.values.pop(key, None)

    class _FullPlugin(_Plugin):
        """提供配置和按实例数据目录接口的恢复测试插件。"""

        def __init__(self, root):
            super().__init__(root)
            self.systemconfig = _Config()
            self.configs = {"PluginA": {"mode": "old"}}

        def get_config(self, plugin_id=None):
            return copy.deepcopy(self.configs.get(plugin_id))

        def update_config(self, config, plugin_id=None):
            self.configs[plugin_id] = copy.deepcopy(config)
            return True

        def get_data_path(self, plugin_id=None):
            path = self.root / "plugin-data" / str(plugin_id or "BackupCenter")
            path.mkdir(parents=True, exist_ok=True)
            return path

        def get_backup_password(self):
            """返回测试用未加密备份口令。"""
            return ""

    plugin = _FullPlugin(tmp_path)
    target = plugin.get_data_path("PluginA")
    (target / "state.txt").write_text("old-file", encoding="utf-8")
    plugin.plugin_records = {"PluginA": {"old": {"value": 1}}}

    manifest = {
        "format_version": 3,
        "backup_id": "backup-atomic",
        "display_name": "atomic",
        "created_at": "2026-09-20T00:00:00+00:00",
        "source_mp_version": "v3.0.0",
        "scope": {"plugin_settings": True, "plugin_data": True, "plugin_files": True},
        "selected_plugin_ids": ["PluginA"],
        "selected_plugins": [{"id": "PluginA", "name": "插件甲"}],
        "content_counts": {"plugin_settings": 1, "plugin_data": 1, "plugin_files": 1},
        "emergency": False,
        "backup_kind": "manual",
        "manual_target": "plugin",
        "encryption": {"enabled": False},
        "encrypted": False,
    }
    payload = tmp_path / "payload"
    (payload / "files" / "plugins" / "PluginA").mkdir(parents=True)
    (payload / "files" / "plugins" / "PluginA" / "state.txt").write_text(
        "new-file", encoding="utf-8"
    )
    manifest_module.ManifestService.write_json(payload / "manifest.json", manifest)
    manifest_module.ManifestService.write_json(
        payload / "plugin_configs.json", {"PluginA": {"mode": "new"}}
    )
    manifest_module.ManifestService.write_json(
        payload / "plugin_data.json", {"PluginA": [{"key": "new", "value": 2}]}
    )

    settings = _service_settings(tmp_path)
    backup_service = SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"},
        settings=settings,
        get_backup_root=lambda: tmp_path / "backups",
        read_public_manifest=lambda _backup_id: manifest,
        create_backup=lambda *_args, **_kwargs: {"backup_id": "backup-emergency"},
    )
    (tmp_path / "backups").mkdir()
    service = restore_module.RestoreService(plugin, backup_service)

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        """返回测试负载目录。"""
        yield payload

    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(service, "_create_host_database_backup", lambda: "host-backup")
    monkeypatch.setattr(
        service,
        "_stop_target_plugins",
        lambda plugin_ids: (SimpleNamespace(running_plugins={}), list(plugin_ids)),
    )
    monkeypatch.setattr(service, "_reload_target_plugins", lambda *_args: ([], []))
    original_restore_files = service._restore_plugin_files

    def fail_after_file_restore(payload_root, plugin_ids):
        """在文件替换完成后注入失败，验证跨范围回滚。"""
        original_restore_files(payload_root, plugin_ids)
        raise RuntimeError("injected file restore failure")

    monkeypatch.setattr(service, "_restore_plugin_files", fail_after_file_restore)

    with pytest.raises(restore_module.RestoreServiceError, match="选择性恢复失败"):
        service.restore_logical(
            backup_id="backup-atomic",
            selection=backup_model.RestoreSelection(
                plugin_settings=True, plugin_data=True, plugin_files=True
            ),
            plugin_ids=["PluginA"],
        )

    assert plugin.configs == {"PluginA": {"mode": "old"}}
    assert plugin.plugin_records == {"PluginA": {"old": {"value": 1}}}
    assert (target / "state.txt").read_text(encoding="utf-8") == "old-file"


def test_partial_plugin_stop_failure_reloads_already_stopped_plugins(monkeypatch):
    """停止后续插件失败时，先前已停止插件必须立即恢复运行。"""
    manager = SimpleNamespace(running_plugins={"PluginA": object(), "PluginB": object()})

    def stop(plugin_id):
        """只允许第一个插件成功停止。"""
        if plugin_id == "PluginA":
            manager.running_plugins.pop(plugin_id)

    def reload_plugin(plugin_id):
        """模拟宿主重新加载已停止插件。"""
        manager.running_plugins[plugin_id] = object()

    manager.stop = stop
    manager.reload_plugin = reload_plugin
    plugin_module = ModuleType("app.sdk.plugin.manager")
    plugin_module.PluginManager = lambda: manager
    monkeypatch.setitem(sys.modules, "app.sdk.plugin.manager", plugin_module)

    with pytest.raises(restore_module.RestoreServiceError, match="PluginB"):
        restore_module.RestoreService._stop_target_plugins(["PluginA", "PluginB"])

    assert set(manager.running_plugins) == {"PluginA", "PluginB"}


def test_plugin_reload_reports_failed_targets():
    """插件重载异常不得中断其余插件，并返回精确失败列表。"""
    manager = SimpleNamespace(running_plugins={})

    def reload_plugin(plugin_id):
        """模拟一个成功重载和一个失败重载。"""
        if plugin_id == "PluginA":
            manager.running_plugins[plugin_id] = object()
        else:
            raise RuntimeError("reload failed")

    manager.reload_plugin = reload_plugin
    reloaded, failed = restore_module.RestoreService._reload_target_plugins(
        manager, ["PluginA", "PluginB"]
    )

    assert reloaded == ["PluginA"]
    assert failed == ["PluginB"]


def test_reload_rebinds_apis_to_restored_instance_and_reports_registration_failure(monkeypatch):
    """Loading an instance alone does not replace HTTP and command bindings."""
    manager = SimpleNamespace(running_plugins={})
    bindings = {"PluginA": "old"}
    refreshed = []

    def reload_plugin(plugin_id):
        manager.running_plugins[plugin_id] = SimpleNamespace(value="restored")
        return "active"

    def refresh(plugin_id):
        refreshed.append(plugin_id)
        if plugin_id == "PluginB":
            raise RuntimeError("injected route registration failure")
        bindings[plugin_id] = manager.running_plugins[plugin_id].value

    manager.reload_plugin = reload_plugin
    monkeypatch.setattr(management_module, "refresh_plugin_registrations", refresh)
    reloaded, failed = restore_module.RestoreService._reload_target_plugins(
        manager, ["PluginA", "PluginB", "PluginC"]
    )
    assert bindings["PluginA"] == "restored"
    assert reloaded == ["PluginA", "PluginC"]
    assert failed == ["PluginB"]
    assert refreshed == ["PluginA", "PluginB", "PluginC"]


def test_failed_runtime_status_is_not_reported_as_reloaded(monkeypatch):
    manager = SimpleNamespace(running_plugins={"PluginA": object()})
    manager.reload_plugin = lambda _plugin_id: "load_failed"
    refreshed = []
    monkeypatch.setattr(management_module, "refresh_plugin_registrations", refreshed.append)
    assert restore_module.RestoreService._reload_target_plugins(manager, ["PluginA"]) == (
        [], ["PluginA"]
    )
    assert refreshed == []


@pytest.mark.parametrize("failure_stage", ["host", "emergency", "write"])
def test_restore_failure_preserves_writes_outside_restore(tmp_path, monkeypatch, failure_stage):
    """准备失败不回写，写入失败只回滚到目标停止后的数据快照。"""
    plugin = _Plugin(tmp_path)
    plugin.plugin_records = {"PluginA": {"counter": 1}}
    plugin.get_backup_password = lambda: ""
    manifest = {
        "format_version": 3, "backup_id": "backup-review",
        "source_mp_version": "v3.0.0", "scope": {"plugin_data": True},
        "selected_plugin_ids": ["PluginA"],
    }
    manifest_module.ManifestService.write_json(tmp_path / "manifest.json", manifest)
    events = []

    def host_backup():
        """模拟恢复点创建期间仍在运行的目标写入。"""
        events.append("host")
        plugin.plugin_records["PluginA"]["counter"] = 2
        if failure_stage == "host":
            raise restore_module.RestoreServiceError("injected host failure")
        return "host-backup"

    def stop_targets(plugin_ids):
        """模拟停止前完成最后一次目标写入。"""
        events.append("stop")
        plugin.plugin_records["PluginA"]["counter"] = 3
        return object(), list(plugin_ids)

    def emergency_backup(*_args, **_kwargs):
        """模拟应急备份失败，不允许恢复器覆盖外部新数据。"""
        events.append("emergency")
        if failure_stage == "emergency":
            plugin.plugin_records["PluginA"]["counter"] = 4
            raise backup_module.BackupServiceError("injected emergency failure")
        return {"backup_id": "backup-emergency"}

    def fail_write(*_args):
        """模拟恢复写入一半失败，应回滚而不是保留半成品。"""
        events.append("write")
        plugin.plugin_records["PluginA"]["counter"] = 99
        raise restore_module.RestoreServiceError("injected write failure")

    def reload_targets(_manager, ids):
        """记录准备失败或写入失败后仍会恢复目标运行。"""
        events.append("reload")
        return list(ids), []

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        """返回隔离的已校验负载。"""
        yield tmp_path

    service = restore_module.RestoreService(plugin, SimpleNamespace(backup_family_ids=lambda: {"BackupCenter"},
        read_public_manifest=lambda _: manifest, create_backup=emergency_backup,
    ))
    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(service, "_create_host_database_backup", host_backup)
    monkeypatch.setattr(service, "_stop_target_plugins", stop_targets)
    monkeypatch.setattr(service, "_reload_target_plugins", reload_targets)
    monkeypatch.setattr(service, "_restore_plugin_data", fail_write)
    with pytest.raises(restore_module.RestoreServiceError):
        service.restore_logical("backup-review", backup_model.RestoreSelection(plugin_data=True), ["PluginA"])
    expected = {"host": 2, "emergency": 4, "write": 3}[failure_stage]
    assert plugin.plugin_records["PluginA"]["counter"] == expected
    if failure_stage == "host":
        assert events == ["host"]
    else:
        assert events[:3] == ["host", "stop", "emergency"]
        assert events[-1] == "reload"


@pytest.mark.parametrize("journal_mode", ["WAL", "DELETE"])
def test_plugin_directory_backup_uses_consistent_sqlite_snapshot(tmp_path, monkeypatch, journal_mode):
    """并发 checkpoint 不能让备份漏掉已提交数据，普通同名文件仍保留。"""
    source = tmp_path / "source"
    source.mkdir()
    target = tmp_path / "snapshot"
    (source / "notes.db").write_text("普通文件", encoding="utf-8")
    (source / "notes.db-wal").write_text("普通附件", encoding="utf-8")
    db = sqlite3.connect(source / "plugin.db")
    try:
        db.execute(f"PRAGMA journal_mode={journal_mode}")
        db.execute("CREATE TABLE data(value INTEGER)")
        db.commit()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("INSERT INTO data VALUES (42)")
        db.commit()
        original_copy = backup_module.shutil.copy2

        def checkpoint_after_copy(src, dst, *args, **kwargs):
            """模拟旧实现复制主库后发生正常 checkpoint 的交错。"""
            result = original_copy(src, dst, *args, **kwargs)
            if Path(src).name == "plugin.db":
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            return result

        monkeypatch.setattr(backup_module.shutil, "copy2", checkpoint_after_copy)
        assert backup_module.BackupService._copy_tree(source, target) == 3
        assert not (target / "plugin.db-wal").exists()
        assert not (target / "plugin.db-shm").exists()
        copied = sqlite3.connect(target / "plugin.db")
        try:
            assert copied.execute("SELECT value FROM data").fetchall() == [(42,)]
            assert copied.execute("PRAGMA quick_check").fetchone() == ("ok",)
        finally:
            copied.close()
        assert (target / "notes.db-wal").read_text(encoding="utf-8") == "普通附件"
        assert db.execute("SELECT value FROM data").fetchall() == [(42,)]
    finally:
        db.close()


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("password", ["", "test-password"])
def test_empty_plugin_directories_round_trip(tmp_path, monkeypatch, nested, password):
    """明文与加密备份保留空目录，在线恢复清除备份后新增的文件。"""
    settings = _service_settings(tmp_path)
    plugin = _Plugin(tmp_path)
    own_path = plugin.get_data_path()
    plugin.get_data_path = lambda plugin_id=None: (
        settings.PLUGIN_DATA_PATH / plugin_id if plugin_id else own_path
    )
    plugin.get_backup_password = lambda: password
    plugin.get_stored_backup_password = lambda: password
    target = plugin.get_data_path("DemoPlugin")
    target.mkdir()
    if nested:
        (target / "empty" / "nested").mkdir(parents=True)
    backup = backup_module.BackupService(plugin, settings)
    manifest = backup.create_backup(
        backup_model.BackupScope(plugin_settings=False, plugin_data=False),
        ["DemoPlugin"], password=password,
    )
    (target / "stale.txt").write_text("created after backup", encoding="utf-8")
    restore = restore_module.RestoreService(plugin, backup)
    monkeypatch.setattr(restore, "_create_host_database_backup", lambda: "test.sqlite")
    monkeypatch.setattr(restore, "_stop_target_plugins", lambda _ids: (None, []))
    result = restore.restore_logical(
        manifest["backup_id"], backup_model.RestoreSelection(plugin_files=True),
        ["DemoPlugin"], password=password,
    )
    assert result["restored"]["plugin_files"] == ["DemoPlugin"]
    assert not (target / "stale.txt").exists()
    assert target.is_dir()
    assert (target / "empty" / "nested").is_dir() == nested
    emergency = backup.read_public_manifest(result["emergency_backup_id"])
    with restore._payload_directory(emergency["backup_id"], emergency, password) as payload:
        assert (payload / "files/plugins/DemoPlugin/stale.txt").read_text(
            encoding="utf-8"
        ) == "created after backup"


def test_absent_plugin_directory_is_not_restored_as_empty(tmp_path):
    """备份时未存在的目录保持缺席，不能据此清除后来创建的数据。"""
    source = tmp_path / "absent"
    destination = tmp_path / "payload/files/plugins/DemoPlugin"
    assert backup_module.BackupService._copy_tree(source, destination) == 0
    assert not destination.exists()
    target = tmp_path / "live/DemoPlugin"
    target.mkdir(parents=True)
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    restore = restore_module.RestoreService(
        SimpleNamespace(get_data_path=lambda **_kwargs: target), SimpleNamespace()
    )
    assert restore._restore_plugin_files(tmp_path / "payload", ["DemoPlugin"]) == []
    assert (target / "keep.txt").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("encrypted", [False, True])
@pytest.mark.parametrize("damage", ["intact", "omit_payload", "missing_payload", "omit_manifest", "corrupt_payload"])
def test_required_payload_checksum_online_and_offline(tmp_path, encrypted, damage):
    """在线和离线校验都拒绝缺少负载、缺少关键校验项或负载损坏的包。"""
    plugin = _Plugin(tmp_path)
    backup = backup_module.BackupService(plugin, _service_settings(tmp_path))
    root = backup.get_backup_root() / "backup-checksum"
    root.mkdir()
    payload_name = "payload.enc" if encrypted else "payload.zip"
    manifest_path = Path("manifest.public.json")
    manifest_module.ManifestService.write_json(root / manifest_path, {
        "format_version": 3, "backup_id": "backup-checksum",
        "encryption": {"enabled": encrypted}, "scope": {"plugin_files": True},
    })
    payload = root / payload_name
    payload.write_bytes(b"payload bytes")
    checked = [manifest_path, Path(payload_name)]
    if damage == "omit_payload":
        checked.remove(Path(payload_name))
    elif damage == "omit_manifest":
        checked.remove(manifest_path)
    manifest_module.ManifestService.write_checksums(root, checked)
    if damage == "missing_payload":
        payload.unlink()
    elif damage == "corrupt_payload":
        payload.write_bytes(b"damaged bytes")
    if damage == "intact":
        verified = backup.verify_backup("backup-checksum")
        assert set(verified["verified_files"]) == {payload_name, manifest_path.as_posix()}
    else:
        with pytest.raises(manifest_module.ManifestError):
            backup.verify_backup("backup-checksum")
        with pytest.raises(manifest_module.ManifestError):
            backup.create_export_archive("backup-checksum")
        restore = restore_module.RestoreService(plugin, backup)
        with pytest.raises(manifest_module.ManifestError):
            restore.preview("backup-checksum")
        with pytest.raises(manifest_module.ManifestError):
            with restore._payload_directory("backup-checksum", {}):
                pytest.fail("不完整备份不得进入解包阶段")
    pwsh = shutil.which("pwsh.exe") or shutil.which("pwsh")
    if pwsh is None:
        pytest.skip("离线校验工具需要 PowerShell 7，在线校验已完成")
    result = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(PLUGIN_DIR / "tools/verify-backup.ps1"),
         "-BackupRoot", str(root)], capture_output=True, check=False,
    )
    assert (result.returncode == 0) == (damage == "intact"), result.stdout + result.stderr


@pytest.mark.parametrize("current", ["BackupCenter", "BackupCenterCloneA"])
def test_backup_scope_excludes_entire_family_by_source(tmp_path, monkeypatch, current):
    """本体与分身都排除整个家族，不误排名称相近的普通插件。"""
    plugin = type(current, (_Plugin,), {"plugin_source_id": "BackupCenter"})(tmp_path)
    plugin.systemconfig.all = lambda: {"UserInstalledPlugins": ["BackupCenter", "DemoPlugin", "BackupCenterHelper"]}
    instances = {"BackupCenterCloneA": SimpleNamespace(source_plugin_id="BackupCenter"),
                 "IndependentName": {"source_plugin_id": "BackupCenter"},
                 "DemoClone": SimpleNamespace(source_plugin_id="DemoPlugin")}
    monkeypatch.setattr(app_sdk_plugin_manager_module, "PluginManager", lambda: SimpleNamespace(get_plugin_instances=lambda: instances))
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    assert service.available_plugin_ids() == ["DemoPlugin", "BackupCenterHelper", "DemoClone"]
    result = service.create_backup(backup_model.BackupScope(plugin_settings=False, plugin_data=False, plugin_files=True), backup_kind="automatic")
    assert result["selected_plugin_ids"] == ["DemoPlugin", "BackupCenterHelper", "DemoClone"]
    with zipfile.ZipFile(service.get_backup_path(result["backup_id"]) / "payload.zip") as package:
        assert not any("/IndependentName/" in name or "/BackupCenterCloneA/" in name for name in package.namelist())


def test_legacy_backup_preview_and_restore_protect_sibling(tmp_path, monkeypatch):
    """旧包可查看但同源分身不能写回，拒绝发生在创建恢复点之前。"""
    plugin = type("BackupCenter", (_Plugin,), {})(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    manifest = {"selected_plugin_ids": ["Sibling", "DemoPlugin"], "source_mp_version": "v3.0.0", "scope": {"plugin_data": True}}
    monkeypatch.setattr(service, "backup_family_ids", lambda: {"BackupCenter", "Sibling"})
    monkeypatch.setattr(service, "verify_backup", lambda _: {"manifest": manifest, "verified_files": []})
    monkeypatch.setattr(service, "read_public_manifest", lambda _: manifest)
    restore = restore_module.RestoreService(plugin, service)
    assert restore.preview("backup-old")["excluded_plugin_ids"] == ["Sibling"]
    monkeypatch.setattr(restore, "_create_host_database_backup", lambda: pytest.fail("must reject before recovery point"))
    with pytest.raises(restore_module.RestoreServiceError, match="同源分身"):
        restore.restore_logical("backup-old", backup_model.RestoreSelection(plugin_data=True), ["Sibling"])


def test_unknown_instance_source_fails_closed(tmp_path, monkeypatch):
    """目录不完整不能把备份中心分身错误收入范围。"""
    plugin = _Plugin(tmp_path)
    monkeypatch.setattr(app_sdk_plugin_manager_module, "PluginManager", lambda: SimpleNamespace(get_plugin_instances=lambda: {"Unknown": object()}))
    with pytest.raises(backup_module.BackupServiceError, match="来源不明确"):
        backup_module.BackupService(plugin, _service_settings(tmp_path)).available_plugin_ids()


def _logical_restore_fixture(tmp_path, monkeypatch, values, *, files=False):
    """构造有完整现场状态的恢复夹具，全部 IO 限于本次临时目录。"""
    plugin = _Plugin(tmp_path)
    events = []
    system_values = {"UserInstalledPlugins": ["PluginA", "PluginB"], "Language": "old"}
    configs = {"PluginA": {"mode": "old"}, "PluginB": {"mode": "kept"}}
    plugin.plugin_records = {"PluginA": {"old": 1}, "PluginB": {"kept": 2}}
    plugin.systemconfig.all = lambda: copy.deepcopy(system_values)
    plugin.systemconfig.set = lambda key, value: system_values.__setitem__(key, copy.deepcopy(value))
    plugin.systemconfig.delete = lambda key: system_values.pop(key, None)
    plugin.get_config = lambda plugin_id=None: copy.deepcopy(configs.get(plugin_id))
    plugin.update_config = lambda config, plugin_id=None: configs.__setitem__(plugin_id, copy.deepcopy(config))
    plugin.get_backup_password = lambda: ""
    plugin.get_data_path = lambda plugin_id=None: tmp_path / "live-files" / str(plugin_id or "BackupCenter")
    for plugin_id in ("PluginA", "PluginB"):
        path = plugin.get_data_path(plugin_id)
        path.mkdir(parents=True)
        (path / "state.txt").write_text(f"old-{plugin_id}", encoding="utf-8")
    payload = tmp_path / "payload"
    payload.mkdir()
    manifest = {"format_version": 3, "backup_id": "backup-plan", "source_mp_version": "v3.0.0",
                "scope": {"mp_settings": True, "plugin_settings": True, "plugin_data": True, "plugin_files": True},
                "selected_plugin_ids": ["PluginA", "PluginB"]}
    manifest_module.ManifestService.write_json(payload / "manifest.json", manifest)
    for filename, value in values.items():
        manifest_module.ManifestService.write_json(payload / filename, value)
    if files:
        for plugin_id in ("PluginA", "PluginB"):
            path = payload / "files" / "plugins" / plugin_id
            path.mkdir(parents=True)
            (path / "state.txt").write_text(f"new-{plugin_id}", encoding="utf-8")
    backup_root = tmp_path / "backups"
    backup_root.mkdir()
    backup = SimpleNamespace(
        backup_family_ids=lambda: {"BackupCenter"}, read_public_manifest=lambda _id: manifest,
        get_backup_root=lambda: backup_root,
        create_backup=lambda *_a, **_k: events.append("emergency") or {"backup_id": "backup-emergency"},
    )
    service = restore_module.RestoreService(plugin, backup)

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        yield payload

    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(service, "_create_host_database_backup", lambda: events.append("host") or "host-backup")
    monkeypatch.setattr(service, "_stop_target_plugins", lambda ids: (events.append("stop") or object(), list(ids)))
    monkeypatch.setattr(service, "_reload_target_plugins", lambda _m, ids: (events.append("reload") or list(ids), []))
    return service, plugin, system_values, configs, payload, events


def test_restore_payload_json_is_parsed_once_and_next_request_is_fresh(tmp_path, monkeypatch):
    """不可变配置与数据每次仅解析一次，第二次恢复读取第二份负载。"""
    values = {"system_config.json": {"Language": "first"}, "plugin_configs.json": {"PluginA": {}},
              "plugin_data.json": {"PluginA": [{"key": "first", "value": 1}]}}
    service, plugin, system_values, configs, payload, events = _logical_restore_fixture(tmp_path, monkeypatch, values)
    reads = []
    original_read = manifest_module.ManifestService.read_json

    def read_json(path):
        reads.append(path.name)
        return original_read(path)

    monkeypatch.setattr(manifest_module.ManifestService, "read_json", read_json)
    selection = backup_model.RestoreSelection(mp_settings=True, plugin_settings=True, plugin_data=True)
    result = service.restore_logical("backup-plan", selection, ["PluginA"])
    assert result["restored"] == {"mp_settings": 1, "plugin_settings": 1, "plugin_data": 1, "plugin_files": []}
    assert reads == ["manifest.json", "system_config.json", "plugin_configs.json", "plugin_data.json"]
    assert events == ["host", "stop", "emergency", "reload"]
    assert configs["PluginA"] == {}
    assert configs["PluginB"] == {"mode": "kept"}
    manifest_module.ManifestService.write_json(payload / "system_config.json", {"Language": "second"})
    manifest_module.ManifestService.write_json(payload / "plugin_data.json", {"PluginA": []})
    service.restore_logical("backup-plan", selection, ["PluginA"])
    assert len(reads) == 8
    assert system_values["Language"] == "second"
    assert plugin.plugin_records == {"PluginA": {}, "PluginB": {"kept": 2}}


@pytest.mark.parametrize("competing_action", ["delete", "automatic"])
def test_export_materialization_blocks_delete_and_automatic_pruning(tmp_path, monkeypatch, competing_action):
    """用事件屏障验证取材锁阻止删除与自动清理，ZIP 完成即释放。"""
    plugin = _Plugin(tmp_path)
    backup = backup_module.BackupService(plugin, _service_settings(tmp_path))
    manifests = [backup.create_backup(backup_model.BackupScope(plugin_settings=True), backup_kind="automatic") for _ in range(2)]
    source_id = manifests[0]["backup_id"]
    source_path = backup.get_backup_path(source_id)
    materializing, release_material, competing_lock = Event(), Event(), Event()
    completed, failures, exported = Event(), [], []
    lock = RLock()

    class OperationLock:
        """记录竞争者已请求同一锁，避免以线程调度或睡眠假装并发。"""

        def __enter__(self):
            if current_thread().name == "competitor":
                competing_lock.set()
            lock.acquire()

        def __exit__(self, *_args):
            lock.release()

    plugin._operation_lock = OperationLock()
    plugin._backup_service = backup
    plugin._operation_log_service = operation_log_module.OperationLogService(plugin)
    plugin._config = {"auto_backup_scope": {"plugin_settings": True}, "retention_count": 1}
    plugin.get_backup_password = lambda: ""
    application = application_module.BackupApplicationService(plugin)
    monkeypatch.setattr(application, "_plugin_name_map", lambda ids: dict.fromkeys(ids, "示例插件"))
    original_write = zipfile.ZipFile.write

    def write(archive, filename, *args, **kwargs):
        """在第一次读取源包文件时阻塞，准确覆盖导出取材窗口。"""
        if current_thread().name == "exporter" and source_path in Path(filename).parents and not materializing.is_set():
            materializing.set()
            assert release_material.wait(5)
        return original_write(archive, filename, *args, **kwargs)

    def export():
        """取得完整临时包，保留到竞争操作完成后验证。"""
        try:
            exported.append(application.create_export_archive(source_id))
        except Exception as error:
            failures.append(error)

    def compete():
        """在取材期请求删除或创建加自动清理。"""
        try:
            if competing_action == "delete":
                application.delete_backup(source_id)
            else:
                application.run_automatic_backup()
            completed.set()
        except Exception as error:
            failures.append(error)

    monkeypatch.setattr(zipfile.ZipFile, "write", write)
    exporter = Thread(target=export, name="exporter")
    competitor = Thread(target=compete, name="competitor")
    exporter.start()
    try:
        assert materializing.wait(5)
        competitor.start()
        assert competing_lock.wait(5)
        assert not completed.is_set()
        assert source_path.is_dir()
        assert not lock.acquire(blocking=False)
    finally:
        release_material.set()
        exporter.join(5)
        if competitor.ident is not None:
            competitor.join(5)
    assert not exporter.is_alive() and not competitor.is_alive()
    assert failures == []
    assert completed.is_set()
    assert not source_path.exists()
    archive_path, _ = exported[0]
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.testzip() is None
        assert any(name.endswith("/manifest.public.json") for name in archive.namelist())
        assert any(name.endswith("/payload.zip") for name in archive.namelist())
    archive_path.unlink()


@pytest.mark.parametrize("failure_stage", ["verification", "manifest", "zip"])
def test_export_failure_releases_lock_and_removes_partial_archive(tmp_path, monkeypatch, failure_stage):
    """校验、清单或打包失败均不返回残包，操作锁仍可供下一操作使用。"""
    plugin = _Plugin(tmp_path)
    backup = backup_module.BackupService(plugin, _service_settings(tmp_path))
    manifest = backup.create_backup(backup_model.BackupScope(plugin_settings=True))
    plugin._operation_lock = RLock()
    plugin._backup_service = backup
    application = application_module.BackupApplicationService(plugin)

    def fail(*_args, **_kwargs):
        """在指定导出阶段注入失败。"""
        raise RuntimeError("injected export failure")

    if failure_stage == "verification":
        monkeypatch.setattr(manifest_module.ManifestService, "verify_checksums", fail)
    elif failure_stage == "manifest":
        monkeypatch.setattr(manifest_module.ManifestService, "read_json", fail)
    else:
        monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    with pytest.raises(RuntimeError, match="injected export failure"):
        application.create_export_archive(manifest["backup_id"])
    assert list(backup.get_backup_root().glob(".backupcenter-export-*.zip")) == []
    acquired = []

    def next_operation():
        """由不同线程验证锁已释放，而不是依赖可重入特性。"""
        with plugin._operation_lock:
            acquired.append(True)

    thread = Thread(target=next_operation, daemon=True)
    thread.start()
    thread.join(5)
    assert acquired == [True]


def test_planned_plugin_data_restore_reuses_transaction_snapshot(tmp_path, monkeypatch):
    """事务内的独立数据补偿复用既有快照，不再次读取目标现场快照。"""
    service, _plugin, _system, _configs, _payload, _events = _logical_restore_fixture(
        tmp_path, monkeypatch, {"plugin_data.json": {"PluginA": [{"key": "new", "value": 2}]}},
    )
    reads = []
    original = service._read_plugin_data_rows

    def read(plugin_id):
        """区分准备快照与清除数据所必需的键枚举。"""
        reads.append(plugin_id)
        return original(plugin_id)

    monkeypatch.setattr(service, "_read_plugin_data_rows", read)
    service.restore_logical("backup-plan", backup_model.RestoreSelection(plugin_data=True), ["PluginA"])
    assert reads == ["PluginA", "PluginA"]


def test_directory_snapshot_rollback_replaces_file_target_without_residue(tmp_path):
    """现场目录被失败写入变成文件时，目录补偿恢复快照并清掉回退残片。"""
    plugin = SimpleNamespace(get_data_path=lambda plugin_id: tmp_path / "live" / plugin_id)
    service = restore_module.RestoreService(plugin, SimpleNamespace())
    target = plugin.get_data_path("PluginA")
    target.parent.mkdir()
    target.write_text("partial file", encoding="utf-8")
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "state.txt").write_text("original", encoding="utf-8")
    service._rollback_plugin_files({"PluginA": snapshot})
    assert (target / "state.txt").read_text(encoding="utf-8") == "original"
    assert list(target.parent.glob(".PluginA.*")) == []


def test_atomic_directory_publish_failure_restores_previous_target(tmp_path, monkeypatch):
    """第二次原子发布失败时立即回退原目录，不遗留半份目标。"""
    directories = sys.modules[f"{PACKAGE_NAME}.service.restore_directories"]
    target, staged = tmp_path / "PluginA", tmp_path / "staged"
    target.mkdir()
    staged.mkdir()
    (target / "state.txt").write_text("original", encoding="utf-8")
    (staged / "state.txt").write_text("new", encoding="utf-8")
    original_replace = directories.os.replace

    def replace(source, destination):
        """只让暂存目录发布失败，原目录回退仍使用真实原子操作。"""
        if source == staged:
            raise OSError("injected publish failure")
        return original_replace(source, destination)

    monkeypatch.setattr(directories.os, "replace", replace)
    with pytest.raises(OSError, match="injected publish failure"):
        directories.RestoreDirectories._replace_directory(staged, target)
    assert (target / "state.txt").read_text(encoding="utf-8") == "original"
    assert list(tmp_path.glob(".PluginA.pre-restore-*")) == []


@pytest.mark.parametrize("value, expected", [(None, {"old": 1}), ({}, {"old": 1}),
                                               ({"PluginB": []}, {"old": 1}), ({"PluginA": []}, {})])
def test_restore_plan_distinguishes_missing_empty_and_omitted_plugin(tmp_path, monkeypatch, value, expected):
    """缺席/空根对象/未包含插件均跳过，只有显式空列表清空目标 PluginData。"""
    values = {} if value is None else {"plugin_data.json": value}
    service, plugin, _system, _configs, payload, _events = _logical_restore_fixture(tmp_path, monkeypatch, values)
    selection = backup_model.RestoreSelection(plugin_data=True)
    plan = restore_module.RestorePayloadReader.load(payload, selection, ["PluginA"])
    assert plan.plugin_data_present is (value is not None)
    service.restore_logical("backup-plan", selection, ["PluginA"])
    assert plugin.plugin_records == {"PluginA": expected, "PluginB": {"kept": 2}}


@pytest.mark.parametrize("invalid", [None, {}, [None], [{"key": " "}], [{"value": 1}]])
def test_invalid_plugin_rows_block_all_restore_scopes_before_host_actions(tmp_path, monkeypatch, invalid):
    """后一个所选插件的坏行必须在系统/配置写入、恢复点及停止之前拒绝。"""
    values = {"system_config.json": {"Language": "new"}, "plugin_configs.json": {"PluginA": {"mode": "new"}},
              "plugin_data.json": {"PluginA": [{"key": "valid", "value": 1}], "PluginB": invalid}}
    service, plugin, system_values, configs, _payload, events = _logical_restore_fixture(tmp_path, monkeypatch, values)
    selection = backup_model.RestoreSelection(mp_settings=True, plugin_settings=True, plugin_data=True)
    with pytest.raises(restore_module.RestoreServiceError, match="插件数据"):
        service.restore_logical("backup-plan", selection, ["PluginA", "PluginB"])
    assert events == []
    assert system_values["Language"] == "old"
    assert configs["PluginA"] == {"mode": "old"}
    assert plugin.plugin_records == {"PluginA": {"old": 1}, "PluginB": {"kept": 2}}


def test_invalid_unselected_rows_do_not_expand_restore_scope(tmp_path, monkeypatch):
    """仅恢复 A 时无需验证或改写未选 B 的 PluginData。"""
    service, plugin, _system, _configs, _payload, _events = _logical_restore_fixture(tmp_path, monkeypatch, {
        "plugin_data.json": {"PluginA": [], "PluginB": "invalid"},
    })
    service.restore_logical("backup-plan", backup_model.RestoreSelection(plugin_data=True), ["PluginA"])
    assert plugin.plugin_records == {"PluginA": {}, "PluginB": {"kept": 2}}


@pytest.mark.parametrize("value", [None, {}, {"PluginB": {}}, {"PluginA": {}}])
def test_config_restore_plan_keeps_missing_empty_and_omitted_keys(tmp_path, monkeypatch, value):
    """配置文件缺失或未包含 A 时保留现场；显式 A 空配置仍写入。"""
    values = {} if value is None else {"plugin_configs.json": value, "system_config.json": {}}
    service, _plugin, system_values, configs, payload, _events = _logical_restore_fixture(tmp_path, monkeypatch, values)
    selection = backup_model.RestoreSelection(mp_settings=True, plugin_settings=True)
    plan = restore_module.RestorePayloadReader.load(payload, selection, ["PluginA"])
    assert plan.plugin_configs == value
    assert plan.system_settings == (None if value is None else {})
    result = service.restore_logical("backup-plan", selection, ["PluginA"])
    assert result["restored"]["mp_settings"] == 0
    assert result["restored"]["plugin_settings"] == int(value == {"PluginA": {}})
    assert configs["PluginA"] == ({} if value == {"PluginA": {}} else {"mode": "old"})
    assert configs["PluginB"] == {"mode": "kept"}
    assert system_values["Language"] == "old"


def test_restore_releases_raw_rows_and_consumed_config_payloads(tmp_path, monkeypatch):
    """数据写入前不再持有原始行容器或已消费配置，补偿仍依赖实时快照。"""
    values = {"system_config.json": {"Language": "new"}, "plugin_configs.json": {"PluginA": {}},
              "plugin_data.json": {"PluginA": [{"key": "new", "value": {"text": "value"}}]}}
    service, plugin, _systems, _configs, _payload, _events = _logical_restore_fixture(tmp_path, monkeypatch, values)
    references = {}
    original_read = manifest_module.ManifestService.read_json

    class PayloadObject(dict):
        """允许直接观察原始 JSON 容器的存活期。"""

    def read_json(path):
        value = original_read(path)
        if path.name in values:
            value = PayloadObject(value)
            references[path.name] = weakref.ref(value)
        return value

    original_restore_data = service._restore_plugin_data

    def restore_data(plan, ids):
        assert references["plugin_data.json"]() is None
        assert references["system_config.json"]() is None
        assert references["plugin_configs.json"]() is None
        return original_restore_data(plan, ids)

    monkeypatch.setattr(manifest_module.ManifestService, "read_json", read_json)
    monkeypatch.setattr(service, "_restore_plugin_data", restore_data)
    selection = backup_model.RestoreSelection(mp_settings=True, plugin_settings=True, plugin_data=True)
    result = service.restore_logical("backup-plan", selection, ["PluginA"])
    assert result["restored"]["plugin_data"] == 1
    assert plugin.plugin_records["PluginA"] == {"new": {"text": "value"}}
    assert all(reference() is None for reference in references.values())


@pytest.mark.parametrize("method", ["_restore_system_settings", "_restore_plugin_settings", "_restore_plugin_data", "_restore_plugin_files"])
def test_planned_restore_compensates_each_modified_scope(tmp_path, monkeypatch, method):
    """各阶段实际写入后失败仍按 modified_scopes 精确补偿，保留两层数据恢复。"""
    values = {"system_config.json": {"Language": "new", "Added": True},
              "plugin_configs.json": {"PluginA": {"mode": "new"}},
              "plugin_data.json": {"PluginA": [{"key": "new", "value": 9}]}}
    service, plugin, system_values, configs, _payload, events = _logical_restore_fixture(tmp_path, monkeypatch, values, files=True)
    original = getattr(service, method)

    def fail_after_write(*args):
        original(*args)
        raise restore_module.RestoreServiceError("injected after write")

    monkeypatch.setattr(service, method, fail_after_write)
    selection = backup_model.RestoreSelection(mp_settings=True, plugin_settings=True, plugin_data=True, plugin_files=True)
    with pytest.raises(restore_module.RestoreServiceError, match="injected after write"):
        service.restore_logical("backup-plan", selection, ["PluginA", "PluginB"])
    assert system_values == {"UserInstalledPlugins": ["PluginA", "PluginB"], "Language": "old"}
    assert configs == {"PluginA": {"mode": "old"}, "PluginB": {"mode": "kept"}}
    assert plugin.plugin_records == {"PluginA": {"old": 1}, "PluginB": {"kept": 2}}
    for plugin_id in ("PluginA", "PluginB"):
        assert (plugin.get_data_path(plugin_id) / "state.txt").read_text(encoding="utf-8") == f"old-{plugin_id}"
    assert events == ["host", "stop", "emergency", "reload"]


@pytest.mark.parametrize("format_version", [2, 3])
def test_review_export_rejects_unlisted_files_and_preserves_old_packages(tmp_path, format_version):
    plugin = _Plugin(tmp_path)
    service = backup_module.BackupService(plugin, _service_settings(tmp_path))
    manifest = service.create_backup(backup_model.BackupScope(plugin_settings=True))
    folder = service.get_backup_path(manifest["backup_id"])
    public = manifest_module.ManifestService.read_json(folder / "manifest.public.json")
    public["format_version"] = format_version
    manifest_module.ManifestService.write_json(folder / "manifest.public.json", public)
    paths = [item.relative_to(folder) for item in folder.rglob("*")
             if item.is_file() and item.name != "checksums.sha256"]
    manifest_module.ManifestService.write_checksums(folder, paths)
    archive, _ = service.create_export_archive(manifest["backup_id"])
    assert archive.is_file()
    archive.unlink()
    (folder / "extra.txt").write_text("SYNTHETIC-UNLISTED", encoding="utf-8")
    with pytest.raises(manifest_module.ManifestError, match="未校验"):
        service.verify_backup(manifest["backup_id"])
    with pytest.raises(manifest_module.ManifestError, match="未校验"):
        service.create_export_archive(manifest["backup_id"])
    assert not list(folder.parent.glob(".backupcenter-export-*"))


def test_review_export_uses_verified_list_when_file_appears_later(tmp_path, monkeypatch):
    service = backup_module.BackupService(_Plugin(tmp_path), _service_settings(tmp_path))
    manifest = service.create_backup(backup_model.BackupScope(plugin_settings=True))
    original = manifest_module.ManifestService.verify_checksums

    def verify_then_add(root):
        result = original(root)
        (root / "late.txt").write_text("LATE-SYNTHETIC", encoding="utf-8")
        return result

    monkeypatch.setattr(manifest_module.ManifestService, "verify_checksums", verify_then_add)
    archive_path, _ = service.create_export_archive(manifest["backup_id"])
    with zipfile.ZipFile(archive_path) as archive:
        assert not any(name.endswith("/late.txt") for name in archive.namelist())
    archive_path.unlink()


@pytest.mark.parametrize("link_kind", ["symlink", "reparse"])
def test_review_package_rejects_links_before_opening(tmp_path, monkeypatch, link_kind):
    import stat

    path = tmp_path / "payload.zip"
    path.write_text("fixture", encoding="utf-8")
    original = Path.lstat

    def lstat(item, *args, **kwargs):
        if item == path:
            return SimpleNamespace(
                st_mode=stat.S_IFLNK if link_kind == "symlink" else stat.S_IFREG,
                st_file_attributes=1024 if link_kind == "reparse" else 0,
            )
        return original(item, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(manifest_module.stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024, raising=False)
    with pytest.raises(manifest_module.ManifestError, match="链接|重解析"):
        manifest_module.ManifestService.checked_path(tmp_path, "payload.zip")


@pytest.mark.parametrize("message", [
    {"outer": [{"PASSWORD": "SYNTHETIC-SENSITIVE"}], "status": "failed"},
    '{"password":"SYNTHETIC-SENSITIVE","token":"SYNTHETIC-SENSITIVE"}',
    'error: "password": "SYNTHETIC-SENSITIVE with spaces", operation failed',
    "error: 'api_key': 'SYNTHETIC-SENSITIVE', operation failed",
    "Authorization: Bearer SYNTHETIC-SENSITIVE",
    "Cookie: session=SYNTHETIC-SENSITIVE",
    "Cookie: a=ordinary; csrf=SYNTHETIC-SENSITIVE; other=value",
    "https://name:SYNTHETIC-SENSITIVE@example.invalid?q=ok",
    "https://example.invalid?token=SYNTHETIC-SENSITIVE&ok=yes",
])
def test_review_log_redaction_reaches_both_sinks_and_old_records(tmp_path, monkeypatch, message):
    captured = []
    monkeypatch.setattr(operation_log_module.logger, "error", captured.append)
    plugin = _Plugin(tmp_path)
    service = operation_log_module.OperationLogService(plugin)
    record = service.record(
        "manual_backup", "failure", operation_log_module.datetime.now(operation_log_module.timezone.utc),
        10, message,
    )
    assert "SYNTHETIC-SENSITIVE" not in record["message"]
    assert "SYNTHETIC-SENSITIVE" not in json.dumps(plugin.records["operation_logs"])
    assert captured and "SYNTHETIC-SENSITIVE" not in captured[0]
    plugin.records["operation_logs"][0]["message"] = message
    assert "SYNTHETIC-SENSITIVE" not in service.list_logs()[0]["message"]
    assert service.sanitize_message("普通错误 failed") == "普通错误 failed"


@pytest.mark.parametrize("deleter", [None, lambda key: False])
def test_review_missing_or_failed_system_delete_is_reported(deleter):
    host = restore_module.HostAdapter(SimpleNamespace(systemconfig=SimpleNamespace(delete=deleter)))
    with pytest.raises(restore_module.RestoreServiceError, match="删除"):
        host.delete_system_setting("new-key")


def test_review_new_system_key_preflight_precedes_any_side_effect(tmp_path, monkeypatch):
    plugin = SimpleNamespace(systemconfig=SimpleNamespace(all=lambda: {"known": 1}))
    service = restore_module.RestoreService(plugin, SimpleNamespace())
    payload = restore_module.RestorePayloadPlan(tmp_path, {"new": 2}, None, False, (), ())
    state = restore_module.RestoreTransaction(payload=payload)
    calls = []
    monkeypatch.setattr(service, "_create_host_database_backup", lambda: calls.append("backup"))
    with pytest.raises(restore_module.RestoreServiceError, match="新增配置键"):
        service._prepare_restore_transaction(state, backup_model.RestoreSelection(mp_settings=True), [])
    assert calls == []
    assert state.modified_scopes == set()


@pytest.mark.parametrize("rollback_failed", [True, False])
def test_review_rollback_material_survives_only_failed_compensation(tmp_path, monkeypatch, rollback_failed):
    service = restore_module.RestoreService(SimpleNamespace(), SimpleNamespace())
    rollback_root = tmp_path / ".restore-rollback-fixture"
    payload = tmp_path / "payload"
    payload.mkdir()
    manifest_module.ManifestService.write_json(payload / "manifest.json", {})
    monkeypatch.setattr(service, "_check_restore_request", lambda *_args: ("backup-fixture", {}, []))

    @contextmanager
    def payload_directory(*_args, **_kwargs):
        yield payload

    monkeypatch.setattr(service, "_payload_directory", payload_directory)
    monkeypatch.setattr(service, "_verify_private_manifest", lambda *_args: None)
    monkeypatch.setattr(restore_module.RestorePayloadReader, "load", lambda *_args: None)

    def prepare(state, *_args):
        rollback_root.mkdir()
        (rollback_root / "old.txt").write_text("OLD-STATE", encoding="utf-8")
        state.rollback_root = rollback_root
        state.file_snapshots = {"PluginA": rollback_root}
        state.result = {"emergency_backup_id": "backup-rescue"}
        state.modified_scopes.add("files")

    def fail(*_args):
        raise RuntimeError("injected write failure")

    monkeypatch.setattr(service, "_prepare_restore_transaction", prepare)
    monkeypatch.setattr(service, "_apply_restore_plan", fail)
    monkeypatch.setattr(service, "_rollback_restore_state",
                        lambda **_kwargs: ["插件目录"] if rollback_failed else [])
    with pytest.raises(restore_module.RestoreServiceError, match="backup-rescue"):
        service.restore_logical("backup-fixture", backup_model.RestoreSelection(mp_settings=True), [])
    assert rollback_root.exists() == rollback_failed
    if rollback_failed:
        assert (rollback_root / "old.txt").read_text(encoding="utf-8") == "OLD-STATE"


def test_review_backup_captures_password_once_per_operation(tmp_path, monkeypatch):
    plugin = _Plugin(tmp_path)
    plugin._operation_lock = RLock()
    plugin._operation_log_service = operation_log_module.OperationLogService(plugin)
    current = {"password": "old-synthetic", "reads": 0}

    def password():
        current["reads"] += 1
        return current["password"]

    def create(scope, **kwargs):
        current["password"] = "new-synthetic"
        assert kwargs["password"] == "old-synthetic"
        return {"backup_id": "backup-password-snapshot"}

    plugin.get_backup_password = password
    plugin._backup_service = SimpleNamespace(create_backup=create)
    application = application_module.BackupApplicationService(plugin)
    payload = SimpleNamespace(
        target="plugin", plugin_ids=["PluginA"],
        selection=SimpleNamespace(model_dump=lambda: {"configuration": True, "data": True}),
    )
    application.create_backup(payload)
    assert current == {"password": "new-synthetic", "reads": 1}


def test_review_successful_delete_restores_absence():
    values = {"new": 2}
    plugin = SimpleNamespace(systemconfig=SimpleNamespace(delete=lambda key: values.pop(key, None)))
    service = restore_module.RestoreService(plugin, SimpleNamespace())
    service._rollback_system_settings({"new": (False, None)})
    assert "new" not in values
