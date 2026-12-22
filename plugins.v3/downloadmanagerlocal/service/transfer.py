"""转移做种服务实现。"""

import hashlib
import os
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.schemas import ServiceInfo
from app.sdk.logging import logger
from bencode import bdecode, bencode

from ..adapter.moviepilot import is_downloader_type
from ..model.state import record_transfer_success
from ..utils.name_cleaner import is_dirty_renamed_torrent_name
from ..utils.official_tag import (
    apply_official,
    match_official,
    official_label,
    torrent_evidence,
    transfer_release_name,
)
from ..utils.operation_errors import OPERATION_ERRORS
from ..utils.sensitive import sanitize_error
from ..utils.torrent_adapter import (
    get_hash,
    get_label,
    get_save_path,
    get_tracker_urls,
    normalize_torrent,
)
from .activity import activity_snapshot, observed
from .auto_delete_relations import target_retired
from .coordination import coordinated
from .notification_format import Card, DeliveryError, field, send_card
from .pieces import _raw_info
from .rename import _get_torrent_content_name, resolve_retry_original_name
from .site_tag import (
    _completion_trackers,
    create_temporary_tag,
    forget_temporary_tag,
    host_tags,
    official_site,
    release_temporary_tag,
)
from .transfer_candidates import select_candidates

_AUTOMATIC_DELAY_TRIGGER_SOURCES = frozenset({"兜底扫描", "事件驱动"})
_MANUAL_TRANSFER_JOB_ID = "transfer-manual"
_MANUAL_TRANSFER_ACTIVE = frozenset({"queued", "running", "stopping"})


def _manual_transfer_problem(plugin) -> str:
    """只读核验已加载配置和本地绑定，不查询下载器任务或写入系统消息。"""
    if not getattr(plugin, "_enabled", False):
        return "请先保存并启用下载中心"
    if not getattr(plugin, "_transfer_enabled", False):
        return "请先保存并启用转移做种"
    source = getattr(plugin, "_fromdownloader", "")
    target = getattr(plugin, "_todownloader", "")
    if not source or not target:
        return "请先保存源下载器和目标下载器"
    if source == target:
        return "源下载器和目标下载器不能相同"
    path = getattr(plugin, "_fromtorrentpath", "")
    if not path or not Path(path).is_dir() or not os.access(path, os.R_OK | os.X_OK):
        return "已保存的源种子目录不可访问"
    for name in (source, target):
        service = plugin.service_info(name)
        if not service or not service.instance:
            return "已保存的下载器不可用"
    return ""


def transfer_status(plugin) -> dict:
    """投影本实例真实转移状态，受理、执行结束和成功记录分别判断。"""
    lock = getattr(plugin, "_transfer_schedule_lock", None)
    if lock is None:
        return {"state": "stopped", "task_id": "", "plugin_enabled": False,
                "transfer_enabled": False, "ready": False, "message": "转移服务尚未初始化"}
    with lock:
        task = getattr(plugin, "_transfer_manual_task", None) or {}
        generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
        stopped = _transfer_stopped(plugin, generation)
        problem = _manual_transfer_problem(plugin)
        running = bool(activity_snapshot(plugin).get("transfer")
                       or getattr(plugin, "_transfer_running_generation", None) is not None)
        state = task.get("state", "idle")
        if running or state == "stopping":
            state = "stopping" if stopped else "running"
        elif stopped:
            state = "stopped"
        elif state not in _MANUAL_TRANSFER_ACTIVE:
            if not getattr(plugin, "_enabled", False) or not getattr(plugin, "_transfer_enabled", False):
                state = "disabled"
            elif problem:
                state = "blocked"
        message = task.get("message", "")
        if state in {"disabled", "blocked"}:
            message = problem
        elif state == "stopped":
            message = "转移服务已停止"
        return {"state": state, "task_id": task.get("task_id", ""),
                "plugin_enabled": bool(getattr(plugin, "_enabled", False)),
                "transfer_enabled": bool(getattr(plugin, "_transfer_enabled", False)),
                "ready": not stopped and not problem, "message": message}


