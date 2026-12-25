"""IYUU 辅种服务实现。"""

import os
import re
import threading

from app.schemas import ServiceInfo
from app.sdk.config import settings
from app.sdk.logging import logger
from bencode import BTFailure, bdecode
from sqlalchemy.exc import SQLAlchemyError

from ..adapter.auto_delete import binding_of
from ..adapter.hddolby import is_hddolby_iyuu_site, request_hddolby_iyuu_torrent
from ..adapter.iyuu_download import (
    configured_rss_key,
    detail_urls,
    direct_url,
    template_kind,
    torrent_number,
)
from ..adapter.moviepilot import (
    SiteDownloadError,
    check_site,
    download_torrent_content,
    get_downloader_service,
    get_downloader_services,
    get_url_domain,
    is_downloader_type,
    list_custom_site_dicts,
    load_iyuu_site_directory,
    mteam_iyuu_download_url,
    native_iyuu_download_url,
    native_iyuu_site,
    response_error,
)
from ..model.reseed_outcome import rejected
from ..model.state import (
    IYUU_FAILURE_CACHE_TIMES_KEY,
    IYUU_PENDING_KEY,
    iyuu_history_key,
    iyuu_source_key,
    record_iyuu_results,
)
from ..storage.reseed_history import record_receipt
from ..utils.indexed_cache import ensure_iyuu_indexes
from ..utils.official_tag import (
    apply_official,
    match_official,
    official_label,
    torrent_evidence,
)
from ..utils.operation_errors import OPERATION_ERRORS, STORAGE_ERRORS
from ..utils.reseed_diagnostics import fields
from ..utils.sensitive import mask_sensitive_url
from ..utils.torrent_adapter import normalize_torrent
from .activity import observed
from .auto_delete_relations import target_retired
from .coordination import coordinated, operation_lock, task_blocked
from .iyuu_cache import (
    cache_times,
    expire_failures,
    failure_entry,
    forget_failure,
    remember_failure,
)
from .iyuu_postprocess import finish_target
from .pieces import count_result as count_pieces_result
from .pieces import torrent_info_hash
from .reseed_notification import notify_reseed_result
from .site_tag import (
    create_temporary_tag,
    forget_temporary_tag,
    host_tags,
    release_temporary_tag,
)
from .transfer import _transfer_stopped as _base_stopped

IYUU_QUERY_CHUNK_SIZE = 100
_IYUU_LOCK_INIT = threading.Lock()
IYUU_QUERY_BATCH_DELAY_SECONDS = 6
IYUU_SCAN_PROGRESS_INTERVAL = 500


def _normalize_qb_add_receipt(receipt, expected_hash=None):
    """规范化 qB 添加回执；None、拒绝元组与真实 hash 不可混为一谈。"""
    if receipt is None:
        return None, None
    if receipt is False:
        return False, None
    if isinstance(receipt, tuple):
        if len(receipt) == 2 and receipt[0] is False:
            return False, None
        if len(receipt) != 2 or receipt[0] is not True or not isinstance(receipt[1], list):
            return None, None
        hashes = receipt[1]
        if expected_hash:
            expected = str(expected_hash).lower()
            if any(str(value).lower() == expected for value in hashes if value):
                return True, str(expected_hash)
        return True, None
    if isinstance(receipt, str):
        value = receipt.strip()
        if expected_hash and value.lower() != str(expected_hash).lower():
            return None, None
        return (bool(value), value or None)
    return (True, None) if receipt else (None, None)


IYUU_TRANSIENT_ERROR_LIMIT = 2
IYUU_TRANSIENT_ERROR_KEYWORDS = (
    "Server internal error",
    "OOM command not allowed",
    "未获取到返回信息",
    "访问频率过快",
    "Too Many Requests",
    "timeout",
    "Timeout",
    "Connection",
    "连接",
)
IYUU_CONFIG_ERROR_KEYWORDS = (
    "未配置 IYUU Token",
    "token未注册",
    "请求缺少token",
    "未绑定推荐站点",
    "缺少sid_list",
    "站点哈希值 require",
    "站点哈希刷新失败",
    "未获取到 IYUU 支持站点列表",
)


def _transfer_stopped(plugin, generation):
    """辅种取消只停止当前辅种执行线程，仍遵守插件停止代次。"""
    cancel = getattr(plugin, "_reseed_cancel", None)
    return _base_stopped(plugin, generation) or (
        getattr(plugin, "_reseed_worker", None) is threading.current_thread()
        and cancel is not None and cancel.is_set()
    )


def _is_iyuu_transient_error(message: str) -> bool:
    """判断 IYUU 查询失败是否属于临时服务端异常或限流。"""
    return bool(message and any(keyword in message for keyword in IYUU_TRANSIENT_ERROR_KEYWORDS))


def _is_iyuu_config_error(message: str) -> bool:
    """判断 IYUU 查询失败是否属于 Token 或站点绑定配置异常。"""
    return bool(message and any(keyword in message for keyword in IYUU_CONFIG_ERROR_KEYWORDS))


def is_torrent_content(content: bytes) -> bool:
    """确认下载内容是 bencode torrent，而不是登录页/错误页 HTML。"""
    if not content or not isinstance(content, (bytes, bytearray)):
        return False
    head = bytes(content[:4096]).lstrip()
    if not head or head.startswith((b"<", b"{")):
        return False
    try:
        data = bdecode(content)
    except (BTFailure, ValueError, TypeError, LookupError, OverflowError):
        return False
    return isinstance(data, dict) and (b"info" in data or "info" in data)


def iyuu_service_infos(plugin) -> dict[str, ServiceInfo] | None:
    """IYUU 辅种下载器服务信息"""
    if not plugin._iyuu_downloaders:
        logger.warning("IYUU辅种：尚未配置下载器")
        return None
    services = get_downloader_services(name_filters=plugin._iyuu_downloaders)
    if not services:
        logger.warning("IYUU辅种：获取下载器实例失败")
        return None
    active = {}
    for name, info in services.items():
        if info.instance.is_inactive():
            logger.warning(f"IYUU辅种：下载器 {name} 未连接")
        else:
            active[name] = info
    return active if active else None


def iyuu_auto_service_info(plugin) -> ServiceInfo | None:
    """IYUU 主辅分离下载器"""
    if not plugin._iyuu_auto_downloader:
        return None
    service = get_downloader_service(plugin._iyuu_auto_downloader)
    if not service or service.instance.is_inactive():
        logger.warning(f"IYUU辅种：主辅分离下载器 {plugin._iyuu_auto_downloader} 不可用")
        return None
    return service


@observed("iyuu")
def iyuu_auto_seed(plugin):
    """串行保护同一实例的辅种批次，重复触发不重置正在运行的计数。"""
    with _IYUU_LOCK_INIT:
        lock = getattr(plugin, "_iyuu_run_lock", None)
        if lock is None:
            lock = threading.Lock()
            plugin._iyuu_run_lock = lock
    if not lock.acquire(blocking=False):
        logger.info("IYUU辅种：已有批次运行，跳过重叠触发")
        return
    try:
        return _run_iyuu_batch(plugin)
    finally:
        lock.release()


