"""封装宿主配置、插件实例与运行管理的兼容调用，不决定备份恢复策略。"""

from pathlib import Path
from typing import Any

from ..model.backup import BackupServiceError
from ..model.restore import RestoreServiceError


class HostAdapter:
    """为服务提供宿主公开接口与已登记的精确兼容入口。"""

    def __init__(self, plugin: Any, settings: Any = None) -> None:
        """绑定当前插件实例及目录回退所需的设置。"""
        self.plugin = plugin
        self.settings = settings

    @staticmethod
    def manager() -> Any:
        """取得当前宿主稳定 SDK 插件管理器，允许测试替换宿主模块。"""
        from app.sdk.plugin.manager import PluginManager

        return PluginManager()

    @classmethod
    def plugin_instances(cls) -> dict:
        """读取真实实例目录，旧宿主缺少接口时回退，读取失败时拒绝继续。"""
        try:
            getter = getattr(cls.manager(), "get_plugin_instances", None)
            if not callable(getter):
                return {}
            instances = getter()
            if not isinstance(instances, dict):
                raise BackupServiceError("无法核对插件实例目录")
            return instances
        except ImportError:
            return {}
        except BackupServiceError:
            raise
        except Exception as error:
            raise BackupServiceError("读取插件实例目录失败，未执行备份或恢复") from error

    @classmethod
    def plugin_names(cls, plugin_ids: list[str]) -> dict[str, str]:
        """读取指定实例的显示名称，缺失时保留稳定插件标识。"""
        manager = cls.manager()
        names = {}
        for plugin_id in plugin_ids:
            name = manager.get_plugin_attr(plugin_id, "plugin_name")
            if not name:
                name = getattr(manager.plugins.get(plugin_id), "plugin_name", None)
            names[plugin_id] = str(name or plugin_id)
        return names

    def system_settings(self) -> dict:
        """读取宿主系统配置快照，兼容未提供全量入口的旧宿主。"""
        getter = getattr(self.plugin.systemconfig, "all", None)
        return getter() if callable(getter) else {}

    def system_setting(self, key: Any) -> Any:
        """通过宿主配置接口读取单个枚举键。"""
        return self.plugin.systemconfig.get(key)

    def write_system_setting(self, key: str, value: Any) -> None:
        """逐项提交宿主系统配置，不承诺跨键事务。"""
        self.plugin.systemconfig.set(key, value)

    def require_system_setting_deletion(self) -> None:
        """恢复新增键前确认宿主具备删除入口。"""
        if not callable(getattr(self.plugin.systemconfig, "delete", None)):
            raise RestoreServiceError("宿主缺少系统配置删除接口，无法安全恢复新增配置键")

    def delete_system_setting(self, key: str) -> None:
        """删除系统键，入口缺失或显式失败必须进入补偿失败。"""
        self.require_system_setting_deletion()
        if self.plugin.systemconfig.delete(key) is False:
            raise RestoreServiceError("系统配置删除失败")

    def data_path(self, plugin_id: str) -> Path:
        """优先读取隔离实例目录，兼容关键字、位置参数与旧目录布局。"""
        getter = getattr(self.plugin, "get_data_path", None)
        if callable(getter):
            try:
                return Path(getter(plugin_id=plugin_id))
            except TypeError:
                try:
                    return Path(getter(plugin_id))
                except TypeError:
                    pass
        return Path(self.settings.PLUGIN_DATA_PATH) / plugin_id

    def plugin_config(self, plugin_id: str, fallback: dict | None = None) -> Any:
        """读取目标配置，兼容旧签名与系统配置快照回退。"""
        getter = getattr(self.plugin, "get_config", None)
        if callable(getter):
            try:
                value = getter(plugin_id=plugin_id)
            except TypeError:
                value = getter(plugin_id)
            if value is not None or fallback is None:
                return value
        config = self.system_settings() if fallback is None else fallback
        return config.get(f"plugin.{plugin_id}")

    def write_plugin_config(self, plugin_id: str, value: Any) -> None:
        """写入目标实例配置并检查显式失败，旧宿主回退系统键。"""
        updater = getattr(self.plugin, "update_config", None)
        if callable(updater):
            try:
                result = updater(value, plugin_id=plugin_id)
            except TypeError:
                result = updater(value, plugin_id)
            if result is False:
                raise RestoreServiceError(f"插件配置写入失败：{plugin_id}")
            return
        setter = getattr(self.plugin.systemconfig, "set", None)
        if not callable(setter):
            raise RestoreServiceError(f"插件配置写入入口不可用：{plugin_id}")
        setter(f"plugin.{plugin_id}", value)

    def delete_plugin_config(self, plugin_id: str) -> None:
        """删除原先不存在的目标配置，保留实例管理器与旧宿主回退。"""
        deleter = None
        try:
            deleter = getattr(self.manager(), "delete_plugin_config", None)
        except (AttributeError, ImportError, TypeError):
            pass
        if callable(deleter):
            result = deleter(plugin_id, force=True)
            if result is False:
                raise RestoreServiceError(f"插件配置删除失败：{plugin_id}")
            return
        deleter = getattr(self.plugin.systemconfig, "delete", None)
        if not callable(deleter):
            raise RestoreServiceError(f"插件配置删除入口不可用：{plugin_id}")
        deleter(f"plugin.{plugin_id}")

    def plugin_data(self, plugin_id: str) -> Any:
        """读取目标插件的全部公开数据行。"""
        return self.plugin.get_data(plugin_id=plugin_id)

    def delete_plugin_data(self, plugin_id: str, key: str) -> None:
        """通过公开接口删除目标插件单个数据键。"""
        self.plugin.del_data(key, plugin_id=plugin_id)

    def write_plugin_data(self, plugin_id: str, key: str, value: Any) -> None:
        """通过公开接口写入目标插件单个数据键。"""
        self.plugin.save_data(key, value, plugin_id=plugin_id)

    @staticmethod
    def create_database_backup() -> str:
        """请求宿主数据库恢复点，只返回无路径制品名称。"""
        from app.sdk.database import create_backup

        try:
            artifact = create_backup()
        except Exception as error:
            raise RestoreServiceError("创建宿主管理的数据库恢复点失败") from error
        name = getattr(artifact, "name", None)
        if not name:
            raise RestoreServiceError("宿主数据库恢复点缺少制品名")
        return str(name)

    @staticmethod
    def is_running(manager: Any, plugin_id: str) -> bool:
        """读取管理器中的目标运行状态。"""
        return plugin_id in manager.running_plugins

    @staticmethod
    def stop(manager: Any, plugin_id: str) -> None:
        """请求管理器停止一个目标插件。"""
        manager.stop(plugin_id)

    @staticmethod
    def reload(manager: Any, plugin_id: str) -> Any:
        """请求管理器重载目标插件并返回原始状态。"""
        return manager.reload_plugin(plugin_id)

    @staticmethod
    def refresh_registrations(plugin_id: str) -> None:
        """使用已登记兼容入口刷新动态 API、命令与任务绑定。"""
        from app.application.plugin.management import refresh_plugin_registrations

        refresh_plugin_registrations(plugin_id)