def submit_transfer_once(plugin) -> dict:
    """使用宿主一次性调度受理已保存配置，重复请求不替换排队任务。"""
    from app.sdk import scheduler

    lock = getattr(plugin, "_transfer_schedule_lock", None)
    if lock is None:
        raise RuntimeError("转移服务尚未初始化")
    with lock:
        generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
        if _transfer_stopped(plugin, generation):
            raise RuntimeError("转移服务已停止，请重新检查运行状态")
        problem = _manual_transfer_problem(plugin)
        if problem:
            raise ValueError(problem)
        status = transfer_status(plugin)
        if status["state"] in _MANUAL_TRANSFER_ACTIVE:
            raise RuntimeError("转移任务已在排队或运行，请勿重复提交")
        add_job = getattr(scheduler, "add_plugin_once_job", None)
        remove_job = getattr(scheduler, "remove_plugin_once_job", None)
        if not callable(add_job) or not callable(remove_job):
            raise OSError("当前宿主不支持安全的一次性任务调度")
        task = {"task_id": uuid4().hex, "generation": generation, "state": "queued",
                "message": "已受理，等待执行；按已保存配置运行"}
        plugin._transfer_manual_task = task
        try:
            accepted = add_job(plugin.__class__.__name__, _MANUAL_TRANSFER_JOB_ID,
                               plugin._run_transfer_once, "手动转移做种", delay_seconds=0,
                               func_kwargs={"task_id": task["task_id"], "stop_generation": generation})
        except OPERATION_ERRORS as error:
            task.update(state="failed", message="单次任务调度失败，请稍后重试")
            raise OSError(task["message"]) from error
        if not accepted:
            task.update(state="failed", message="宿主调度器未受理任务，请稍后重试")
            raise OSError(task["message"])
        if _transfer_stopped(plugin, generation):
            stop_transfer_once(plugin)
            raise RuntimeError("受理期间转移服务已停止")
        return transfer_status(plugin)


def run_transfer_once(plugin, task_id: str, stop_generation: int) -> None:
    """单次回调复用原转移执行器、共享互斥及停止代次，不重放失效请求。"""
    with plugin._transfer_schedule_lock:
        task = getattr(plugin, "_transfer_manual_task", None)
        if not task or task["task_id"] != task_id or task["state"] != "queued":
            return
        if _transfer_stopped(plugin, stop_generation):
            task.update(state="stopped", message="转移服务已停止")
            return
        problem = _manual_transfer_problem(plugin)
        if problem:
            task.update(state="failed", message=problem)
            return
        task.update(state="running", message="正在按已保存配置执行")
    try:
        plugin.transfer(trigger_source="手动运行一次", stop_generation=stop_generation)
    except OPERATION_ERRORS as error:
        logger.error(f"手动转移做种执行异常：{type(error).__name__}")
        with plugin._transfer_schedule_lock:
            task.update(state="failed", message="本轮执行异常，请查看日志")
        raise
    finally:
        with plugin._transfer_schedule_lock:
            if _transfer_stopped(plugin, stop_generation):
                task.update(state="stopped", message="本轮已停止，结果以转移记录为准")
            elif task["state"] == "running":
                task.update(state="idle", message="本轮执行已结束，结果以转移记录为准")


def stop_transfer_once(plugin) -> None:
    """取消宿主排队任务，运行中的旧回调继续由停止代次收口。"""
    lock = getattr(plugin, "_transfer_schedule_lock", None)
    if lock is None:
        return
    with lock:
        task = getattr(plugin, "_transfer_manual_task", None)
        if not task or task["state"] not in _MANUAL_TRANSFER_ACTIVE:
            return
        task.update(state="stopped" if task["state"] == "queued" else "stopping",
                    message="已请求停止，等待在途操作收口")
        try:
            from app.sdk import scheduler

            remove_job = getattr(scheduler, "remove_plugin_once_job", None)
            if callable(remove_job):
                remove_job(plugin.__class__.__name__, _MANUAL_TRANSFER_JOB_ID)
        except (RuntimeError, ValueError, TypeError, OSError, AttributeError, LookupError) as error:
            logger.warning(f"取消手动转移调度异常：{type(error).__name__}")


def _transfer_stopped(plugin, generation: int) -> bool:
    """识别停止信号与已失效批次，避免重新初始化清除旧批次的取消。"""
    event = getattr(plugin, "_event", None)
    return (
        int(getattr(plugin, "_transfer_stop_generation", 0) or 0) != generation
        or (event is not None and event.is_set())
    )