def _run_iyuu_batch(plugin):
    """IYUU 自动辅种主逻辑"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    if _transfer_stopped(plugin, generation) or getattr(plugin, "iyuu_helper", True) is None:
        return
    _reset_iyuu_run_counters(plugin)
    status, details = "completed", ()
    try:
        _prepare_iyuu_caches(plugin, generation)
        _resume_iyuu_postprocess(plugin, generation)
        reason = _iyuu_auto_seed(plugin, generation)
        if reason:
            status, details = "failed", (reason,)
    except OPERATION_ERRORS as e:
        status, details = "failed", (f"任务执行失败（{type(e).__name__}）",)
        logger.error(f"IYUU辅种任务执行失败（{type(e).__name__}）")
        try:
            if not _transfer_stopped(plugin, generation):
                _save_batch_caches(plugin, generation)
        except STORAGE_ERRORS as save_err:
            logger.error(f"IYUU辅种：异常后保存缓存失败（{type(save_err).__name__}）")
    finally:
        _flush_iyuu_stats(plugin)
        notify_reseed_result(plugin, status="cancelled" if _transfer_stopped(plugin, generation) else status,
                             added=plugin._iyuu_success, failed=plugin._iyuu_fail,
                             skipped=plugin._iyuu_exist + plugin._iyuu_cached, source="IYUU", details=details)


def _prepare_iyuu_caches(plugin, generation):
    """仅正式轮在筛选前释放到期失败缓存，继续遵守取消与实例互斥。"""
    with operation_lock(plugin):
        if _transfer_stopped(plugin, generation):
            return
        ensure_iyuu_indexes(plugin)
        removed = expire_failures(plugin)
        if removed:
            logger.info(f"IYUU辅种：已释放 {removed} 条到期失败缓存，后续扫描可重试")


def _remember_iyuu_failure(plugin, info_hash, generation, *, permanent=False, site=None, diagnostics=None):
    """网络回包后再次检查代次，避免已停止任务写入新缓存。"""
    with operation_lock(plugin):
        if not _transfer_stopped(plugin, generation):
            return remember_failure(plugin, info_hash, permanent=permanent, site=site, diagnostics=diagnostics)


def _save_batch_caches(plugin, generation):
    """保存前重新读取配置，防止旧批次覆盖已保存的设置。"""
    with operation_lock(plugin):
        if not _transfer_stopped(plugin, generation):
            update_iyuu_config(plugin)


def _reset_iyuu_run_counters(plugin) -> None:
    """在每次调度入口清零本轮计数，避免提前返回重复结算上一轮。"""
    plugin._iyuu_total = 0
    plugin._iyuu_realtotal = 0
    plugin._iyuu_success = 0
    plugin._iyuu_exist = 0
    plugin._iyuu_fail = 0
    plugin._iyuu_cached = 0


def _flush_iyuu_stats(plugin):
    """把本轮辅种成功与失败数并入累计与今日统计。"""
    try:
        success = int(getattr(plugin, "_iyuu_success", 0) or 0)
        fail = int(getattr(plugin, "_iyuu_fail", 0) or 0)
        if not success and not fail:
            return
        record_iyuu_results(plugin, success=success, fail=fail)
    except STORAGE_ERRORS as e:
        logger.error(f"IYUU辅种：累计统计写入失败（{type(e).__name__}）")


def _iyuu_auto_seed(plugin, generation):
    """IYUU 自动辅种主逻辑"""
    services = iyuu_service_infos(plugin)
    if not plugin.iyuu_helper or not services:
        return
    ready, ready_msg = plugin.iyuu_helper.ensure_ready()
    if not ready:
        logger.warning(f"IYUU辅种：预检失败，本轮跳过：{ready_msg}")
        return
    logger.info("开始 IYUU 辅种任务 ...")

    transient_error_count = 0
    stop_reason = ""

    for service in services.values():
        downloader = service.name
        downloader_obj = service.instance
        logger.info(f"IYUU辅种：扫描下载器 {downloader} ...")
        if service.type == "transmission":
            rows, error = downloader_obj.get_torrents()
            if error or rows is None:
                logger.warning(f"IYUU辅种：下载器 {downloader} 查询失败")
                continue
            torrents = [row for row in rows if complete_source(row, service.type)]
        else:
            torrents = downloader_obj.get_completed_torrents()
        if not torrents:
            logger.info(f"IYUU辅种：下载器 {downloader} 没有已完成种子")
            continue
        logger.info(f"IYUU辅种：下载器 {downloader} 已完成种子数：{len(torrents)}")

        hash_strs = _iyuu_candidates(plugin, service, torrents, generation)
        if hash_strs:
            logger.info(f"IYUU辅种：需要辅种的种子数：{len(hash_strs)}")
            for i in range(0, len(hash_strs), IYUU_QUERY_CHUNK_SIZE):
                if _transfer_stopped(plugin, generation):
                    return
                if i and IYUU_QUERY_BATCH_DELAY_SECONDS > 0:
                    logger.info(
                        f"IYUU辅种：等待 {IYUU_QUERY_BATCH_DELAY_SECONDS} 秒后继续下一批，避免请求过快"
                    )
                    if plugin._event.wait(IYUU_QUERY_BATCH_DELAY_SECONDS):
                        logger.info("IYUU辅种服务停止")
                        return
                chunk = hash_strs[i:i + IYUU_QUERY_CHUNK_SIZE]
                query_error = iyuu_seed_torrents(plugin, hash_strs=chunk, service=service, stop_generation=generation)
                if not query_error:
                    transient_error_count = 0
                    continue
                if _is_iyuu_config_error(query_error):
                    stop_reason = f"IYUU 配置或站点绑定异常：{query_error}"
                    break
                if _is_iyuu_transient_error(query_error):
                    transient_error_count += 1
                    logger.warning(
                        f"IYUU辅种：检测到临时异常 {transient_error_count}/{IYUU_TRANSIENT_ERROR_LIMIT}：{query_error}"
                    )
                    if transient_error_count >= IYUU_TRANSIENT_ERROR_LIMIT:
                        stop_reason = f"IYUU 临时异常连续达到 {IYUU_TRANSIENT_ERROR_LIMIT} 次，停止本轮辅种"
                        break
                else:
                    transient_error_count = 0
            if stop_reason:
                break
        else:
            logger.info(f"IYUU辅种：下载器 {downloader} 没有需要辅种的种子")
        if stop_reason:
            break

    if stop_reason:
        logger.warning(f"IYUU辅种：{stop_reason}")

    if _transfer_stopped(plugin, generation):
        return
    _save_batch_caches(plugin, generation)
    logger.info("IYUU 辅种任务执行完成")
    return stop_reason


@coordinated
def _iyuu_candidates(plugin, service, torrents, generation, ignore_caches=False):
    """在同一保护快照中筛选已有列表，外部查询和批间等待在返回后执行。"""
    ensure_iyuu_indexes(plugin)
    downloader = service.name
    source_binding = binding_of(service)
    hash_strs = []
    for index, torrent in enumerate(torrents, 1):
        if _transfer_stopped(plugin, generation):
            logger.info("IYUU辅种服务停止")
            return []
        if index % IYUU_SCAN_PROGRESS_INTERVAL == 0:
            logger.info(f"IYUU辅种：下载器 {downloader} 已扫描 {index}/{len(torrents)} 个已完成种子")
        if task_blocked(plugin, service.name, torrent, service.type):
            continue
        hash_str = plugin.get_hash(torrent, service.type)
        if not ignore_caches and (hash_str in plugin._iyuu_error_caches or hash_str in plugin._iyuu_permanent_error_caches):
            continue
        save_path = plugin.get_save_path(torrent, service.type)
        if plugin._iyuu_nopaths and save_path:
            skip = False
            for nopath in plugin._iyuu_nopaths.split('\n'):
                if os.path.normpath(save_path).startswith(os.path.normpath(nopath)):
                    skip = True
                    break
            if skip:
                continue
        torrent_labels = plugin.get_label(torrent, service.type)
        if torrent_labels and plugin._iyuu_nolabels:
            skip = False
            for label in plugin._iyuu_nolabels.split(','):
                if label in torrent_labels:
                    skip = True
                    break
            if skip:
                continue
        torrent_size = plugin.get_torrent_size(torrent, service.type) / 1024 / 1024 / 1024
        if plugin._iyuu_size and torrent_size < plugin._iyuu_size:
            continue
        category = plugin.get_category(torrent, service.type) if plugin._iyuu_auto_category else None
        snapshot = normalize_torrent(torrent, service.name, service.type)
        hash_strs.append({
            "hash": hash_str,
            "save_path": save_path,
            "source_binding": source_binding,
            "source_added_at": snapshot.added_at,
            "source_name": snapshot.name,
            "category": category or plugin._iyuu_categoryafterseed
        })

    return hash_strs


def _iyuu_site_directory(plugin):
    """Reuse the same official-to-configured mapping throughout a scheduled run."""
    execution = getattr(plugin, "_reseed_execution", None)
    if execution is None:
        return load_iyuu_site_directory()
    if execution.iyuu_site_directory is None:
        execution.iyuu_site_directory = load_iyuu_site_directory()
    return execution.iyuu_site_directory


def iyuu_seed_torrents(plugin, hash_strs: list, service: ServiceInfo, stop_generation=None,
                      matched_sites=None, candidate_handler=None):
    """执行一批种子的 IYUU 辅种"""
    ensure_iyuu_indexes(plugin)
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if not hash_strs or _transfer_stopped(plugin, generation):
        return None
    logger.info(f"IYUU辅种：下载器 {service.name} 查询辅种，数量：{len(hash_strs)}")
    hashs = [item.get("hash") for item in hash_strs]
    save_paths = {item.get("hash"): item.get("save_path") for item in hash_strs}
    save_category = {item.get("hash"): item.get("category") for item in hash_strs}
    sources = {item["hash"]: item for item in hash_strs}
    unmanaged_sites = {}
    skipped_sites = {}

    def __count(counter: dict, key: str):
        """按站点名称累计跳过或未维护数量。"""
        if not key:
            key = "未知站点"
        counter[key] = counter.get(key, 0) + 1

    def __log_counter(title: str, counter: dict, limit: int = 20):
        """按数量排序输出站点统计摘要。"""
        if not counter:
            return
        total = sum(counter.values())
        top_items = sorted(counter.items(), key=lambda item: item[1], reverse=True)[:limit]
        detail = ", ".join([f"{name}({count})" for name, count in top_items])
        logger.info(f"IYUU辅种：{title} {len(counter)} 个站点，共 {total} 条：{detail}")

    seed_list, msg = plugin.iyuu_helper.get_seed_info(hashs)
    if _transfer_stopped(plugin, generation):
        return None
    if not isinstance(seed_list, dict):
        if plugin._iyuu_token and msg == '请求缺少token':
            logger.warning(f'IYUU辅种失败，疑似站点未绑定：{msg}')
        else:
            logger.warning(f"IYUU辅种：当前种子列表没有可辅种的站点：{msg}")
        return msg or "IYUU 查询未返回有效数据"
    logger.info(f"IYUU辅种：返回可辅种数：{len(seed_list)}")

    resolve_site = _iyuu_site_directory(plugin)
    resolved = {}
    for current_hash, seed_info in seed_list.items():
        if current_hash not in save_paths or not seed_info:
            continue
        seed_torrents = seed_info.get("torrent")
        if not isinstance(seed_torrents, list):
            seed_torrents = [seed_torrents]

        for seed in seed_torrents:
            if _transfer_stopped(plugin, generation):
                return None
            if not seed or not isinstance(seed, dict):
                continue
            if not seed.get("sid") or not seed.get("info_hash"):
                continue
            site_url, _ = plugin.iyuu_helper.get_torrent_url(seed.get("sid"))
            if site_url not in resolved:
                resolved[site_url] = resolve_site(site_url)
            site_info, mapping_reason = resolved[site_url]
            if matched_sites is not None and site_info and (not plugin._iyuu_sites or site_info.get("id") in plugin._iyuu_sites):
                matched_sites.setdefault(current_hash, set()).add(str(site_info.get("id")))
            if seed.get("info_hash") in hashs:
                continue
            execution = getattr(plugin, "_reseed_execution", None)
            if not site_info or not site_info.get('url'):
                __count(unmanaged_sites, f"SID {seed['sid']} · {mapping_reason}")
                if execution:
                    execution.filtered("unconfigured", seed['sid'])
                continue
            if plugin._iyuu_sites and site_info.get('id') not in plugin._iyuu_sites:
                __count(skipped_sites, site_info.get('name') or str(seed.get("sid")))
                if execution:
                    execution.filtered("unselected", site_info['id'])
                continue
            target_downloader = getattr(plugin, "_iyuu_auto_downloader", "") or service.name
            cache_key = success_cache_key(target_downloader, seed["info_hash"])
            if cache_key in plugin._iyuu_success_caches:
                if execution:
                    execution.filtered("success_cache")
                continue
            with operation_lock(plugin):
                cached_failure = failure_entry(plugin, seed.get("info_hash"), site_info)
                if (cached_failure and not cached_failure.get("failure_count") and
                        is_hddolby_iyuu_site(site_info) and seed.get("info_hash") not in
                        getattr(plugin, "_iyuu_failure_cache_times", {}).get("details", {})):
                    cached_failure = None  # 旧杜比取种配方的失败不阻挡新票据传输。
            if cached_failure:
                if execution:
                    execution.filtered("failure_cache")
                continue

            if candidate_handler is not None:
                candidate_handler(seed, sources[current_hash], service, site_info)
                continue

            target_service = iyuu_auto_service_info(plugin) or service
            if _transfer_stopped(plugin, generation):
                return None
            iyuu_download_torrent(plugin, seed=seed, service=target_service,
                                  save_path=save_paths[current_hash], save_category=save_category.get(current_hash),
                                  source_hash=current_hash, site_info=site_info, stop_generation=generation,
                                  source_service=service, source_added_at=sources[current_hash].get("source_added_at"),
                                   source_binding=sources[current_hash].get("source_binding"),
                                   source_name=sources[current_hash].get("source_name", ""))

    __log_counter("跳过未维护站点", unmanaged_sites)
    __log_counter("跳过未选择站点", skipped_sites)
    logger.info(f"IYUU辅种：下载器 {service.name} 辅种完成")
    return None


def complete_source(row, kind):
    """扫描与提交统一按完整度识别 TR 来源，允许已暂停的完整任务。"""
    def read(*keys):
        for key in keys:
            try:
                value = row.get(key) if isinstance(row, dict) else getattr(row, key, None)
            except KeyError:
                continue
            if value is not None:
                return value
        return None

    try:
        if kind == "transmission":
            return (float(read("percent_done", "percentDone")) == 1
                    and int(read("left_until_done", "leftUntilDone") or 0) == 0
                    and not read("error") and str(read("status")).lower() not in {"checking", "check pending"})
        return float(read("progress")) == 1
    except (ValueError, TypeError, OverflowError):
        return False


def _source_rows(service, source_hash):
    if service.type != "transmission":
        return service.instance.get_completed_torrents(ids=[source_hash])
    rows, error = service.instance.get_torrents(ids=[source_hash])
    if error or not rows:
        return []
    return [row for row in rows if complete_source(row, service.type)]


def iyuu_download_torrent(plugin, seed: dict, service: ServiceInfo, save_path: str, save_category: str,
                          source_hash: str | None = None, site_info: dict | None = None, stop_generation=None,
                          source_service=None, source_added_at=None, source_binding=None, *,
                          source_name="", wait_for_hddolby=None, cooldown_hddolby=None):
    """从站点下载种子并添加到下载器，辅种后打站点标签"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return rejected("skipped", "任务已停止，未继续处理", "prepare", "stopped")

    source_service = source_service or service
    source_binding = source_binding or binding_of(source_service)
    if source_hash and source_added_at is None:
        rows = _source_rows(source_service, source_hash)
        if not rows or len(rows) != 1:
            return rejected("skipped", "来源任务已变化，未提交", "prepare", "source_changed")
        snapshot = normalize_torrent(rows[0], source_service.name, source_service.type)
        source_added_at = snapshot.added_at
        source_name = source_name or snapshot.name

    plugin._iyuu_total += 1
    site_url, download_page = plugin.iyuu_helper.get_torrent_url(seed.get("sid"))
    if not site_url:
        receipt = _remember_iyuu_failure(plugin, seed.get("info_hash"), generation, site=site_info,
                                         diagnostics={"reason_code": "missing_site_url"})
        plugin._iyuu_fail += 1
        plugin._iyuu_cached += 1
        return rejected("failed", "IYUU 未提供站点下载地址", "fetch", "missing_site_url", **(receipt or {}))

    if not site_info:
        site_info, reason = _iyuu_site_directory(plugin)(site_url)
        if not site_info:
            return rejected("skipped", "站点未配置或无法唯一对应，未提交", "prepare", reason)
    if not site_info or not site_info.get('url'):
        return rejected("skipped", "站点未配置，未提交", "prepare", "site_unconfigured")
    if plugin._iyuu_sites and site_info.get('id') not in plugin._iyuu_sites:
        return rejected("skipped", "站点未选择，未提交", "prepare", "site_excluded")
    hddolby = is_hddolby_iyuu_site(site_info)
    if not download_page and not (hddolby or native_iyuu_site(site_info)):
        receipt = _remember_iyuu_failure(plugin, seed.get("info_hash"), generation, site=site_info,
                                         diagnostics={"reason_code": "missing_download_page"})
        plugin._iyuu_fail += 1
        plugin._iyuu_cached += 1
        return rejected("failed", "IYUU 未提供种子下载入口", "fetch", "missing_download_page", **(receipt or {}))

    plugin._iyuu_realtotal += 1
    downloader_obj = service.instance
    torrent_info, _ = downloader_obj.get_torrents(ids=[seed.get("info_hash")])
    if torrent_info:
        plugin._iyuu_exist += 1
        return rejected("skipped", "目标任务已存在", "prepare", "already_exists")

    check, checkmsg = check_site(get_url_domain(site_info["url"]))
    if check:
        logger.warning(checkmsg)
        plugin._iyuu_fail += 1
        return rejected("failed", checkmsg or "站点检查未通过", "fetch", "site_check_failed")

    execution = getattr(plugin, "_reseed_execution", None)
    budget_key = f"iyuu_site:{site_info['id']}"
    expected_hash = str(seed.get("info_hash") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{40}", expected_hash):
        plugin._iyuu_fail += 1
        return rejected("failed", "IYUU 候选缺少有效的种子 hash", "fetch", "invalid_target_hash")

    def may_request():
        return not _transfer_stopped(plugin, generation) and (
            execution is None or execution.wait_budget(budget_key, 1)
        )

    if hddolby:
        hddolby_blocked_reason = ""

        def may_request_hddolby():
            nonlocal hddolby_blocked_reason
            if _transfer_stopped(plugin, generation) or (execution is not None and execution.stopped()):
                hddolby_blocked_reason = "stopped"
                return False
            if wait_for_hddolby is not None and not wait_for_hddolby():
                hddolby_blocked_reason = "stopped" if execution is not None and execution.stopped() else "site_wait"
                return False
            hddolby_blocked_reason = ""
            return True

        def hddolby_stop_reason():
            """返回最近一次站点预算结果，不重复消费一次性预算。"""
            if hddolby_blocked_reason:
                return hddolby_blocked_reason
            if _transfer_stopped(plugin, generation) or (execution is not None and execution.stopped()):
                return "stopped"
            return ""

        try:
            content = request_hddolby_iyuu_torrent(
                site_info, seed.get("torrent_id"), source_name, may_request_hddolby,
                stop_reason=hddolby_stop_reason,
            )
            if content is None or _transfer_stopped(plugin, generation):
                return False
            try:
                actual_hash = torrent_info_hash(content)
            except ValueError:
                raise SiteDownloadError("杜比返回的内容不是有效种子", 0) from None
            if actual_hash != expected_hash:
                raise SiteDownloadError("杜比种子 info_hash 与 IYUU 候选不一致", 0,
                                        reason_code="torrent_hash_mismatch", cause_category="compatibility")
        except SiteDownloadError as error:
            if error.reason_code in {"site_wait", "stopped"}:
                return rejected("skipped", str(error), "fetch", error.reason_code)
            if _transfer_stopped(plugin, generation):
                return False
            if error.cooldown and cooldown_hddolby is not None:
                cooldown_hddolby(error.cooldown)
            return _record_iyuu_fetch_error(plugin, seed, generation, error, execution, budget_key, site=site_info)
        return submit_verified_torrent(
            plugin, content, expected_hash, service, save_path, save_category, site_info,
            source_hash, source_service, source_added_at, source_binding, generation,
        )

    fetched = _fetch_iyuu_content(plugin, seed, site_info, download_page, expected_hash, generation,
                                  execution, budget_key, may_request)
    if not isinstance(fetched, (bytes, bytearray)):
        return fetched
    return submit_verified_torrent(
        plugin, fetched, expected_hash, service, save_path, save_category, site_info,
        source_hash, source_service, source_added_at, source_binding, generation,
    )


def _fetch_iyuu_content(plugin, seed, site_info, download_page, expected_hash, generation,
                        execution, budget_key, may_request):
    """负责本站取种和内容身份核验，返回内容或已记录的失败/跳过回执。"""
    try:
        route_kind, candidates = _iyuu_download_candidates(plugin, seed, site_info, download_page, may_request)
    except SiteDownloadError as error:
        return _record_iyuu_fetch_error(plugin, seed, generation, error, execution, budget_key, site=site_info)
    if _transfer_stopped(plugin, generation):
        return False

    error_msg = "本站未返回可用的种子下载链接"
    tried = set()
    while candidates or route_kind == "direct":
        if _transfer_stopped(plugin, generation):
            return False
        if not candidates:
            route_kind = "details"
            try:
                _, candidates = _iyuu_download_candidates(
                    plugin, seed, site_info, download_page, may_request, force_page=True,
                )
            except SiteDownloadError as error:
                if str(error) == "站点正在冷却":
                    return rejected("skipped", str(error), "fetch", "site_wait")
                if (_site_fetch_failure(error) or error.reason_code or error.response_kind
                        or not isinstance(error_msg, SiteDownloadError)):
                    error_msg = error
                break
            continue
        torrent_url, use_cookie = candidates.pop(0)
        if torrent_url in tried:
            continue
        tried.add(torrent_url)
        if not may_request():
            return rejected("skipped", "任务已停止或站点正在冷却", "fetch", "site_wait")
        try:
            downloaded = download_torrent_content(
                url=torrent_url,
                cookie=site_info.get("cookie") if use_cookie else None,
                ua=site_info.get("ua") or settings.USER_AGENT,
                proxy=site_info.get("proxy"),
                site_id=site_info.get("id"),
                site_name=site_info.get("name") or "",
                inspect_response=True,
            )
            _, content, _, _, message = downloaded
        except SiteDownloadError as error:
            content, message = None, error
        if _transfer_stopped(plugin, generation):
            return False
        if str(message) == "站点正在冷却":
            return rejected("skipped", str(message), "fetch", "site_wait")
        if content and is_torrent_content(content):
            try:
                actual_hash = torrent_info_hash(content)
            except ValueError:
                message = SiteDownloadError("站点未返回有效种子文件", 0,
                                            reason_code="torrent_fetch_failed", response_kind="invalid_torrent")
            else:
                if actual_hash == expected_hash:
                    return content
                message = SiteDownloadError("种子 info_hash 与 IYUU 候选不一致", 0,
                                            reason_code="torrent_hash_mismatch")
        elif not isinstance(message, SiteDownloadError):
            message = response_error(content) if content or not message else message
        if _site_fetch_failure(message):
            error_msg = message
            break
        if isinstance(message, SiteDownloadError) or not isinstance(error_msg, SiteDownloadError):
            error_msg = message

    return _record_iyuu_fetch_error(plugin, seed, generation, error_msg, execution, budget_key, site=site_info)


def submit_verified_torrent(plugin, content, expected_hash, service, save_path, save_category,
                            site_info, source_hash, source_service, source_added_at,
                            source_binding, generation, torrent_url=None, provider="iyuu",
                            source_path=None, verified_metadata=None):
    """为已取得并核验的候选登记提交意图，再共用添加与可恢复后处理。"""
    target_binding = binding_of(service)
    seed = {"info_hash": expected_hash}
    safe_torrent_url = mask_sensitive_url(torrent_url)
    pending_key = f"{service.name}::{expected_hash}"
    submitted = False
    explicitly_rejected = False
    pre_submit_rejected = False

    def reject_prepare(state, message, code):
        nonlocal pre_submit_rejected
        pre_submit_rejected = True
        return rejected(state, message, "prepare", code)

    @coordinated
    def submit(owner, send):
        """在锁内重新认出原任务与目的下载器，然后登记意图并实际提交。"""
        nonlocal submitted, explicitly_rejected
        if _transfer_stopped(owner, generation):
            return reject_prepare("skipped", "任务已停止，未提交", "stopped")
        target = owner.service_info(service.name)
        source = target if source_service.name == service.name else owner.service_info(source_service.name)
        if not target or not source or binding_of(target) != target_binding or binding_of(source) != source_binding:
            return reject_prepare("skipped", "来源或目标下载器发生变化，未提交", "downloader_changed")
        if source_hash:
            rows = _source_rows(source, source_hash)
            if not rows or len(rows) != 1 or not source_added_at or not save_path:
                return reject_prepare("skipped", "来源下载任务不可用，未提交", "source_unavailable")
            current = normalize_torrent(rows[0], source.name, source.type)
            if (current.torrent_hash, current.added_at, current.save_path) != (
                source_hash, source_added_at, source_path or save_path,
            ):
                return reject_prepare("skipped", "来源下载任务发生变化，未提交", "source_changed")
            if task_blocked(owner, source.name, rows[0], source.type):
                return reject_prepare("skipped", "来源下载任务受保护，未提交", "protected")
            if verified_metadata:
                from ..adapter.reseed import verify_data_files

                verify_data_files(source, source_hash, verified_metadata)
            if source.name != target.name:
                target_rows, error = target.instance.get_torrents(ids=[source_hash])
                if error or not target_rows or len(target_rows) != 1:
                    return reject_prepare("skipped", "目标下载器缺少可核验来源任务，未提交", "target_source_unavailable")
                target_source = normalize_torrent(target_rows[0], target.name, target.type)
                if (target_source.save_path != save_path or target_source.torrent_hash != source_hash
                        or not complete_source(target_rows[0], target.type)):
                    return reject_prepare("skipped", "目标下载器来源身份、进度或路径发生变化，未提交", "target_source_changed")
                if task_blocked(owner, target.name, target_rows[0], target.type):
                    return reject_prepare("skipped", "目标下载器来源任务受保护，未提交", "protected")
                if verified_metadata:
                    verify_data_files(target, source_hash, verified_metadata)
        expected = seed["info_hash"]
        existing, error = target.instance.get_torrents(ids=[expected])
        if error or existing is None:
            return reject_prepare("failed", "无法确认目标下载器状态，未提交", "target_unavailable")
        if existing:
            return reject_prepare("skipped", "目标任务已存在", "already_exists")
        if target_retired(owner, target.name, expected, source_hash, source_added_at, source.name):
            return reject_prepare("skipped", "目标受删除保护，未提交", "protected")
        pending = _load_iyuu_pending(owner)
        if pending_key in pending:
            return reject_prepare("pending", "已有提交意图，等待回查与后处理", "pending_submission")
        if _transfer_stopped(owner, generation):
            return reject_prepare("skipped", "任务已停止，未提交", "stopped")
        from .reseed_state import reserve_submission

        if not reserve_submission(owner, generation):
            return reject_prepare("skipped", "本轮新增名额已用完，未提交", "limit")
        pending[pending_key] = {"downloader": target.name, "source_hash": source_hash,
                                "expected_hash": expected, "download_id": None, "binding": target_binding,
                                "source_downloader": source.name, "source_added_at": source_added_at,
                                "provider": provider, "site_id": site_info.get("id"),
                                "force_verify": provider == "pieces"}
        execution = getattr(owner, "_reseed_execution", None)
        if execution is not None:
            pending[pending_key]["reseed_task_id"] = execution.task["task_id"]
        owner.save_data(IYUU_PENDING_KEY, pending)
        if _transfer_stopped(owner, generation):
            pending.pop(pending_key, None)
            owner.save_data(IYUU_PENDING_KEY, pending)
            if execution is not None:
                from .reseed_state import release_submission

                release_submission(owner, generation)
            return reject_prepare("skipped", "任务已停止，未提交", "stopped")
        submitted = True
        receipt = send(target.instance)
        if target.type == "qbittorrent":
            accepted, _ = _normalize_qb_add_receipt(receipt, expected)
            if accepted is False:
                pending.pop(pending_key, None)
                owner.save_data(IYUU_PENDING_KEY, pending)
                if execution is not None:
                    from .reseed_state import release_submission

                    release_submission(owner, generation)
                submitted = False
                explicitly_rejected = True
                return False
        return receipt

    logger.info(f"IYUU辅种：准备添加下载任务：{safe_torrent_url}")
    try:
        download_id = iyuu_download(plugin, service=service, content=content,
                                    save_path=save_path, save_category=save_category,
                                    site_name=site_info.get("name"),
                                    expected_hash=seed.get("info_hash"),
                                    torrent_url=torrent_url, stop_generation=generation, submit=lambda send: submit(plugin, send),
                                    force_verify=provider == "pieces")
    except OPERATION_ERRORS as error:
        if not submitted:
            raise
        logger.warning(f"辅种提交回执异常，按目标 hash 回查：{type(error).__name__}")
        download_id = None
    if not download_id and submitted and not _transfer_stopped(plugin, generation):
        try:
            accepted, read_error = service.instance.get_torrents(ids=[expected_hash])
            if not read_error and accepted and len(accepted) == 1:
                download_id = expected_hash
        except OPERATION_ERRORS:
            download_id = None
    if not download_id:
        if _transfer_stopped(plugin, generation):
            return rejected("skipped", "任务已停止，未提交", "prepare", "stopped")
        if explicitly_rejected:
            if provider == "pieces":
                count_pieces_result(plugin, success=False)
            else:
                plugin._iyuu_fail += 1
            return rejected("failed", "下载器明确拒绝添加，未登记续办任务", "submission", "submission_rejected")
        if submitted:
            return rejected("pending", "提交结果未知，等待按目标 hash 回查", "submission", "submission_unknown")
        if pre_submit_rejected:
            return False
        return rejected("failed", "下载器适配器未提交候选", "prepare", "submission_not_started")

    try:
        finished = _record_accepted(plugin, pending_key, download_id, service, generation)
    except (OSError, RuntimeError, ValueError, TypeError, LookupError, SQLAlchemyError) as error:
        logger.warning(f"辅种接收回执暂未持久化，保留提交意图（{type(error).__name__}）")
        finished = False
    if not finished:
        return rejected("pending", "目标已添加，后处理尚未完成，等待续办", "postprocess", "postprocess_pending")
    return True


@coordinated
def _record_accepted(plugin, pending_key, download_id, service, generation):
    """提交与回读之间允许其他模块运行，重新核对保护再进行后处理。"""
    # 提交前的意图已落盘；即使下面写回失败，恢复仍可按预期 hash 查询目标。
    pending = _load_iyuu_pending(plugin)
    if pending_key not in pending or _transfer_stopped(plugin, generation):
        return False
    pending[pending_key]["download_id"] = download_id
    plugin.save_data(IYUU_PENDING_KEY, pending)
    return _finish_iyuu_pending(plugin, pending_key, pending[pending_key], service, generation)


def _load_iyuu_pending(plugin) -> dict:
    """读取续办登记；无记录为空，损坏数据拒绝覆盖。"""
    data = plugin.get_data(IYUU_PENDING_KEY)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise TypeError("辅种续办数据格式错误")
    return data


def _finish_iyuu_pending(plugin, key, item, service, generation) -> bool:
    """先登记真实目标，再完成校验与标签处理，失败保留续办记录。"""
    download_id = item.get("download_id") or item["expected_hash"]
    source_hash = item.get("source_hash")
    try:
        if _transfer_stopped(plugin, generation):
            return False
        if item.get("binding") and binding_of(service) != item["binding"]:
            return False
        torrents, error = service.instance.get_torrents(ids=[download_id])
        if error or not torrents or len(torrents) != 1 or task_blocked(plugin, service.name, torrents[0], service.type):
            return False
        if target_retired(plugin, service.name, download_id, source_hash,
                          item.get("source_added_at"), item.get("source_downloader", "")):
            return False
        if source_hash and iyuu_save_history(plugin, source_hash, service.name,
                                             list(dict.fromkeys([download_id, item["expected_hash"]]))) is False:
            return False
        if _transfer_stopped(plugin, generation):
            return False
        if item.get("provider") == "pieces":
            history = plugin.get_data(iyuu_history_key(source_hash)) or []
            for entry in history:
                if isinstance(entry, dict) and entry.get("downloader") == service.name:
                    entry.setdefault("providers", {})[download_id] = {
                        "provider": "pieces", "site_id": item.get("site_id"),
                        "source_downloader": item.get("source_downloader"),
                    }
            plugin.save_data(iyuu_history_key(source_hash), history)
        if item.get("force_verify"):
            finished = _postprocess_iyuu_target(plugin, service, download_id, source_hash, generation, force_verify=True)
        else:
            finished = _postprocess_iyuu_target(plugin, service, download_id, source_hash, generation)
        if not finished:
            return False
        if _transfer_stopped(plugin, generation):
            return False
        if not record_receipt(plugin, item, "added", "已确认添加，已提交后处理",
                              "postprocess", "postprocess_completed"):
            return False
        pending = _load_iyuu_pending(plugin)
        if _transfer_stopped(plugin, generation) or pending.get(key) != item:
            return False
        pending.pop(key, None)
        plugin.save_data(IYUU_PENDING_KEY, pending)
        append_iyuu_cache(plugin._iyuu_success_caches, item["expected_hash"], item.get("downloader"))
        forget_failure(plugin, item["expected_hash"])
        if item.get("provider") == "pieces":
            count_pieces_result(plugin, success=True)
        else:
            plugin._iyuu_success += 1
        return True
    except OPERATION_ERRORS as error:
        logger.error(f"IYUU辅种：目标 {download_id} 后处理未完成，保留续办记录（{type(error).__name__}）")
        return False


@coordinated
def _resume_iyuu_postprocess(plugin, generation) -> None:
    """恢复已登记目标的后处理，不重复添加种子。"""
    for key, item in list(_load_iyuu_pending(plugin).items()):
        if _transfer_stopped(plugin, generation):
            return
        if not isinstance(item, dict):
            raise TypeError("辅种续办记录格式错误")
        try:
            service = plugin.service_info(item["downloader"])
            if not service or not service.instance:
                continue
            if item.get("binding") and binding_of(service) != item["binding"]:
                continue
            identity = item.get("download_id") or item["expected_hash"]
            torrents, error = service.instance.get_torrents(ids=[identity])
            if error or torrents is None:
                continue
            if not torrents:
                if _transfer_stopped(plugin, generation):
                    return
                pending = _load_iyuu_pending(plugin)
                if pending.get(key) != item:
                    continue
                # 无论是提交前意图还是已确认目标，成功查询到目标消失都必须
                # 收敛续办记录；已接受的目标后续消失不能永久占住下一轮配额。
                if item.get("reseed_task_id"):
                    if item.get("download_id"):
                        saved = record_receipt(plugin, item, "failed", "已确认目标后来消失，结束后处理续办",
                                               "postprocess", "target_unavailable")
                    else:
                        saved = record_receipt(plugin, item, "failed", "后续回查确认目标不存在，本次提交未落地",
                                               "submission", "submission_absent")
                    if not saved:
                        continue
                if _transfer_stopped(plugin, generation):
                    return
                pending = _load_iyuu_pending(plugin)
                if pending.get(key) != item:
                    continue
                pending.pop(key, None)
                plugin.save_data(IYUU_PENDING_KEY, pending)
                continue
            _finish_iyuu_pending(plugin, key, item, service, generation)
        except OPERATION_ERRORS as error:
            logger.error(f"IYUU辅种：恢复目标 {key} 失败，保留记录（{type(error).__name__}）")


def _postprocess_iyuu_target(plugin, service, download_id, source_hash, generation, force_verify=False) -> bool:
    """兼容原后处理入口，停止和下载器能力由当前运行时注入。"""
    return finish_target(plugin, service, download_id, source_hash, generation, force_verify,
                         stopped=_transfer_stopped, is_downloader=is_downloader_type)


def iyuu_download(plugin, service: ServiceInfo, content: bytes,
                  save_path: str, save_category: str, site_name: str,
                  expected_hash: str | None = None, torrent_url: str | None = None, stop_generation=None, submit=None,
                  force_verify=False) -> str | None:
    """添加 IYUU 辅种下载任务，并用 expected_hash + 临时标签多次确认任务入库。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return None
    safe_torrent_url = mask_sensitive_url(torrent_url)
    def submit_to_service(send):
        return submit(send) if submit else send(service.instance)
    torrent_tags = plugin._iyuu_labelsafterseed.split(',')
    if official_label(plugin):
        name, _ = torrent_evidence(content)
        torrent_tags = apply_official(torrent_tags, match_official(plugin, site_name, name), protected=host_tags())
    if hasattr(plugin, '_iyuu_addhosttotag') and plugin._iyuu_addhosttotag:
        torrent_tags.append(site_name)

    if service.type == "qbittorrent":
        tag = create_temporary_tag(plugin)
        torrent_tags.append(tag)
        confirmed_hash = None

        def __find_torrent_hash():
            """通过 expected_hash 或临时标签确认新任务 hash。"""
            if expected_hash:
                try:
                    torrents, _ = service.instance.get_torrents(ids=[expected_hash])
                    if torrents:
                        return expected_hash
                except OPERATION_ERRORS as err:
                    logger.warning(f"IYUU辅种：按 expected_hash 查询任务失败：{expected_hash}（{type(err).__name__}）")
            try:
                torrent_hash = service.instance.get_torrent_id_by_tag(tags=tag)
                if torrent_hash and (not expected_hash or str(torrent_hash).lower() == expected_hash.lower()):
                    return torrent_hash
            except OPERATION_ERRORS as err:
                logger.warning(f"IYUU辅种：按临时标签查询任务失败：tag={tag}（{type(err).__name__}）")
            return None

        try:
            if _transfer_stopped(plugin, generation):
                return None
            state = submit_to_service(lambda downloader: downloader.add_torrent(content=content, download_dir=save_path,
                                                 is_paused=True, tag=torrent_tags,
                                                 category=save_category,
                                                 is_skip_checking=plugin._seed_skipverify and not force_verify))
            accepted, receipt_hash = _normalize_qb_add_receipt(state, expected_hash)
            if accepted is False:
                logger.error(
                    f"IYUU辅种：{service.name} 下载任务添加失败：expected_hash={expected_hash}，"
                    f"url={safe_torrent_url}，save_path={save_path}，category={save_category}"
                )
                return False
            if accepted is None:
                return None
            if receipt_hash:
                confirmed_hash = receipt_hash
                return receipt_hash

            for index in range(6):
                confirmed_hash = __find_torrent_hash()
                if confirmed_hash:
                    logger.info(
                        f"IYUU辅种：成功添加下载任务：hash={confirmed_hash}，站点={site_name}，"
                        f"确认方式={'expected_hash' if expected_hash and confirmed_hash == expected_hash else 'tag'}"
                    )
                    return confirmed_hash
                if index < 5 and plugin._event.wait(2):
                    return None

            logger.error(
                f"IYUU辅种：{service.name} 下载器返回已接收，但未能确认任务入库："
                f"expected_hash={expected_hash}，tag={tag}，url={safe_torrent_url}，"
                f"save_path={save_path}，category={save_category}"
            )
            return None
        finally:
            if confirmed_hash:
                release_temporary_tag(plugin, service.instance, confirmed_hash, tag, "IYUU辅种")
            else:
                forget_temporary_tag(plugin, tag)
    elif service.type == "transmission":
        torrent = submit_to_service(lambda downloader: downloader.add_torrent(content=content, download_dir=save_path,
                                               is_paused=True, labels=torrent_tags))
        return torrent.hashString if torrent else None

    logger.error(f"IYUU辅种：不支持的下载器类型：{service.type}")
    return None


def _iyuu_download_candidates(plugin, seed, site, template, may_request, *, force_page=False):
    """Resolve one strategy from the site identity and IYUU template."""
    if native_iyuu_site(site):
        try:
            return "api", [(native_iyuu_download_url(site, seed.get("torrent_id")), False)]
        except (ImportError, AttributeError):
            raise SiteDownloadError("当前 MP 宿主原生取种配方不可用", 0, reason_code="adapter_incompatible") from None
        except ValueError as error:
            reason = "site_credentials" if "未配置 API Key/Token" in str(error) else "adapter_incompatible"
            raise SiteDownloadError("站点未配置 API Key/Token" if reason == "site_credentials" else "原生取种参数不兼容",
                                    0, reason_code=reason) from None
    identity = torrent_number(seed.get("torrent_id"))
    route = template_kind(template)
    if route == "mteam":
        if site.get("_iyuu_index_id") not in (None, "mteam"):
            raise SiteDownloadError("取种 API 与 MP 站点身份不符", 0, reason_code="adapter_incompatible")
        try:
            return "api", [(mteam_iyuu_download_url(site, identity), False)]
        except (ImportError, AttributeError):
            raise SiteDownloadError("当前 MP 宿主缺少馒头取种配方", 0, reason_code="adapter_incompatible") from None
    get_site_info = getattr(getattr(plugin, "iyuu_helper", None), "get_site_info", None)
    metadata = get_site_info(seed.get("sid")) if get_site_info else {}
    if force_page or route == "details" or (
        "{rsskey}" in template and not configured_rss_key(site)
    ):
        return "details", [
            (url, True) for url in detail_urls(site, metadata.get("details_page"), identity, may_request)
        ]
    return "direct", [direct_url(site, template, identity)]


def _fetch_error_reason(message) -> str:
    """Use structured HTTP status where the host exposes it."""
    if isinstance(message, SiteDownloadError) and message.reason_code:
        return message.reason_code
    message = str(message or "")
    match = re.search(r"(?:HTTP|状态码[:：]?)\s*(\d{3})\b", message, re.IGNORECASE)
    status = int(match[1]) if match else 0
    if any(word in message for word in ("宿主", "配方不可用", "模板", "占位符", "身份不符", "ImportError", "AttributeError")):
        return "adapter_incompatible"
    if status == 401 or any(word in message for word in ("未配置 API", "未配置站点", "存取令牌", "必读公告", "Cookie 已过期")):
        return "site_credentials"
    if status == 429 or "限流" in message or "流控" in message:
        return "site_rate_limited"
    if status in (404, 410):
        return "torrent_unavailable"
    if status == 403:
        return "site_forbidden"
    if status >= 500 or status == 408 or "无响应" in message or "超时" in message:
        return "site_unavailable"
    return "torrent_fetch_failed"


def _site_fetch_failure(message) -> bool:
    """只有明确站点故障才终止本站候选，普通响应错误继续回退。"""
    return (_fetch_error_reason(message) in {"site_credentials", "site_rate_limited", "site_unavailable"}
            or (isinstance(message, SiteDownloadError)
                and (message.cause_category == "configuration"
                     or message.response_kind in {"html_login", "html_waf"})))


def _record_iyuu_fetch_error(plugin, seed, generation, message, execution, budget_key, reason_code="torrent_fetch_failed", *, site=None):
    """Separate retryable resource failures from a site-wide hold."""
    if _transfer_stopped(plugin, generation):
        return False
    if reason_code == "torrent_fetch_failed":
        reason_code = _fetch_error_reason(message)
    error = message if isinstance(message, SiteDownloadError) else None
    message = str(message or "")
    if message == "站点正在冷却":
        return rejected("skipped", message, "fetch", "site_wait")
    safe_messages = {
        "site_credentials": "站点拒绝取种或缺少对应凭据",
        "site_rate_limited": "站点取种限流，等待冷却",
        "site_unavailable": "站点取种服务暂时不可用",
        "torrent_unavailable": "站点目标资源不可用",
        "torrent_hash_mismatch": "种子 info_hash 与 IYUU 候选不一致",
        "torrent_fetch_failed": "未取得可用的种子，请检查站点下载入口",
        "adapter_incompatible": "站点取种配方与当前宿主不兼容",
        "site_forbidden": "站点拒绝取种，权限或站点防护原因待核对",
        "site_business_error": "站点返回业务错误",
        "download_ticket_missing": "站点未返回有效下载票据",
    }
    if execution and (_site_fetch_failure(error or message)
                      or reason_code in {"site_credentials", "site_rate_limited", "site_unavailable"}):
        execution.cooldown(budget_key, (error.cooldown or 300) if error is not None else 300)
    plugin._iyuu_fail += 1
    status = re.search(r"(?:HTTP|状态码[:：]?)\s*(\d{3})\b", message or "", re.IGNORECASE)
    detail = safe_messages.get(reason_code, safe_messages["torrent_fetch_failed"])
    if reason_code == "torrent_unavailable":
        detail = "站点目标资源不可用"
    if status:
        detail += f"（HTTP {status[1]}）"
    diagnostics = fields({"reason_code": reason_code, "http_status": int(status[1]) if status else None})
    if error is not None and (error.reason_code or error.response_kind or error.http_status is not None
                              or error.business_code or error.cause_category != "unknown"):
        diagnostics.update(error.diagnostics)
        detail = str(error)
    cached = _remember_iyuu_failure(plugin, seed.get("info_hash"), generation, site=site,
                                    diagnostics={"reason_code": reason_code, **diagnostics})
    if cached:
        diagnostics.update({key: cached[key] for key in ("retry_at", "retry_state", "failure_count")})
    logger.warning(f"IYUU辅种：{detail}")
    return rejected("skipped" if diagnostics["cause_category"] == "not_applicable" else "failed",
                    detail, "fetch", reason_code, **diagnostics)


def iyuu_get_download_url(plugin, seed: dict, site: dict, base_url: str, force_page: bool = False) -> str | None:
    """Keep the existing URL-only caller contract."""
    try:
        _, candidates = _iyuu_download_candidates(plugin, seed, site, base_url, lambda: True, force_page=force_page)
    except SiteDownloadError:
        return None
    return candidates[0][0] if candidates else None


def iyuu_save_history(plugin, current_hash: str, downloader: str, success_torrents: list):
    """保存 IYUU 辅种历史"""
    try:
        seed_history = plugin.get_data(key=iyuu_history_key(current_hash)) or []
        new_history = True
        for history in seed_history:
            if history and isinstance(history, dict) and str(history.get("downloader")) == downloader:
                history["torrents"] = list(set((history.get("torrents") or []) + success_torrents))
                new_history = False
                break
        if new_history:
            seed_history.append({"downloader": downloader, "torrents": list(set(success_torrents))})
        plugin.save_data(key=iyuu_history_key(current_hash), value=seed_history)
        for seed_hash in success_torrents:
            if seed_hash:
                plugin.save_data(key=iyuu_source_key(seed_hash), value=current_hash)
        return True
    except OPERATION_ERRORS as e:
        logger.error(f"IYUU辅种：保存历史失败（{type(e).__name__}）")
        return False


def success_cache_key(downloader: str, info_hash: str) -> str:
    """构造目标下载器和目标 hash 共同限定的成功缓存键。"""
    target = str(downloader or "").strip()
    identity = str(info_hash or "").strip().lower()
    return f"{target}::{identity}" if target and identity else ""


def append_iyuu_cache(cache_list: list, info_hash: str, downloader: str | None = None):
    """追加目标级 IYUU 成功缓存；两参数调用保留旧扩展入口。"""
    key = success_cache_key(downloader, info_hash) if downloader else str(info_hash or "")
    if key and key not in cache_list:
        cache_list.append(key)
        trim_seed_cache(cache_list)


def trim_seed_cache(cache_list: list):
    """裁剪辅种缓存"""
    max_items = 10000
    if len(cache_list) > max_items:
        del cache_list[:len(cache_list) - max_items]


def custom_sites() -> list:
    """获取自定义站点"""
    try:
        return list_custom_site_dicts()
    except STORAGE_ERRORS:
        return []


def update_iyuu_config(plugin, config: dict | None = None):
    """合并当前实例配置后保存缓存，读取失败时禁止覆盖业务设置。"""
    if config is None:
        config = plugin.get_config()
    if not isinstance(config, dict):
        raise TypeError("读取插件配置失败，已跳过 IYUU 缓存保存")
    config = dict(config)
    config["iyuu_permanent_error_caches"] = list(plugin._iyuu_permanent_error_caches)
    config["iyuu_error_caches"] = list(plugin._iyuu_error_caches)
    config["iyuu_success_caches"] = list(plugin._iyuu_success_caches)
    if hasattr(plugin, "_iyuu_failure_cache_times"):
        config[IYUU_FAILURE_CACHE_TIMES_KEY] = cache_times(plugin)
    plugin.update_config(config=config)


__all__ = (
    "append_iyuu_cache",
    "custom_sites",
    "iyuu_auto_seed",
    "iyuu_auto_service_info",
    "iyuu_download",
    "iyuu_download_torrent",
    "iyuu_get_download_url",
    "iyuu_save_history",
    "iyuu_seed_torrents",
    "iyuu_service_infos",
    "trim_seed_cache",
    "update_iyuu_config",
)
