"""
DownloadManagerLocal v3.3.19 - MoviePilot V3 本地插件
基于官方自动转移做种 v1.10.3，整合 IYUU 自动辅种，支持转移后自动重命名 + 打站点标签
"""
from threading import Event as ThreadEvent
import threading
from pathlib import Path
from typing import Any, List, Dict, Tuple, Optional

from app.plugins import _PluginBase
from app.schemas import ServiceInfo
from app.schemas.types import EventType
from app.sdk.events import eventmanager, Event
from app.sdk.logging import logger
from app.sdk.media import MetaBase

from .adapter.moviepilot import get_downloader_service
from .model.state import SEED_RECHECK_QUEUE_KEY
from .model.frontend_assets import federation_assets_path
from .utils.config import build_plugin_config_defaults, is_plugin_active, is_transfer_active
from .utils.path import convert_save_path
from .utils.torrent_adapter import get_hash, get_label, get_category, get_save_path, get_torrent_size
from .api import api_downloaders as _api_downloaders, api_sites as _api_sites, api_rename_history as _api_rename_history, api_delete_rename_history as _api_delete_rename_history, api_recovery_torrent as _api_recovery_torrent, api_retry_renames as _api_retry_renames, api_retry_rename as _api_retry_rename, api_diagnostics as _api_diagnostics, api_overview as _api_overview, api_rename_archive as _api_rename_archive, api_restore_rename_archive as _api_restore_rename_archive, api_delete_rename_archive as _api_delete_rename_archive
from .service.rename import rename_torrent as _rename_torrent_impl, format_torrent_name as _format_torrent_name_impl, save_rename_record as _save_rename_record_impl, get_failed_rename_hashes as _get_failed_rename_hashes_impl, retry_failed_renames as _retry_failed_renames_impl, retry_rename_by_hash as _retry_rename_by_hash_impl, rename_iyuu_torrent_by_source_record as _rename_iyuu_torrent_by_source_record_impl
from .service.archive import record_rename_failure as _record_rename_failure_impl, clear_rename_retry_state as _clear_rename_retry_state_impl, is_rename_archived as _is_rename_archived_impl, list_rename_archive as _list_rename_archive_impl, restore_rename_archive as _restore_rename_archive_impl, delete_rename_archive as _delete_rename_archive_impl, rename_archive_stats as _rename_archive_stats_impl
from .service.diagnostics import build_diagnostics as _build_diagnostics_impl
from .service.site_tag import tag_torrent as _tag_torrent_impl, find_site_by_domain as _find_site_by_domain_impl
from .service.recheck import load_seed_recheck_queue as _load_seed_recheck_queue_impl, save_seed_recheck_queue as _save_seed_recheck_queue_impl, register_seed_recheck as _register_seed_recheck_impl, ensure_seed_recheck_worker as _ensure_seed_recheck_worker_impl, stop_seed_recheck_worker as _stop_seed_recheck_worker_impl, seed_recheck_loop as _seed_recheck_loop_impl, process_seed_recheck_once as _process_seed_recheck_once_impl, seed_should_remove_missing as _seed_should_remove_missing_impl, seed_is_checking as _seed_is_checking_impl, seed_is_ready as _seed_is_ready_impl, seed_is_error as _seed_is_error_impl, seed_is_timeout as _seed_is_timeout_impl, run_recheck_cycle as _check_recheck_impl, sweep_paused_seed_tasks as _sweep_paused_seed_tasks_impl, can_seed_paused_torrent as _can_seeding_impl
from .service.transfer import validate_config as _validate_config_impl, download_torrent as _download_impl, post_transfer_process as _post_transfer_process_impl, transfer as _transfer_impl, fallback_transfer as _fallback_transfer_impl, delayed_transfer as _delayed_transfer_impl, retry_pending_renames as _retry_pending_renames_impl
from .service.iyuu import iyuu_service_infos as _iyuu_service_infos_impl, iyuu_auto_service_info as _iyuu_auto_service_info_impl, iyuu_seed_torrents as _iyuu_seed_torrents_impl, iyuu_download_torrent as _iyuu_download_torrent_impl, iyuu_download as _iyuu_download_impl, iyuu_get_download_url as _iyuu_get_download_url_impl, iyuu_save_history as _iyuu_save_history_impl, append_iyuu_cache as _append_iyuu_cache_impl, trim_seed_cache as _trim_seed_cache_impl, custom_sites as _custom_sites_impl, update_iyuu_config as _update_iyuu_config_impl
from .controller.api import build_api_routes as _build_api_routes_impl
from .service.events import handle_download_added_event as _handle_download_added_event_impl, handle_transfer_complete_event as _handle_transfer_complete_event_impl
from .service.lifecycle import initialize_plugin as _initialize_plugin_impl, stop_plugin_service as _stop_plugin_service_impl
from .service.coordination import operation_stopped
from .service.scheduler import build_plugin_services as _build_plugin_services_impl
from .service.cleanup import handle_sync_delete_by_hash_event as _handle_sync_delete_by_hash_event_impl, handle_webhook_message_event as _handle_webhook_message_event_impl, handle_plugin_action_event as _handle_plugin_action_event_impl
from .service.speed_notification import handle_speed_message_action_event as _handle_speed_message_action_event_impl
from .service.speed_monitor import scan_speed_monitor as _scan_speed_monitor_impl
from .service.upload_limiter import run_upload_limit_cycle as _run_upload_limit_cycle_impl
from .service.auto_delete import runtime_of as _auto_delete_runtime_of
from .service.tag_completion import run_tag_completion_task as _run_tag_completion_task_impl