def _transfer_delay_status(
    plugin,
    torrent,
    dl_type: str,
    trigger_source: str,
    now_timestamp: float | None = None,
) -> tuple[bool, float | None, int]:
    """判断自动转移是否仍需等待完成延迟，并返回年龄与延迟分钟数。"""
    try:
        delay_minutes = max(1, int(getattr(plugin, "_delay_minutes", 25) or 25))
    except (TypeError, ValueError):
        delay_minutes = 25

    if trigger_source not in _AUTOMATIC_DELAY_TRIGGER_SOURCES or dl_type != "qbittorrent":
        return False, None, delay_minutes

    try:
        completion_on = float(torrent.get("completion_on") or 0)
    except (AttributeError, TypeError, ValueError):
        return False, None, delay_minutes
    if completion_on <= 0:
        return False, None, delay_minutes

    current_timestamp = time.time() if now_timestamp is None else float(now_timestamp)
    age_minutes = (current_timestamp - completion_on) / 60
    return age_minutes < delay_minutes, age_minutes, delay_minutes


def validate_config(plugin) -> bool:
    """校验转移配置"""
    if plugin._fromtorrentpath and not Path(plugin._fromtorrentpath).exists():
        logger.error(f"源下载器种子文件保存路径不存在：{plugin._fromtorrentpath}")
        plugin.systemmessage.put(f"源下载器种子文件保存路径不存在：{plugin._fromtorrentpath}", title="自动转移做种")
        return False
    if plugin._fromdownloader == plugin._todownloader:
        logger.error("源下载器和目的下载器不能相同")
        plugin.systemmessage.put("源下载器和目的下载器不能相同", title="自动转移做种")
        return False
    return True


def _validated_transfer_metadata(content: bytes, expected_hash: str) -> tuple[dict, set[str]]:
    """按原始 info 编码核验源身份，兼容 v1、纯 v2 及混合种子 hash。"""
    try:
        raw_info = _raw_info(content)
        info = bdecode(raw_info, decode=0)
        if not isinstance(info, dict):
            raise TypeError("种子 info 不是字典")
        hashes = {hashlib.sha1(raw_info).hexdigest()}
        if info.get(b"meta version") == 2:
            v2_hash = hashlib.sha256(raw_info).hexdigest()
            hashes = {v2_hash, v2_hash[:40]}
            if b"pieces" in info:
                hashes.add(hashlib.sha1(raw_info).hexdigest())
        if str(expected_hash or "").strip().lower() not in hashes:
            raise ValueError("种子文件 info hash 与源任务不符")
        metadata = bdecode(content)
        if not isinstance(metadata, dict):
            raise TypeError("种子元数据不是字典")
        return metadata, hashes
    except OPERATION_ERRORS as error:
        raise ValueError("种子元数据或源任务身份无法核验") from error


def _encode_transfer_metadata(metadata: dict, original: bytes) -> bytes:
    """仅重组顶层 Tracker 元数据，保留 info 原始字节及真实 hash。"""
    raw_info = _raw_info(original)
    entries = sorted(metadata.items(), key=lambda item: item[0].encode("utf-8") if isinstance(item[0], str) else item[0])
    return b"d" + b"".join(bencode(key) + (raw_info if key in ("info", b"info") else bencode(value))
                           for key, value in entries) + b"e"


