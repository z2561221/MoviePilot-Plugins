"""Agent榜单中心插件入口。"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type

from app.plugins import _PluginBase
from app.schemas.types import EventType
from app.sdk.events import Event, eventmanager

from .controller.api import build_api_routes, config_response, status_response
from .model.config import default_config
from .adapter.frontend_assets import federation_assets_path
from .service.lifecycle import build_services, initialize_plugin, stop_plugin


class AgentRank(_PluginBase):
    """根据用户订阅与发现候选生成 Agent 个性化榜单。"""

    plugin_name = "Agent榜单中心"
    plugin_desc = "「未来道具研究所」出品 · EL PSY CONGROO！"
    plugin_icon = "https://raw.githubusercontent.com/z2561221/MoviePilot-Plugins/main/icons/agentrank.png?v=3"
    plugin_color = "#7C3AED"
    plugin_version = "3.1.0"
    plugin_label = "智能推荐,发现"
    plugin_author = "Kurisu"
    author_url = "https://github.com/z2561221"
    plugin_config_prefix = "agentrank_"
    plugin_order = 30
    auth_level = 1

    _enabled = False
    _config: Dict[str, Any] = {}
    _runtime: Any = None
    _repository: Any = None
    _playback_service: Any = None
    _emby_access: Any = None
    _enablement: Dict[str, Any] = {}
    _migration_status: Dict[str, Any] = {}
    _data_lifecycle: Any = None
    _data_lifecycle_status: Dict[str, Any] = {}
    _feedback_queue: Any = None
    _feedback_understanding: Any = None
    _feedback_response: Any = None
    _memory_projection: Any = None
    _conversation: Any = None
    _pending_center: Any = None
    _attribution_service: Any = None

    def init_plugin(self, config: dict = None) -> None:
        """初始化插件配置与运行状态。"""
        initialize_plugin(self, config)

    def get_widgets(self):
        """返回只读桌面小组件目录。"""
        from .widgets import get_widgets
        return get_widgets()

    def get_widget_data(self, key="", **kwargs):
        """返回已有状态快照，不启动后台业务。"""
        from .widgets import get_widget_data
        return get_widget_data(self, key)

    def get_state(self) -> bool:
        """返回插件启用状态。"""
        return self._enabled

    @eventmanager.register(EventType.MessageAction)
    def message_action(self, event: Event) -> None:
        """转发属于当前实例的 Telegram 榜单、待办和运行重试回调。"""
        if not self.get_state():
            return
        event_data = event.event_data or {}
        if event_data.get("plugin_id") != self.__class__.__name__:
            return
        runtime = getattr(self, "_runtime", None)
        retry = getattr(runtime, "retry_service", None)
        if retry is not None and retry.handle_callback(event_data):
            return
        interaction = getattr(runtime, "interaction_service", None)
        if interaction is not None:
            interaction.handle_callback(event_data)

    @staticmethod
    def get_command() -> List[Dict[str, Any]]:
        """返回插件命令列表。"""
        return []

    @staticmethod
    def get_notification_types():
        """返回与配置和运行状态无关的静态通知类型声明。"""
        from .model.notification_types import build_notification_types

        return build_notification_types()

    @staticmethod
    def get_render_mode() -> Tuple[str, str]:
        """声明插件使用 Vue 联邦组件渲染。"""
        return "vue", federation_assets_path(Path(__file__).resolve().parent)

    def get_sidebar_nav(self) -> List[Dict[str, Any]]:
        """返回主界面发现分区的全页入口。"""
        if not self.get_state() or not self._config.get("discovery_page_enabled", True):
            return []
        return [
            {
                "nav_key": "main",
                "title": "Agent榜单中心",
                "icon": "mdi-brain",
                "section": "discovery",
                "permission": "discovery",
                "order": 30,
            }
        ]

    def get_api(self) -> List[Dict[str, Any]]:
        """返回插件 API 路由。"""
        return build_api_routes(self)

    def api_status(self) -> Dict[str, Any]:
        """返回插件骨架运行状态。"""
        return status_response(self)

    def api_config(self) -> Dict[str, Any]:
        """返回插件当前配置与默认配置。"""
        return config_response(self)

    def get_form(self) -> Tuple[List[dict], Dict[str, Any]]:
        """返回 Vue 配置组件使用的初始模型。"""
        return [], dict(self._config or default_config())

    def get_page(self) -> List[dict]:
        """返回 Vue 详情组件占位页面。"""
        return []

    def get_dashboard_meta(self) -> Optional[List[Dict[str, str]]]:
        """返回插件仪表板元信息。"""
        return [{"key": "main", "name": "推荐榜单"}]

    def get_dashboard(
        self, key: str = "main", **kwargs: Any
    ) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], None]]:
        """返回 Vue 仪表板布局声明。"""
        return (
            {"cols": 12, "md": 6},
            {
                "title": "Agent榜单中心",
                "subtitle": "个性化推荐 Top 5",
                "refresh": 0,
                "border": False,
            },
            None,
        )

    def get_service(self) -> List[Dict[str, Any]]:
        """返回后台服务列表。"""
        return build_services(self)

    @staticmethod
    def get_agent_tools() -> List[Type]:
        """内部工具仅由受限 Agent 注入上下文后使用，不向普通聊天注册。"""
        return []

    def stop_service(self) -> None:
        """停止插件后台服务。"""
        stop_plugin(self)