class DownloadManagerLocal(_PluginBase):
    """下载中心插件入口，负责声明 MoviePilot 契约并委托 service 层执行。"""
    # 插件名称
    plugin_name = "下载中心"
    # 插件描述
    plugin_desc = "「未来道具研究所」出品 · EL PSY CONGROO！"
    # 插件图标
    plugin_icon = "download.png"
    # 插件颜色
    plugin_color = "#4CAF50"
    # 插件版本
    plugin_version = "3.3.25"
    # 插件作者
    plugin_author = "Kurisu"
    # 作者主页
    author_url = "https://github.com/z2561221"
    # 插件配置项ID前缀
    plugin_config_prefix = "downloadmanagerlocal_"
    # 加载顺序
    plugin_order = 18
    # 可使用的用户级别
    auth_level = 2

    # 私有属性
    _scheduler = None
    _speed_monitor_thread = None
    _speed_monitor_stop_event = None
    _speed_monitor_worker_lock = None
    _upload_limit_thread = None
    _upload_limit_stop_event = None
    _upload_limit_wake_event = None
    _upload_limit_worker_lock = None
    _upload_limit_restart_pending = False
    _upload_limit_cycle_lock = None
    _upload_limit_state = None
    _upload_limit_state_error = ""

    # ── 转移做种配置 ──
    _enabled = False
    _transfer_enabled = True
    _delay_minutes = 25
    _transfer_fallback_enabled = True
    _transfer_fallback_interval_minutes = 60
    _onlyonce = False
    _fromdownloader = None
    _todownloader = None
    _frompath = None
    _topath = None
    _notify = False
    _nolabels = None
    _includelabels = None
    _includecategory = None
    _nopaths = None
    _deletesource = False
    _deleteduplicate = False
    _fromtorrentpath = None
    _transferemptylabel = False
    _add_torrent_tags = None
    _remainoldcat = False
    _remainoldtag = False
    _seed_autostart: bool = True
    _seed_skipverify: bool = False
    _seed_check_interval: int = 60
    _seed_max_wait_minutes: int = 120

    # ── 重命名配置 ──
    _rename_enabled: bool = True
    _rename_movie_format: str = "[ {{ title }}{% if year %} ({{ year }}){% endif %} ] - {{original_name}}"
    _rename_tv_format: str = "[ {{ title }}{% if year %} ({{ year }}){% endif %}{% if season_episode %} - {{season_episode}}{% endif %} ] - {{original_name}}"
    _rename_exclude_dirs: str = ""

    # ── 站点标签配置 ──
    _tag_enabled: bool = True
    _tag_siteprefix: str = "🏠"
    _tag_tracker_mappings_str: str = ""

    # ── 上传限速配置 ──
    _upload_limit_enabled: bool = False
    _upload_limit_downloaders: Optional[list] = None
    _upload_limit_downloader_limits_kib: Optional[dict] = None
    _upload_limit_site_rules: Optional[dict] = None
    _upload_limit_grace_minutes: int = 30

    # ── IYUU 辅种配置 ──
    _iyuu_enabled: bool = False
    _iyuu_cron: str = ""
    _iyuu_onlyonce: bool = False
    _iyuu_token: str = ""
    _iyuu_downloaders: Optional[list] = None
    _iyuu_auto_downloader: str = ""
    _iyuu_sites: Optional[list] = None
    _iyuu_nolabels: str = ""
    _iyuu_nopaths: str = ""
    _iyuu_size: float = 0
    _iyuu_auto_category: bool = False
    _iyuu_labelsafterseed: str = "已整理,辅种"
    _iyuu_categoryafterseed: str = ""
    _iyuu_clearcache: bool = False
    # IYUU 辅种缓存
    _iyuu_error_caches: Optional[list] = None
    _iyuu_success_caches: Optional[list] = None
    _iyuu_permanent_error_caches: Optional[list] = None
    _iyuu_seed_cache_max: int = 10000
    # IYUU 辅种计数
    _iyuu_total: int = 0
    _iyuu_realtotal: int = 0
    _iyuu_success: int = 0
    _iyuu_exist: int = 0
    _iyuu_fail: int = 0
    _iyuu_cached: int = 0
    # IYUU 种子链接 xpaths
    _iyuu_torrent_xpaths: Optional[list] = None

    # 退出事件
    _event = None
    _tag_completion_lock = None
    _tag_completion_stop_event = None
    _tag_completion_job_id = None
    # 待检查种子清单：{下载器名: {hash: 来源}}
    _recheck_torrents: Optional[dict] = None
    _is_recheck_running = False
    _seed_recheck_running = False
    _seed_recheck_lock = None
    _seed_recheck_queue_key = SEED_RECHECK_QUEUE_KEY

    # 任务标签
    _torrent_tags: Optional[list] = None
    # tracker 映射
    _tracker_mappings: Optional[Dict[str, str]] = None

    # 辅助
    downloader_helper = None

    def __init__(self):
        """初始化实例级运行态，避免多实例共享配置、队列、缓存或退出信号。"""
        super().__init__()
        self._scheduler = None
        self._transfer_schedule_lock = threading.RLock()
        self._transfer_pending_runs = {}
        self._transfer_scheduled_run = None
        self._transfer_running_generation = None
        self._speed_monitor_thread = None
        self._speed_monitor_stop_event = None
        self._speed_monitor_worker_lock = None
        self._speed_monitor_runtime = None
        self._upload_limit_thread = None
        self._upload_limit_stop_event = None
        self._upload_limit_wake_event = None
        self._upload_limit_worker_lock = None
        self._upload_limit_restart_pending = False
        self._upload_limit_cycle_lock = None
        self._upload_limit_state = None
        self._upload_limit_state_error = ""
        self._upload_limit_downloaders = []
        self._upload_limit_downloader_limits_kib = {}
        self._upload_limit_site_rules = {}
        self._iyuu_downloaders = []
        self._iyuu_sites = []
        self._iyuu_failure_cache_times = {}
        self._iyuu_error_caches = []
        self._iyuu_success_caches = []
        self._iyuu_permanent_error_caches = []
        self._iyuu_torrent_xpaths = [
            "//form[contains(@action, 'download.php?id=')]/@action",
            "//a[contains(@href, 'download.php?hash=')]/@href",
            "//a[contains(@href, 'download.php?id=')]/@href",
            "//a[@class='index'][contains(@href, '/dl/')]/@href",
        ]
        self._iyuu_total = 0
        self._iyuu_realtotal = 0
        self._iyuu_success = 0
        self._iyuu_exist = 0
        self._iyuu_fail = 0
        self._iyuu_cached = 0
        self._event = ThreadEvent()
        self._tag_completion_lock = threading.RLock()
        self._tag_completion_stop_event = None
        self._tag_completion_job_id = None
        self._recheck_torrents = {}
        self._is_recheck_running = False
        self._seed_recheck_running = False
        self._seed_recheck_lock = threading.RLock()
        self._seed_recheck_queue_lock = self._seed_recheck_lock
        self._seed_recheck_thread = None
        self._seed_recheck_stop_event = None
        self._torrent_tags = []
        self._tracker_mappings = {}
        self._custom_tracker_mappings = {}
        self.downloader_helper = None
        self.iyuu_helper = None
        self._auto_delete_runtime = None
        self._auto_delete_enabled = False
        self._auto_delete_error = ""

    def init_plugin(self, config: dict = None):
        """根据配置初始化插件运行状态和后台服务。"""; return _initialize_plugin_impl(self, config)

    def _run_tag_completion_task(self, task_id: str) -> None:
        """运行指定的标签补全后台任务。"""; return _run_tag_completion_task_impl(self, task_id)

    @staticmethod
    def get_hash(torrent, dl_type: str):
        """从指定下载器种子对象中提取唯一 hash。"""; return get_hash(torrent, dl_type)

    @staticmethod
    def get_label(torrent, dl_type: str):
        """从指定下载器种子对象中读取标签列表。"""; return get_label(torrent, dl_type)

    @staticmethod
    def get_category(torrent, dl_type: str):
        """从指定下载器种子对象中读取分类。"""; return get_category(torrent, dl_type)

    @staticmethod
    def get_save_path(torrent, dl_type: str):
        """从指定下载器种子对象中读取保存路径。"""; return get_save_path(torrent, dl_type)

    @staticmethod
    def get_torrent_size(torrent, dl_type: str):
        """从指定下载器种子对象中读取任务体积。"""; return get_torrent_size(torrent, dl_type)

    @staticmethod
    def convert_save_path(save_path: str, from_root: str, to_root: str):
        """按源目录和目标目录转换种子保存路径。"""; return convert_save_path(save_path, from_root, to_root)

    @staticmethod
    def service_info(name: str) -> Optional[ServiceInfo]:
        """
        服务信息
        """
        if not name:
            logger.warning("尚未配置下载器，请检查配置")
            return None

        service = get_downloader_service(name)
        if not service or not service.instance:
            logger.warning(f"获取下载器 {name} 实例失败，请检查配置")
            return None

        if service.instance.is_inactive():
            logger.warning(f"下载器 {name} 未连接，请检查配置")
            return None

        return service

    def get_widgets(self):
        """返回只读桌面小组件目录。"""
        from .widgets import get_widgets
        return get_widgets()

    def get_widget_data(self, key="", **kwargs):
        """返回已有状态快照，不启动后台业务。"""
        from .widgets import get_widget_data
        return get_widget_data(self, key)

    def get_state(self):
        """返回插件当前是否具备可运行能力。"""; return is_plugin_active(self)

    def _scan_auto_delete(self, automatic: bool = True, runtime_token: str | None = None, run_id: str = ""):
        """周期与手动扫描共享实例运行锁和已生效规则。"""
        runtime = _auto_delete_runtime_of(self)
        if runtime_token is not None and runtime_token != runtime.token:
            return None
        return runtime.run(automatic=automatic, run_id=run_id)

    @property
    def _transfer_active(self) -> bool:
        """转移做种功能是否激活（总开关 + 转移开关 + 配置完整）"""
        return is_transfer_active(self)

    @staticmethod
    def get_command() -> List[Dict[str, Any]]:
        """返回插件远程命令声明列表。"""; return []

    def get_api(self) -> List[Dict[str, Any]]:
        """返回插件 API 路由声明。"""; return _build_api_routes_impl(self)

    def api_downloaders(self):
        """返回前端配置可选的下载器列表。"""; return _api_downloaders(self)

    def api_sites(self):
        """返回前端配置可选的站点列表。"""; return _api_sites(self)

    def api_rename_history(self, page: int = 1, page_size: int = 15):
        """分页返回重命名历史记录。"""; return _api_rename_history(self, page, page_size)

    def api_overview(self):
        """返回插件详情页总览数据。"""; return _api_overview(self)

    def api_delete_rename_history(self, hash: str = ""):
        """删除指定 hash 的重命名历史记录。"""; return _api_delete_rename_history(self, hash)

    def api_rename_archive(self, page: int = 1, page_size: int = 15):
        """分页返回重命名失败归档记录。"""; return _api_rename_archive(self, page, page_size)

    def api_restore_rename_archive(self, hash: str = ""):
        """恢复指定 hash 的重命名归档状态。"""; return _api_restore_rename_archive(self, hash)

    def api_delete_rename_archive(self, hash: str = ""):
        """删除指定 hash 的重命名归档状态。"""; return _api_delete_rename_archive(self, hash)

    def api_recovery_torrent(self, hash: str = ""):
        """按历史记录恢复指定种子的原始名称。"""; return _api_recovery_torrent(self, hash)

    def api_retry_renames(self):
        """触发失败和脏名称任务的一键补刮。"""; return _api_retry_renames(self)

    def api_retry_rename(self, hash: str = ""):
        """对指定 hash 的种子执行单条补刮。"""; return _api_retry_rename(self, hash)

    def api_diagnostics(self):
        """返回插件只读诊断信息。"""; return _api_diagnostics(self)

    def get_service(self) -> List[Dict[str, Any]]:
        """
        注册插件公共服务
        """
        return _build_plugin_services_impl(self)

    def _fallback_transfer(self):
        """执行转移兜底定时任务的兼容入口。"""; return _fallback_transfer_impl(self)

    @staticmethod
    def get_render_mode() -> Tuple[str, str]:
        """按构建内容选择联邦入口，避免同版重构建复用旧入口缓存。"""
        return "vue", federation_assets_path(Path(__file__).resolve().parent)

    def get_form(self) -> Tuple[Optional[List[dict]], Dict[str, Any]]:
        """Vue 模式下返回前端配置组件使用的默认配置。"""
        return None, build_plugin_config_defaults()

    def get_page(self) -> Optional[List[dict]]:
        """Vue 模式下无详情页"""
        return None

    def __validate_config(self) -> bool:
        """校验转移做种所需的下载器和路径配置。"""; return _validate_config_impl(self)

    def __download(self, service: ServiceInfo, content: bytes,
                   save_path: str, torrent) -> Optional[str]:
        """向目标下载器添加转移后的种子内容。"""; return _download_impl(self, service, content, save_path, torrent)

    def transfer(self, trigger_source: str = "手动/定时", stop_generation=None):
        """按当前配置执行转种，拒绝停止前已取出的旧调度回调。"""
        if stop_generation is not None and operation_stopped(self, stop_generation):
            return None
        return _transfer_impl(self, trigger_source, stop_generation=stop_generation)

    def __add_recheck_torrents(self, service: ServiceInfo, download_id: str, source: str = "未知来源"):
        """追加做种校验任务，记录来源用于日志区分。"""
        if not service or not download_id:
            return
        logger.info(f"做种校验服务：添加校验任务 [{source}] {service.name} / {download_id} ...")
        if not isinstance(self._recheck_torrents.get(service.name), dict):
            self._recheck_torrents[service.name] = {}
        self._recheck_torrents[service.name][download_id] = source or "未知来源"

    def check_recheck(self):
        """
        定时检查下载器中种子是否校验完成，校验完成且完整的自动开始辅种。
        同时执行队列外兜底扫描，处理插件重载后丢失队列的历史暂停任务。
        """
        return _check_recheck_impl(self)

    def _sweep_paused_seed_tasks(self, check_services: List[ServiceInfo]):
        """兜底扫描已完成但暂停的转移/铺种任务，并自动开始做种。"""
        return _sweep_paused_seed_tasks_impl(self, check_services)

    @staticmethod
    def __can_seeding(torrent: Any, dl_type: str):
        """
        判断种子是否可以做种并处于暂停状态
        """
        return _can_seeding_impl(torrent, dl_type)

    # ════════════════════════════════════════════════════════════
    # v2.0.0: 转移后自动重命名 + 站点标签
    # ════════════════════════════════════════════════════════════

    def _post_transfer_process(self, to_service: ServiceInfo, torrent_hash: str):
        """执行转移完成后的重命名、标签和复查登记。"""; return _post_transfer_process_impl(self, to_service, torrent_hash)

    def _rename_torrent(self, dl, dl_type: str, torrent_hash: str, torrent_name: str, save_path: str):
        """委托重命名服务处理单个种子名称。"""; return _rename_torrent_impl(self, dl, dl_type, torrent_hash, torrent_name, save_path)

    def _tag_torrent(self, dl, dl_type: str, torrent_hash: str, torrent_tags: list, trackers: list):
        """委托站点标签服务更新单个种子标签。"""; return _tag_torrent_impl(self, dl, dl_type, torrent_hash, torrent_tags, trackers)

    @staticmethod
    def _find_site_by_domain(domain: str) -> Optional[str]:
        """根据 tracker 域名查找对应站点名称。"""; return _find_site_by_domain_impl(domain)

    @staticmethod
    def _format_torrent_name(template_string: str, meta: MetaBase, mediainfo) -> Optional[str]:
        """根据模板和媒体信息格式化种子名称。"""; return _format_torrent_name_impl(template_string, meta, mediainfo)

    # ════════════════════════════════════════════════════════════
    # 重命名记录持久化
    # ════════════════════════════════════════════════════════════

    def _save_rename_record(self, torrent_hash: str, original_name: str, after_name: str,
                            success: bool, reason: str = ""):
        """保存单个种子的重命名结果记录。"""; return _save_rename_record_impl(self, torrent_hash, original_name, after_name, success, reason)

    def _get_failed_rename_hashes(self) -> set:
        """返回需要补刮的失败或脏名称种子 hash。"""; return _get_failed_rename_hashes_impl(self)

    def _retry_failed_renames(self, to_service: ServiceInfo):
        """对目标下载器中的失败重命名任务执行批量补刮。"""; return _retry_failed_renames_impl(self, to_service)

    def _retry_pending_renames(self):
        """重试历史失败和当前脏名称的待补刮任务。"""; return _retry_pending_renames_impl(self)

    def _retry_rename(self, hash: str = ""):
        """对指定 hash 执行单条补刮兼容入口。"""
        to_service = self.service_info(self._todownloader)
        return _retry_rename_by_hash_impl(self, to_service, hash)

    def _diagnostics(self):
        """生成插件详情页只读诊断数据。"""; return _build_diagnostics_impl(self)

    def record_rename_failure(self, torrent_hash: str, torrent_name: str,
                              category: str = "", reason: str = ""):
        """记录指定种子的重命名失败归档状态。"""; return _record_rename_failure_impl(self, torrent_hash, torrent_name, category, reason)

    def clear_rename_retry_state(self, torrent_hash: str):
        """清除指定种子的重命名重试状态。"""; return _clear_rename_retry_state_impl(self, torrent_hash)

    def is_rename_archived(self, torrent_hash: str):
        """判断指定种子是否已进入重命名归档。"""; return _is_rename_archived_impl(self, torrent_hash)

    def list_rename_archive(self, page: int = 1, page_size: int = 15):
        """分页列出重命名归档记录。"""; return _list_rename_archive_impl(self, page, page_size)

    def restore_rename_archive(self, torrent_hash: str):
        """恢复指定种子的重命名归档状态。"""; return _restore_rename_archive_impl(self, torrent_hash)

    def delete_rename_archive(self, torrent_hash: str):
        """删除指定种子的重命名归档状态。"""; return _delete_rename_archive_impl(self, torrent_hash)

    def rename_archive_stats(self):
        """统计当前重命名归档数量和状态。"""; return _rename_archive_stats_impl(self)

    @eventmanager.register(EventType.TransferComplete)
    def on_transfer_complete(self, event: Event):
        """监听 TransferComplete 事件，延迟 N 分钟后自动转移做种。"""; return _handle_transfer_complete_event_impl(self, event)
    @eventmanager.register(EventType.DownloadAdded)
    def on_download_added(self, event: Event):
        """监听下载新增事件，唤醒速度监控与上传限速协调。"""; return _handle_download_added_event_impl(self, event)
    @eventmanager.register([EventType.DownloadFileDeleted, EventType.DownloadDeleted])
    def on_download_sync_delete(self, event: Event):
        """监听下载删除事件，同步删除转种和辅种任务。"""; return _handle_sync_delete_by_hash_event_impl(self, event, trigger=getattr(getattr(event, "event_type", None), "value", "DownloadDeleted"))
    @eventmanager.register(EventType.WebhookMessage)
    def on_webhook_message(self, event: Event):
        """监听媒体服务器删除 Webhook，同步删除转种和辅种任务。"""; return _handle_webhook_message_event_impl(self, event)

    @eventmanager.register(EventType.PluginAction)
    def on_plugin_action(self, event: Event):
        """监听网盘同步删除动作，同步删除转种和辅种任务。"""; return _handle_plugin_action_event_impl(self, event)

    @eventmanager.register(EventType.MessageAction)
    def on_speed_monitor_message_action(self, event: Event):
        """转发属于下载速度异常监控的 Telegram 按钮回调。"""; return _handle_speed_message_action_event_impl(self, event)

    def _scan_download_speed(self):
        """执行一轮多下载器速度监控扫描。"""; return _scan_speed_monitor_impl(self)

    def _coordinate_upload_limits(self):
        """执行一轮上传限速扫描与动态额度分配。"""; return _run_upload_limit_cycle_impl(self)

    def _delayed_transfer(self):
        """执行 TransferComplete 延迟触发后的转移任务。"""; return _delayed_transfer_impl(self)
    @property
    def _iyuu_service_infos(self):
        """返回 IYUU 可用下载器服务映射。"""; return _iyuu_service_infos_impl(self)

    @property
    def _iyuu_auto_service_info(self):
        """返回 IYUU 主辅分离下载器服务。"""; return _iyuu_auto_service_info_impl(self)

    def iyuu_auto_seed(self, stop_generation=None):
        """提交 IYUU 铺种任务，按已配置的 Pieces 站点补查缺口。"""
        from .service.reseed import start

        if stop_generation is not None and operation_stopped(self, stop_generation):
            return None
        return start(self)

    def _run_reseed_task(self, task_id: str):
        """由宿主调度器调用当前实例的 IYUU 铺种任务。"""
        from .service.reseed import run

        return run(self, task_id)

    def _iyuu_seed_torrents(self, hash_strs: list, service: ServiceInfo):
        """委托 IYUU 服务查询并处理一批可辅种 hash。"""; return _iyuu_seed_torrents_impl(self, hash_strs, service)

    def _iyuu_download_torrent(self, seed: dict, service: ServiceInfo, save_path: str, save_category: str,
                               source_hash: str = None, site_info: dict = None):
        """委托 IYUU 服务下载并添加单个辅种种子。"""; return _iyuu_download_torrent_impl(self, seed, service, save_path, save_category, source_hash, site_info)

    def _rename_iyuu_torrent_by_source_record(self, dl, dl_type: str, torrent_hash: str,
                                             torrent_name: str, source_hash: str = None) -> bool:
        """根据母种重命名记录复用 IYUU 辅种命名前缀。"""; return _rename_iyuu_torrent_by_source_record_impl(self, dl, dl_type, torrent_hash, torrent_name, source_hash) is not None

    def _iyuu_download(self, service: ServiceInfo, content: bytes,
                       save_path: str, save_category: str, site_name: str,
                       expected_hash: str = None, torrent_url: str = None) -> Optional[str]:
        """委托 IYUU 服务向下载器添加种子并确认 hash。"""; return _iyuu_download_impl(self, service, content, save_path, save_category, site_name, expected_hash, torrent_url)

    def _iyuu_get_download_url(self, seed: dict, site: dict, base_url: str, force_page: bool = False) -> Optional[str]:
        """委托 IYUU 服务解析站点种子下载链接。"""; return _iyuu_get_download_url_impl(self, seed, site, base_url, force_page)

    def _iyuu_save_history(self, current_hash: str, downloader: str, success_torrents: list):
        """保存母种与 IYUU 辅种成功记录。"""; return _iyuu_save_history_impl(self, current_hash, downloader, success_torrents)

    @staticmethod
    def _append_iyuu_cache(cache_list: list, info_hash: str):
        """向 IYUU 缓存列表追加单个 hash。"""; return _append_iyuu_cache_impl(cache_list, info_hash)

    @staticmethod
    def _trim_seed_cache(cache_list: list):
        """裁剪 IYUU 辅种缓存列表长度。"""; return _trim_seed_cache_impl(cache_list)

    @staticmethod
    def _custom_sites() -> list:
        """返回 MoviePilot 自定义站点列表。"""; return _custom_sites_impl()

    def _update_iyuu_config(self, config: dict = None):
        """持久化 IYUU 缓存和相关配置。"""; return _update_iyuu_config_impl(self, config)

    # ════════════════════════════════════════════════════════════
    # v3.0.14: 按需做种校验
    # ════════════════════════════════════════════════════════════

    def _load_seed_recheck_queue(self):
        """读取按需做种校验队列。"""; return _load_seed_recheck_queue_impl(self)

    def _save_seed_recheck_queue(self, queue):
        """保存按需做种校验队列。"""; return _save_seed_recheck_queue_impl(self, queue)

    def _register_seed_recheck(self, downloader, hashes, source):
        """登记待复查的辅种或转移任务 hash。"""; return _register_seed_recheck_impl(self, downloader, hashes, source)

    def _ensure_seed_recheck_worker(self):
        """确保按需做种复查后台线程已启动。"""; return _ensure_seed_recheck_worker_impl(self)

    def _stop_seed_recheck_worker(self):
        """停止按需做种复查后台线程并等待其退出。"""; return _stop_seed_recheck_worker_impl(self)

    def _seed_recheck_loop(self):
        """运行按需做种复查后台循环。"""; return _seed_recheck_loop_impl(self)

    def _process_seed_recheck_once(self, queue):
        """处理一轮按需做种复查队列。"""; return _process_seed_recheck_once_impl(self, queue)

    @staticmethod
    def _seed_should_remove_missing(item):
        """判断缺失种子队列项是否应移除。"""; return _seed_should_remove_missing_impl(item)

    @staticmethod
    def _seed_is_checking(state, dl_type):
        """判断下载器状态是否仍在校验中。"""; return _seed_is_checking_impl(state, dl_type)

    @staticmethod
    def _seed_is_ready(state, dl_type):
        """判断下载器状态是否可开始做种。"""; return _seed_is_ready_impl(state, dl_type)

    @staticmethod
    def _seed_is_error(state, dl_type):
        """判断下载器状态是否表示校验错误。"""; return _seed_is_error_impl(state, dl_type)

    def _seed_is_timeout(self, item):
        """判断复查队列项是否超过最大等待时间。"""; return _seed_is_timeout_impl(item, self._seed_max_wait_minutes)


    def stop_service(self):
        """停止插件后台调度器并释放运行资源。"""; return _stop_plugin_service_impl(self)