def download_torrent(plugin, service: ServiceInfo, content: bytes,
                     save_path: str, torrent, stop_generation: int | None = None) -> str | None:
    """添加目标任务前核对所属批次仍有效。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return None
    if not service or not service.instance:
        return None
    downloader = service.instance
    from_service = plugin.service_info(plugin._fromdownloader)
    new_tag = list(plugin._torrent_tags or [])
    if plugin._remainoldtag:
        new_tag = list(dict.fromkeys([*plugin.get_label(torrent, from_service.type), *new_tag]))
    if official_label(plugin):
        name, announces = torrent_evidence(content)
        try:
            trackers = _completion_trackers(torrent, from_service.type)
        except OPERATION_ERRORS as error:
            logger.warning(f"转种来源 Tracker 列表读取失败，保留原角色标签：{type(error).__name__}")
        else:
            if not trackers and isinstance(torrent, dict) and torrent.get("tracker"):
                trackers = [torrent["tracker"]]
            site = official_site(plugin, [*announces, *trackers], {})
            task_name = torrent.get("name") if isinstance(torrent, dict) else getattr(torrent, "name", "")
            label = match_official(plugin, site, transfer_release_name(name, task_name))
            new_tag = apply_official(new_tag, label, protected=host_tags())
    if is_downloader_type("qbittorrent", service=service):
        tag = create_temporary_tag(plugin)
        torrent_hash = None
        try:
            new_tag.append(tag)
            if plugin._remainoldcat:
                torrent_category = plugin.get_category(torrent, from_service.type)
            else:
                torrent_category = None
            if _transfer_stopped(plugin, generation):
                return None
            state = downloader.add_torrent(content=content,
                                           download_dir=save_path,
                                           is_paused=True,
                                           tag=new_tag,
                                           category=torrent_category,
                                           is_skip_checking=plugin._seed_skipverify)
            if not state:
                return None
            torrent_hash = downloader.get_torrent_id_by_tag(tags=tag)
            if not torrent_hash:
                logger.error(f"{downloader} 下载任务添加成功，但获取任务信息失败！")
                return None
            return torrent_hash
        finally:
            if torrent_hash:
                release_temporary_tag(plugin, downloader, torrent_hash, tag, "转移做种")
            else:
                forget_temporary_tag(plugin, tag)
    elif is_downloader_type("transmission", service=service):
        if _transfer_stopped(plugin, generation):
            return None
        torrent = downloader.add_torrent(content=content,
                                         download_dir=save_path,
                                         is_paused=True,
                                         labels=new_tag)
        if not torrent:
            return None
        else:
            return torrent.hashString

    logger.error("不支持的下载器类型")
    return None


def post_transfer_process(plugin, to_service: ServiceInfo, torrent_hash: str,
                          stop_generation: int | None = None):
    """目标任务后处理逐步响应停止信号。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return False
    if not torrent_hash or not to_service or not to_service.instance:
        return False

    dl = to_service.instance
    dl_type = to_service.type

    try:
        if dl_type == "qbittorrent":
            torrents, error = dl.get_torrents(ids=[torrent_hash])
            if error or not torrents:
                logger.warning(f"转移后处理：无法获取种子信息 hash={torrent_hash}")
                return False
            torrent = torrents[0]
            torrent_name = torrent.get("name", "")
            torrent_tags = get_label(torrent, dl_type)
            trackers = get_tracker_urls(torrent, dl_type)
            save_path = get_save_path(torrent, dl_type)
        else:
            torrents, error = dl.get_torrents(ids=[torrent_hash])
            if error or not torrents:
                return False
            torrent = torrents[0]
            torrent_name = torrent.name
            torrent_tags = get_label(torrent, dl_type)
            trackers = get_tracker_urls(torrent, dl_type)
            save_path = get_save_path(torrent, dl_type)
    except OPERATION_ERRORS as e:
        logger.error(f"转移后处理：获取种子信息失败 hash={torrent_hash}: {sanitize_error(e)}")
        return False

    if not torrent_name:
        return False

    if _transfer_stopped(plugin, generation):
        return False
    if plugin._rename_enabled:
        plugin._rename_torrent(dl, dl_type, torrent_hash, torrent_name, save_path)

    if _transfer_stopped(plugin, generation):
        return False
    if plugin._tag_enabled:
        plugin._tag_torrent(dl, dl_type, torrent_hash, torrent_tags, trackers)
    return True


def _complete_transfer(plugin, from_downloader, to_service, source_hash: str,
                       download_id: str, generation: int) -> bool:
    """完成当前目标任务的后处理，停止后保留源任务供下次续办。"""
    if _transfer_stopped(plugin, generation):
        return False
    if not post_transfer_process(plugin, to_service, download_id, generation):
        return False
    if _transfer_stopped(plugin, generation):
        return False
    to_downloader = to_service.instance
    if is_downloader_type("qbittorrent", service=to_service):
        if plugin._seed_skipverify:
            if plugin._seed_autostart:
                plugin._register_seed_recheck(to_service.name, [download_id], "transfer")
        else:
            if to_downloader.recheck_torrents(ids=[download_id]) is False:
                return False
            if _transfer_stopped(plugin, generation):
                return False
            plugin._register_seed_recheck(to_service.name, [download_id], "transfer")
    else:
        plugin._register_seed_recheck(to_service.name, [download_id], "transfer")
    if _transfer_stopped(plugin, generation):
        return False
    return not plugin._deletesource or from_downloader.delete_torrents(delete_file=False, ids=[source_hash]) is not False


def _finish_saved_transfer(plugin, from_service, to_service, source_hash, download_id, generation):
    """先落盘目标身份，后处理失败时保留续办记录和源任务。"""
    _save_transfer_state(plugin, from_service, to_service, source_hash, download_id, False)
    try:
        completed = _complete_transfer(
            plugin, from_service.instance, to_service, source_hash, download_id, generation,
        )
    except (OSError, RuntimeError, ValueError, TypeError) as error:
        logger.error(f"转移后处理失败，保留源任务与续办记录 {source_hash}: {error}")
        return False
    _save_transfer_state(plugin, from_service, to_service, source_hash, download_id, completed)
    return completed


