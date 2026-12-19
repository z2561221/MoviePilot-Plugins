"""
DoubanCenter v3.1.0 - MoviePilot V3 本地插件
整合：榜单订阅 + 豆瓣时间 + 仪表盘双面板
"""
from pathlib import Path
from typing import Any, Optional

from app.plugins import _PluginBase
from app.schemas.types import EventType
from app.sdk.events import Event, eventmanager

from . import migration, utils
from .controller import api as api_controller
from .controller import schemas as api_schemas
from .model import rank as rank_model
from .model.config import (
    DEFAULT_CRON,
    DEFAULT_RSSHUB_DOMAIN,
    DEFAULT_WISH_CRON,
    GENRE_OPTIONS,
    REGION_OPTIONS,
    RESOLUTION_OPTIONS,
    default_config,
    normalize_rank_configs,
)
from .adapter.frontend_assets import federation_assets_path
from .model.notification_types import build_notification_types
from .model.runtime import RuntimeOwner
from .service import dashboard as dash
from .service import folio as _folio_module
from .service import lifecycle, observation_actions, rank_notifications, wish_sync
from .service import rank_pipeline as feed
from .service import scheduler as scheduler_service
from .service import webhook as webhook_service

folio = _folio_module


class DoubanCenter(RuntimeOwner, _PluginBase):
    """整合豆瓣榜单订阅、豆瓣时间和仪表盘的 MoviePilot 插件入口。"""

    plugin_name = "豆瓣中心"
    plugin_desc = "「未来道具研究所」出品 · EL PSY CONGROO！"
    plugin_icon = "https://raw.githubusercontent.com/z2561221/MoviePilot-Plugins/main/icons/doubancenter.png?v=3"
    plugin_color = "#16A34A"
    plugin_version = "3.1.0"
    plugin_author = "Kurisu"
    author_url = "https://github.com/z2561221"
    plugin_config_prefix = "doubancenter_"
    plugin_order = 14
    auth_level = 1

    @staticmethod
    def get_notification_types():
        """委托纯模型提供通知模板类型，兼容不支持结构化通知的旧宿主。"""
        return build_notification_types()

    def __init__(self, *args, **kwargs):
        """建立当前插件实例独享的配置和运行状态。"""
        super().__init__(*args, **kwargs)
        self._enabled = False
        self._cron = DEFAULT_CRON
        self._notify = False
        self._notification_type = "Plugin"
        self._proxy = False
        self._onlyonce = False
        self._rsshub_domain = DEFAULT_RSSHUB_DOMAIN
        self._rank_configs: dict[str, Any] = {}
        self._custom_ranks: list[dict[str, Any]] = []
        self._region_filters: list[str] = []
        self._genre_filters: list[str] = []
        self._resolution_filters: list[str] = []
        self._custom_rss_addrs: list[str] = []
        self._folio_enabled = True
        self._folio_private = True
        self._folio_first = True
        self._folio_notify = False
        self._folio_exclude_live_tv = True
        self._folio_user = ""
        self._folio_exclude = ""
        self._folio_cookie = ""
        self._wish_enabled = False
        self._wish_cron = DEFAULT_WISH_CRON
        self._wish_user = ""
        self._wish_notify = False
        self._wish_onlyonce = False
        self._wish_max_pages = 1
        self._wish_days = 7
        self._dashboard_rank_keys: list[str] = []
        self._discovery_page_enabled = False
        self._blacklist_keywords = ""
        self._observe_days = 0
        self._observe_rank_keys: list[str] = []
        self._region_options = list(REGION_OPTIONS)
        self._genre_options = list(GENRE_OPTIONS)
        self._resolution_options = [dict(option) for option in RESOLUTION_OPTIONS]
        self._scheduler = None
        self._wait_process: Optional[dict[str, Any]] = None
        self._folio_repair_plans: dict[str, Any] = {}
        lifecycle.start(self)

    def init_plugin(self, config: dict = None):
        """根据插件配置初始化运行状态并触发一次性任务。"""
        self.stop_service()
        lifecycle.start(self)
        config = config or {}
        self._enabled = config.get("enabled", False)
        self._cron = config.get("cron") or DEFAULT_CRON
        self._notify = bool(config.get("notify", False))
        self._notification_type = rank_notifications.normalize_notification_type(config.get("notification_type"))
        self._proxy = config.get("proxy", False)
        self._onlyonce = config.get("onlyonce", False)
        self._rsshub_domain = utils.normalize_rss_domain(config.get("rsshub_domain") or DEFAULT_RSSHUB_DOMAIN)
        self._custom_ranks = rank_model.normalize_custom_ranks(config.get("custom_ranks"))
        effective_ranks = rank_model.effective_ranks(self._custom_ranks)
        self._rank_configs = normalize_rank_configs(config.get("rank_configs"), effective_ranks)
        self._region_filters = []
        self._genre_filters = []
        self._resolution_filters = []
        self._custom_rss_addrs = []
        self._folio_enabled = config.get("folio_enabled", True)
        self._folio_private = config.get("folio_private", True)
        self._folio_first = config.get("folio_first", True)
        self._folio_notify = config.get("folio_notify", False)
        self._folio_exclude_live_tv = config.get("folio_exclude_live_tv", True)
        self._folio_user = config.get("folio_user", "")
        self._folio_exclude = config.get("folio_exclude", "")
        self._folio_cookie = config.get("folio_cookie", "")
        self._wish_enabled = bool(config.get("wish_enabled", False))
        self._wish_cron = config.get("wish_cron") or DEFAULT_WISH_CRON
        self._wish_user = config.get("wish_user", "")
        self._wish_notify = bool(config.get("wish_notify", False))
        self._wish_onlyonce = bool(config.get("wish_onlyonce", False))
        self._wish_max_pages = max(1, int(config.get("wish_max_pages", 1) or 1))
        self._wish_days = max(0, int(config.get("wish_days", 7) or 7))
        valid_rank_keys = {str(rank.get("key") or "") for rank in effective_ranks}
        self._dashboard_rank_keys = [
            str(key) for key in (config.get("dashboard_rank_keys") or [])
            if str(key) in valid_rank_keys
        ][:6]
        self._discovery_page_enabled = bool(config.get("discovery_page_enabled", False))
        self._blacklist_keywords = config.get("blacklist_keywords") or ""
        self._observe_days = int(config.get("observe_days", 0) or 0)
        self._observe_rank_keys = config.get("observe_rank_keys") if "observe_rank_keys" in config else feed.default_observe_rank_keys()
        if not isinstance(self._observe_rank_keys, list):
            self._observe_rank_keys = []
        self._observe_rank_keys = [
            str(key) for key in self._observe_rank_keys
            if str(key) in valid_rank_keys
        ]
        current_config = self.__current_config()
        if config and (set(config) != set(current_config) or config != current_config):
            self.__update_config()
        migration.migrate_plugin_media_identity(
            self,
            rank_keys=[rank.get("key") for rank in effective_ranks],
            custom_rank_sources=[rank.get("route") for rank in self._custom_ranks],
        )
        migration.normalize_legacy_subscribe_usernames()
        dash.maintain_records(self)
        if self._onlyonce:
            self._onlyonce = False
            self.__update_config()
            # 立即运行先刷新 RSS 榜单，再按当前配置执行订阅。
            feed.run_once(self)
        if self._wish_onlyonce:
            self._wish_onlyonce = False
            self.__update_config()
            wish_sync.run_wish_scheduled(self)

    def __run_all(self):
        feed.run_scheduled(self)

    def __run_wish(self):
        wish_sync.run_wish_scheduled(self)

    def __current_config(self):
        """返回当前有效配置快照，用于清理旧字段。"""
        return {
            "enabled": self._enabled,
            "cron": self._cron,
            "notify": self._notify,
            "notification_type": self._notification_type,
            "proxy": self._proxy,
            "onlyonce": self._onlyonce,
            "rsshub_domain": self._rsshub_domain,
            "rank_configs": self._rank_configs,
            "custom_ranks": self._custom_ranks,
            "region_filters": [],
            "genre_filters": [],
            "resolution_filters": [],
            "custom_rss_addrs": "",
            "folio_enabled": self._folio_enabled,
            "folio_private": self._folio_private,
            "folio_first": self._folio_first,
            "folio_notify": self._folio_notify,
            "folio_exclude_live_tv": self._folio_exclude_live_tv,
            "folio_user": self._folio_user,
            "folio_exclude": self._folio_exclude,
            "folio_cookie": self._folio_cookie,
            "wish_enabled": self._wish_enabled,
            "wish_cron": self._wish_cron,
            "wish_user": self._wish_user,
            "wish_notify": self._wish_notify,
            "wish_onlyonce": self._wish_onlyonce,
            "wish_max_pages": self._wish_max_pages,
            "wish_days": self._wish_days,
            "dashboard_rank_keys": self._dashboard_rank_keys,
            "discovery_page_enabled": self._discovery_page_enabled,
            "blacklist_keywords": self._blacklist_keywords,
            "observe_days": self._observe_days,
            "observe_rank_keys": self._observe_rank_keys,
        }

    def __update_config(self):
        self.update_config(self.__current_config())

    def persist_config(self):
        """通过公开入口保存当前完整配置。"""
        self.__update_config()

    def get_widgets(self):
        """返回只读桌面小组件目录。"""
        from .widgets import get_widgets
        return get_widgets()

    def get_widget_data(self, key="", **kwargs):
        """返回已有状态快照，不启动后台业务。"""
        from .widgets import get_widget_data
        return get_widget_data(self, key)

    def get_state(self) -> bool:
        """返回插件当前启用状态。"""
        return self._enabled

    @staticmethod
    def get_command() -> list[dict[str, Any]]:
        """返回插件命令列表。"""
        return []

    @staticmethod
    def get_agent_tools() -> list[type]:
        """返回插件提供的 Agent 工具列表。"""
        return []

    def get_api(self) -> list[dict[str, Any]]:
        """返回插件对外开放的 API 路由定义。"""
        return api_controller.get_api(self)

    def api_folio_data(self, raw: bool = False, all_months: bool = False):
        """返回豆瓣时间数据。"""
        return api_controller.api_folio_data(self, raw=raw, all_months=all_months)

    def api_folio_repair_preview(self, request: api_schemas.FolioRepairPreviewRequest):
        """预览观影档案的分季身份修正。"""
        return api_controller.api_folio_repair_preview(self, request)

    def api_folio_repair_apply(self, request: api_schemas.FolioRepairApplyRequest):
        """应用当前实例已核验的档案修正预览。"""
        return api_controller.api_folio_repair_apply(self, request)

    def api_repair_folio_posters(self):
        """修复豆瓣时间线历史海报。"""
        return api_controller.api_repair_folio_posters(self)

    def api_overview(self):
        """返回插件总览数据。"""
        return api_controller.api_overview(self)

    def api_config(self):
        """返回前端配置选项和当前配置。"""
        return api_controller.api_config(self)

    def api_rank_history(self, scope: str = "dashboard", limit: int = 0):
        """返回榜单历史快照。"""
        return api_controller.api_rank_history(self, scope=scope, limit=limit)

    def api_resolve_media(
        self,
        media_type=None,
        title="",
        year="",
        tmdb_id=None,
        bangumi_id=None,
        media_source=None,
        media_id=None,
        season: Optional[int] = None,
    ):
        """根据标题、年份和外部 ID 解析媒体信息。"""
        return api_controller.api_resolve_media(
            self,
            media_type,
            title,
            year,
            tmdb_id=tmdb_id,
            bangumi_id=bangumi_id,
            media_source=media_source,
            media_id=media_id,
            season=season,
        )

    def api_subscribe(
        self,
        tmdb_id=None,
        media_type=None,
        title="",
        year="",
        bangumi_id=None,
        media_source=None,
        media_id=None,
        rank_key="",
        rank_name="",
        source_link="",
        season: Optional[int] = None,
    ):
        """根据前端请求创建媒体订阅。"""
        return api_controller.api_subscribe(
            self,
            tmdb_id,
            media_type,
            title,
            year,
            bangumi_id=bangumi_id,
            media_source=media_source,
            media_id=media_id,
            rank_key=rank_key,
            rank_name=rank_name,
            source_link=source_link,
            season=season,
        )

    def api_refresh_rss(self):
        """立即刷新 RSS 榜单并执行订阅检查。"""
        return api_controller.api_refresh_rss(self)

    def api_stats(self):
        """返回插件统计数据。"""
        return api_controller.api_stats(self)

    def api_subscribe_history(self, page=1, page_size=20):
        """分页返回订阅历史记录。"""
        return api_controller.api_subscribe_history(self, page=page, page_size=page_size)

    def api_pending_observations(self):
        """返回待观察的媒体记录。"""
        return api_controller.api_pending_observations(self)

    def api_anti_cheat_logs(self):
        """返回反作弊拦截日志。"""
        return api_controller.api_anti_cheat_logs(self)

    def api_delete_subscribe_history(
        self,
        time="",
        title="",
        tmdbid=None,
        media_source=None,
        media_id=None,
    ):
        """删除指定订阅历史记录。"""
        return api_controller.api_delete_subscribe_history(
            self,
            time=time,
            title=title,
            tmdbid=tmdbid,
            media_source=media_source,
            media_id=media_id,
        )

    def api_delete_observation(self, unique="", rank_key="", title=""):
        """删除指定观察记录。"""
        return api_controller.api_delete_observation(self, unique=unique, rank_key=rank_key, title=title)

    def api_promote_observation(self, unique: str = "", rank_key: str = "", title: str = ""):
        """提前订阅并收束指定观察记录。"""
        return api_controller.api_promote_observation(self, unique=unique, rank_key=rank_key, title=title)

    def api_blacklist_observation(self, unique: str = "", rank_key: str = "", title: str = "", keyword: str = ""):
        """将关键词加入黑名单并归档指定观察记录。"""
        return api_controller.api_blacklist_observation(self, unique=unique, rank_key=rank_key, title=title, keyword=keyword)

    def api_delete_anti_cheat_log(self, time="", title="", reason=""):
        """删除指定反作弊日志。"""
        return api_controller.api_delete_anti_cheat_log(self, time=time, title=title, reason=reason)

    def api_archive_records(self, page=1, page_size=20):
        """分页返回订阅归档记录。"""
        return api_controller.api_archive_records(self, page=page, page_size=page_size)

    def api_restore_archive(self, archive_id=""):
        """恢复指定订阅归档记录。"""
        return api_controller.api_restore_archive(self, archive_id=archive_id)

    def api_delete_archive(self, archive_id=""):
        """删除指定订阅归档记录。"""
        return api_controller.api_delete_archive(self, archive_id=archive_id)

    def get_service(self) -> list[dict[str, Any]]:
        """返回插件定时服务定义。"""
        return scheduler_service.get_services(self, self.__run_all, self.__run_wish)

    @staticmethod
    def get_render_mode() -> tuple[str, str]:
        """按已发布构建内容选择联邦入口，旧清单兼容原资源路径。"""
        return "vue", federation_assets_path(Path(__file__).resolve().parent)

    def get_sidebar_nav(self) -> list[dict[str, Any]]:
        """返回主界面发现分区的豆瓣中心全页入口。"""
        if not self.get_state() or not self._discovery_page_enabled:
            return []
        return [
            {
                "nav_key": "main",
                "title": "豆瓣中心",
                "icon": "mdi-book-open-page-variant-outline",
                "section": "discovery",
                "permission": "discovery",
                "order": 20,
            }
        ]

    def get_form(self) -> tuple[Optional[list[dict]], dict[str, Any]]:
        """返回 Vue 模式下的默认配置模型。"""
        return None, default_config()

    def get_page(self) -> Optional[list[dict]]:
        """返回插件详情页结构，Vue 模式下由前端远程组件渲染。"""
        return None

    def get_dashboard(self, key: str, **kwargs) -> Optional[tuple[dict[str, Any], dict[str, Any], list[dict]]]:
        """返回指定仪表盘组件数据。"""
        return dash.get_dashboard(self, key, **kwargs)

    def stop_service(self):
        """停止插件后台定时服务。"""
        lifecycle.stop(self)
        scheduler_service.stop_scheduler(self)

    @eventmanager.register(EventType.MessageAction)
    def handle_observation_action(self, event: Event):
        """仅处理当前实例发出的观察通知按钮。"""
        return observation_actions.handle_callback(self, event)

    @eventmanager.register(EventType.WebhookMessage)
    def sync_log(self, event: Event, played: bool = False):
        """处理媒体库同步完成的 Webhook 日志。"""
        webhook_service.handle_sync_log(self, event=event, played=played)

    @eventmanager.register(EventType.WebhookMessage)
    def sync_played(self, event: Event):
        """处理媒体库已播放同步 Webhook。"""
        webhook_service.handle_sync_played(self, event=event, sync_log=self.sync_log)