def _save_transfer_state(plugin, from_service, to_service, source_hash: str,
                         download_id: str, completed: bool) -> None:
    """保存真实阶段，已创建但未收尾的目标任务不会被当成普通重复项删除源。"""
    plugin.save_data(
        key=f"{from_service.name}-{source_hash}",
        value={
            "to_download": to_service.name,
            "to_download_id": download_id,
            "delete_source": bool(completed and plugin._deletesource),
            "delete_duplicate": plugin._deleteduplicate,
            "transfer_state": "completed" if completed else "stopped_after_add",
        },
    )


@observed("transfer")
def transfer(plugin, trigger_source: str = "手动/定时", stop_generation=None):
    """开始转移做种"""
    logger.info(f"开始转移做种任务，触发来源：{trigger_source} ...")
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return

    if not validate_config(plugin):
        return

    from_service = plugin.service_info(plugin._fromdownloader)
    from_downloader: Any | None = from_service.instance if from_service else None
    to_service = plugin.service_info(plugin._todownloader)
    to_downloader: Any | None = to_service.instance if to_service else None

    if not from_downloader or not to_downloader:
        return

    torrents = from_downloader.get_completed_torrents()
    if _transfer_stopped(plugin, generation):
        return
    return _transfer_snapshot(plugin, torrents, from_service, to_service, trigger_source, generation)


@coordinated
def _transfer_snapshot(plugin, torrents, from_service, to_service, trigger_source, generation):
    """准备列表已在锁外读取；后处理、重复判断和删源继续共享互斥。"""
    if _transfer_stopped(plugin, generation) or not validate_config(plugin):
        return
    if torrents:
        logger.info(f"下载器 {from_service.name} 已做种的种子数：{len(torrents)}")
    else:
        logger.info(f"下载器 {from_service.name} 没有已做种的种子")
        return

    trans_torrents = select_candidates(plugin, from_service, torrents, trigger_source, generation,
                                      stopped=_transfer_stopped, delay_status=_transfer_delay_status)
    if trans_torrents:
        logger.info(f"需要转移的种子数：{len(trans_torrents)}")
        total = len(trans_torrents)
        success = 0
        fail = 0
        skip = 0
        del_dup = 0
        failures = []

        for torrent_item in trans_torrents:
            item_success, reason, item_skip, item_duplicate, halt = _execute_transfer_item(
                plugin, from_service, to_service, torrent_item, generation)
            success += item_success
            if reason:
                fail += 1
                if len(failures) < 5:
                    raw = torrent_item["torrent"]
                    name = raw.get("name") if isinstance(raw, dict) else getattr(raw, "name", "")
                    failures.append(f"{field(name or torrent_item['hash'], 96)}：{reason}")
            skip += item_skip
            del_dup += item_duplicate
            if halt:
                break

        record_transfer_success(
            plugin,
            success,
            fallback=trigger_source == "兜底扫描",
        )

        if plugin._notify:
            if fail > len(failures):
                failures.append(f"另有 {fail - len(failures)} 条失败记录未展开")
            title = ("⏹ 下载中心 · 转移做种已停止" if _transfer_stopped(plugin, generation) else
                     "⚠️ 下载中心 · 转移做种完成（有失败）" if fail else "✅ 下载中心 · 转移做种完成")
            try:
                send_card(plugin, Card(title, (
                    f"{field(from_service.name, 60)} → {field(to_service.name, 60)}",
                    f"成功 {success} · 失败 {fail} · 跳过 {skip}", f"去重 {del_dup} · 共计 {total}",
                ), tuple(failures), notice_type='transfer', details_title='失败明细',
                    variables={"status": 'cancelled' if _transfer_stopped(plugin, generation) else
                                   'partial' if fail else 'completed', "trigger": trigger_source,
                                   "source_downloader": field(from_service.name, 60), "target_downloader": field(to_service.name, 60),
                                   "success": success, "failed": fail, "skipped": skip, "deduplicated": del_dup, "total": total},
                    fields=(('触发方式', trigger_source, False), ('转移成功', success, False), ('转移失败', fail, False),
                            ('本轮跳过', skip, False), ('本轮去重', del_dup, False), ('任务总数', total, True),
                            ('转移方向', f'{field(from_service.name, 60)} → {field(to_service.name, 60)}', True))))
            except DeliveryError as error:
                logger.warning(f"转移做种结果通知失败：{error}")
    else:
        logger.info("没有需要转移的种子")

    if _transfer_stopped(plugin, generation):
        logger.info("转移做种任务已停止，未继续执行重命名补刀")
        return
    plugin._retry_failed_renames(to_service)

    logger.info("转移做种任务执行完成")


def _execute_transfer_item(plugin, from_service, to_service, torrent_item, generation):
    """处理单个候选，明确返回计数与是否停止批次，保护顺序保持。"""
    from_downloader, to_downloader = from_service.instance, to_service.instance
    success = skip = del_dup = 0
    fail = ""
    if _transfer_stopped(plugin, generation):
        return success, fail, skip, del_dup, True
    source_snapshot = normalize_torrent(torrent_item["torrent"], from_service.name, from_service.type)
    if target_retired(plugin, to_service.name, torrent_item["hash"], torrent_item["hash"],
                      source_snapshot.added_at or None, from_service.name):
        skip += 1
        return success, fail, skip, del_dup, False
    torrent_file = Path(plugin._fromtorrentpath) / f"{torrent_item.get('hash')}.torrent"
    if not torrent_file.exists():
        logger.error(f"种子文件不存在：{torrent_file}")
        fail = "种子文件不存在"
        return success, fail, skip, del_dup, False

    try:
        content = torrent_file.read_bytes()
        torrent_main, valid_hashes = _validated_transfer_metadata(content, torrent_item["hash"])
    except (OSError, ValueError) as error:
        logger.warning(f"转种元数据核验失败，保留源任务 {torrent_item['hash']}：{type(error).__name__}")
        fail = "种子元数据核验失败"
        return success, fail, skip, del_dup, False

    torrent_info, poll_error = to_downloader.get_torrents(ids=sorted(valid_hashes))
    if _transfer_stopped(plugin, generation):
        return success, fail, skip, del_dup, True
    if poll_error or torrent_info is None:
        logger.warning(f"目标任务查询失败，保留源任务：{torrent_item.get('hash')}")
        fail = "目标下载器查询失败"
        return success, fail, skip, del_dup, False
    matching_targets = [
        target for target in torrent_info or []
        if str(get_hash(target, to_service.type) or "").strip().lower() in valid_hashes
    ]
    if matching_targets:
        matched_hashes = {
            str(get_hash(target, to_service.type) or "").strip().lower():
            str(get_hash(target, to_service.type) or "").strip()
            for target in matching_targets
        }
        if len(matched_hashes) > 1:
            fail = "等价目标 hash 存在多个任务，保留源任务供复核"
            return success, fail, skip, del_dup, False
        previous = plugin.get_data(f"{from_service.name}-{torrent_item.get('hash')}") or {}
        if (
            isinstance(previous, dict)
            and previous.get("transfer_state") == "stopped_after_add"
            and previous.get("to_download") == to_service.name
            and str(previous.get("to_download_id") or "").strip().lower() in valid_hashes
        ):
            download_id = next(iter(matched_hashes.values()))
            completed = _finish_saved_transfer(
                plugin, from_service, to_service, torrent_item["hash"], download_id, generation,
            )
            if not completed:
                fail = "目标任务后处理未完成，已保留源任务"
                return success, fail, skip, del_dup, True
            success += 1
            return success, fail, skip, del_dup, False
        if plugin._deleteduplicate:
            if _transfer_stopped(plugin, generation):
                return success, fail, skip, del_dup, True
            logger.info(f"删除重复的源下载器任务（不含文件）：{torrent_item.get('hash')} ...")
            if from_downloader.delete_torrents(delete_file=False, ids=[torrent_item.get('hash')]) is False:
                fail = "重复源任务移除失败"
            else:
                del_dup += 1
        else:
            logger.info(f"{torrent_item.get('hash')} 已在目的下载器中，跳过 ...")
            skip += 1
        return success, fail, skip, del_dup, False

    download_dir = plugin.convert_save_path(torrent_item.get('save_path'),
                                            plugin._frompath,
                                            plugin._topath)
    if not download_dir:
        logger.error(f"转换保存路径失败：{torrent_item.get('save_path')}")
        fail = "保存路径转换失败"
        return success, fail, skip, del_dup, False

    if is_downloader_type("qbittorrent", service=from_service):
        main_announce = torrent_main.get('announce')

        if not main_announce:
            logger.info(f"{torrent_item.get('hash')} 未发现tracker信息，尝试补充tracker信息...")
            fastresume_file = Path(plugin._fromtorrentpath) / f"{torrent_item.get('hash')}.fastresume"
            if not fastresume_file.exists():
                logger.warning(f"fastresume文件不存在：{fastresume_file}")
                fail = "缺少 Tracker 恢复文件"
                return success, fail, skip, del_dup, False
            try:
                fastresume = fastresume_file.read_bytes()
                torrent_fastresume = bdecode(fastresume)
                fastresume_trackers = torrent_fastresume.get('trackers')
                if isinstance(fastresume_trackers, list) \
                        and len(fastresume_trackers) > 0 \
                        and fastresume_trackers[0]:
                    torrent_main['announce'] = fastresume_trackers[0][0]
                    if len(fastresume_trackers) > 1 or len(fastresume_trackers[0]) > 1:
                        torrent_main['announce-list'] = fastresume_trackers
                    content = _encode_transfer_metadata(torrent_main, content)
            except OPERATION_ERRORS as err:
                logger.error(f"解析fastresume文件 {fastresume_file} 出错：{sanitize_error(err)}")
                fail = "Tracker 恢复文件解析失败"
                return success, fail, skip, del_dup, False

    if _transfer_stopped(plugin, generation):
        return success, fail, skip, del_dup, True
    logger.info(f"添加转移做种任务到下载器 {to_service.name}：{torrent_file}")
    download_id = download_torrent(plugin, service=to_service,
                                   content=content,
                                   save_path=download_dir,
                                   torrent=torrent_item.get('torrent'),
                                   stop_generation=generation)
    if not download_id:
        if _transfer_stopped(plugin, generation):
            return success, fail, skip, del_dup, True
        fail = "目标下载器未接受任务"
        logger.error(f"添加下载任务失败：{torrent_file}")
        return success, fail, skip, del_dup, False
    if str(download_id).strip().lower() not in valid_hashes:
        fail = "添加回执与源 Hash 不符"
        logger.error(f"转种添加回执 hash 与源元数据不符，保留源任务：{torrent_item['hash']}")
        return success, fail, skip, del_dup, False
    completed = _finish_saved_transfer(
        plugin, from_service, to_service, torrent_item["hash"], download_id, generation,
    )
    if not completed:
        fail = "目标任务后处理未完成，已保留源任务"
        logger.warning(f"转移尚未完成：目标任务 {download_id} 已创建，源任务保留，下次续办后处理")
        return success, fail, skip, del_dup, True
    success += 1
    return success, fail, skip, del_dup, False


def retry_pending_renames(plugin):
    """独立补刀重命名，避免转移扫描提前返回时跳过旧污染记录修复。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    if not plugin._todownloader:
        return {"code": 1, "success": False, "msg": "未配置目标下载器", "history": 0, "dirty": 0, "total": 0}
    try:
        to_service = plugin.service_info(plugin._todownloader)
        if not to_service or not to_service.instance:
            logger.warning("转移做种兜底服务：目标下载器不可用，跳过重命名补刀")
            return {"code": 1, "success": False, "msg": "目标下载器不可用，已跳过补刀", "history": 0, "dirty": 0, "total": 0}
        history_result = plugin._retry_failed_renames(to_service) or {}
        if _transfer_stopped(plugin, generation):
            completed = int(history_result.get("success", 0) or 0)
            return {"code": 2, "success": False, "msg": "补刀已停止，不继续扫描新任务", "history": completed,
                    "dirty": 0, "total": completed}
        dirty_result = retry_dirty_torrent_names(plugin, to_service) or {}
        history_count = int(history_result.get("success", 0) or 0)
        dirty_count = int(dirty_result.get("success", 0) or 0)
        history_failed = int(history_result.get("failed", 0) or 0)
        dirty_failed = int(dirty_result.get("failed", 0) or 0)
        skipped = int(history_result.get("skipped", 0) or 0) + int(dirty_result.get("skipped", 0) or 0)
        total = history_count + dirty_count
        failed = history_failed + dirty_failed
        errors = list(history_result.get("errors", []) or []) + list(dirty_result.get("errors", []) or [])
        code = 0 if failed == 0 else (2 if total > 0 else 1)
        return {
            "code": code,
            "success": code == 0,
            "msg": f"补刀完成：成功 {total} 个，失败 {failed} 个，跳过 {skipped} 个",
            "history": history_count,
            "dirty": dirty_count,
            "total": total,
            "attempted": int(history_result.get("attempted", 0) or 0) + int(dirty_result.get("attempted", 0) or 0),
            "failed": failed,
            "skipped": skipped,
            "errors": errors,
        }
    except OPERATION_ERRORS as e:
        logger.error(f"转移做种兜底服务：重命名补刀失败: {sanitize_error(e)}")
        return {"code": 1, "success": False, "msg": f"补刀失败: {sanitize_error(e)}", "history": 0, "dirty": 0, "total": 0, "attempted": 0, "failed": 1, "skipped": 0, "errors": [str(e)]}


def retry_dirty_torrent_names(plugin, to_service: ServiceInfo):
    """扫描目标下载器当前任务名，补刀不在历史记录里的副标题污染任务。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    result = {"attempted": 0, "success": 0, "failed": 0, "skipped": 0, "errors": []}
    if not plugin._rename_enabled or not to_service or not to_service.instance:
        return result
    dl = to_service.instance
    dl_type = to_service.type
    try:
        torrents, _ = dl.get_torrents()
    except OPERATION_ERRORS as e:
        logger.error(f"转移做种兜底服务：获取目标下载器任务失败: {sanitize_error(e)}")
        return result
    if not torrents or _transfer_stopped(plugin, generation):
        return result

    for torrent in torrents:
        if _transfer_stopped(plugin, generation):
            break
        torrent_name = torrent.get("name", "") if dl_type == "qbittorrent" else torrent.name
        if not is_dirty_renamed_torrent_name(torrent_name):
            continue
        torrent_hash = plugin.get_hash(torrent, dl_type)
        if not torrent_hash:
            logger.warning(f"转移做种兜底服务：发现副标题污染任务但无 hash，跳过重命名 name={torrent_name}")
            continue
        is_archived = getattr(plugin, "is_rename_archived", None)
        if callable(is_archived) and is_archived(torrent_hash):
            result["skipped"] += 1
            continue
        result["attempted"] += 1
        save_path = plugin.get_save_path(torrent, dl_type)
        logger.info(f"转移做种兜底服务：发现脏种子名，补刀处理 hash={torrent_hash} name={torrent_name}")
        try:
            retry_name = resolve_retry_original_name(
                plugin,
                torrent_hash,
                torrent_name,
                _get_torrent_content_name(torrent, dl_type),
            )
            if not retry_name:
                logger.warning(f"转移做种兜底服务：原始发布名污染且无可信候选，跳过重命名 hash={torrent_hash}")
                record_failure = getattr(plugin, "record_rename_failure", None)
                if callable(record_failure):
                    record_failure(torrent_hash, torrent_name, "NO_TRUSTED_SOURCE", "原始发布名污染且无可信候选")
                result["failed"] += 1
                result["errors"].append(f"{torrent_hash}: 无可信原始名称")
                continue
            if _transfer_stopped(plugin, generation):
                break
            if plugin._rename_torrent(
                dl, dl_type, torrent_hash,
                retry_name,
                save_path
            ):
                result["success"] += 1
            else:
                result["failed"] += 1
                result["errors"].append(f"{torrent_hash}: 重命名失败")
        except OPERATION_ERRORS as e:
            logger.error(f"转移做种兜底服务：脏种子名补刀失败 hash={torrent_hash} name={torrent_name}: {sanitize_error(e)}")
            result["failed"] += 1
            result["errors"].append(f"{torrent_hash}: {sanitize_error(e)}")
            record_failure = getattr(plugin, "record_rename_failure", None)
            if callable(record_failure):
                record_failure(torrent_hash, torrent_name, "RENAME_API_FAILED", str(e))
    if result["success"]:
        logger.info(f"转移做种兜底服务：脏种子名补刀完成，成功 {result['success']} 个，失败 {result['failed']} 个")
    if result["skipped"]:
        logger.info(f"转移做种兜底服务：跳过已归档补刀记录 {result['skipped']} 个")
    return result


def fallback_transfer(plugin):
    """转移做种兜底扫描包装函数"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0)
    retry_pending_renames(plugin)
    if not _transfer_stopped(plugin, generation):
        transfer(plugin, trigger_source="兜底扫描", stop_generation=generation)


def delayed_transfer(plugin, stop_generation=None):
    """事件延迟入口固定创建代次，重载后的旧回调不得取得新代次。"""
    generation = int(getattr(plugin, "_transfer_stop_generation", 0) or 0) if stop_generation is None else stop_generation
    if _transfer_stopped(plugin, generation):
        return None
    return transfer(plugin, trigger_source="事件驱动", stop_generation=generation)


__all__ = (
    "delayed_transfer",
    "download_torrent",
    "fallback_transfer",
    "post_transfer_process",
    "retry_pending_renames",
    "transfer",
    "validate_config",
)
