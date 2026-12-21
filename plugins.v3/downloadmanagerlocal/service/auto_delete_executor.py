"""命中后的暂停、正式删除和显式恢复，逐阶段保存可核验证据。"""

from contextlib import contextmanager
from copy import deepcopy
from time import time
from uuid import uuid4

from ..adapter.auto_delete import public_snapshot, safe_error
from ..model.auto_delete import TERMINAL_STATES, Snapshot, digest
from ..storage.auto_delete_jobs import StorageError
from .auto_delete_matcher import match_rule
from .auto_delete_relations import capture_relations, retire_relations
from .coordination import operation_lock


class StaleProtection(ValueError):
    """扫描所得保护代次已被人工解除或替换。"""


def select_formal_delete_rule(runtime, snapshot, *, existing=False):
    """按当前顺序复核保护规则、完整条件和正式确认，返回第一条可执行删种规则。"""
    related = [rule for rule in runtime.settings.rules
               if rule.enabled and snapshot.downloader in rule.downloaders]

    def evaluate(rule):
        """暂停任务的实时速度不代表暂停前动态证据。"""
        candidate = rule
        if existing:
            candidate = rule.model_copy(deep=True)
            candidate.conditions.upload_kib_max = None
            candidate.conditions.tracker_error = ""
        return match_rule(candidate, snapshot, time())

    for rule in related:
        if rule.mode == "debug" and evaluate(rule).status != "no_match":
            return None, "调试规则命中或无法判断，当前种子受保护"

    for rule in related:
        if rule.mode != "delete":
            continue
        judgment = evaluate(rule)
        if judgment.status == "unknown":
            return None, "正式规则优先级中的条件无法判断，保留任务"
        if judgment.status == "no_match":
            continue
        try:
            runtime.validate_approval(rule)
        except ValueError:
            return None, "优先命中的正式规则尚未确认或确认已失效"
        return rule, ""
    return None, "当前没有已命中的正式删种规则"


@contextmanager
def operation_guard(runtime, *, recovery=False):
    """等锁期间也检查停止，取消请求不能在新周期继续执行。"""
    check = runtime.check_recovery if recovery else runtime.check
    guard = operation_lock(runtime.plugin)
    check()
    while not guard.acquire(timeout=0.2):
        check()
    try:
        check()
        yield
    finally:
        guard.release()


def other_protection(runtime, identity, job, *, coowners=True):
    """单任务确认只能越过自己的保护，不能接管其他调试或同步删除。"""
    from ..model.sync_delete import BLOCKS_KEY as SYNC_BLOCKS_KEY

    for key, block in runtime.store.blocks().items():
        if key != job["id"] and block["identity"] == identity:
            return True
    for rule_id in job.get("debug_rule_ids", []) if coowners else []:
        if rule_id != job["rule_id"] and any(rule.id == rule_id and rule.enabled and rule.mode == "debug"
                                             for rule in runtime.settings.rules):
            return True
    blocks = runtime.plugin.get_data(SYNC_BLOCKS_KEY) or {}
    if not isinstance(blocks, dict):
        raise TypeError("同步删除保护数据无法核验")
    for block in blocks.values():
        original = block.get("identity", [])
        if (block.get("downloader") == identity[0] and len(original) == 3
                and original[0] == identity[2] and original[1] == identity[3]):
            return True
    return False


def create_job(rule, snapshot, matches, now):
    """先记录原始命中状态，完整证据指纹在调用方附加采样后固定。"""
    return {"id": uuid4().hex, "state": "prepared", "stage": "prepared", "rule_id": rule.id,
            "rule_name": rule.name, "revision": rule.revision, "downloader": snapshot.downloader,
            "torrent_hash": snapshot.hash, "name": snapshot.name, "identity": snapshot.identity,
            "action": rule.action, "mode": rule.mode, "evidence": matches.reasons,
            "snapshot": public_snapshot(snapshot), "was_running": not snapshot.paused,
            "created_at": now, "updated_at": now, "error": "", "files": []}


def refetch(runtime, snapshot, rules):
    """操作前定向读取原任务的全部相关字段，锁前扫描不能代替它。"""
    need_trackers = any(rule.conditions.tracker_include or rule.conditions.tracker_exclude
                        or rule.conditions.tracker_error for rule in rules)
    items = runtime.adapter.poll(snapshot.downloader, ids=[snapshot.hash], need_trackers=need_trackers,
                                 need_seed_time=any(rule.conditions.seed_hours_min is not None for rule in rules),
                                 need_category=any(rule.conditions.category for rule in rules))
    if not items:
        return None
    if len(items) != 1 or items[0].identity != snapshot.identity:
        raise ValueError("原任务已重建、移动或下载器绑定变化")
    return items[0]


def validate_live_match(runtime, job, rule, current, *, existing):
    """新任务复核全部条件，旧暂停任务只沿用用户接受的动态历史依据。"""
    from ..model.auto_delete_policy import evidence_digest

    if evidence_digest(job) != job["evidence_fingerprint"]:
        raise ValueError("暂停前证据不完整或已变化")
    if existing:
        if (not current.paused or job.get("interfered") or not job.get("accepted_at")
                or job.get("accepted_fingerprint") != job["evidence_fingerprint"]):
            raise ValueError("暂停任务状态或历史确认已变化，需要重新观察")
        evaluated = rule.model_copy(deep=True)
        evaluated.conditions.upload_kib_max = None
        evaluated.conditions.tracker_error = ""
    else:
        evaluated = rule
    judgment = match_rule(evaluated, current, time())
    if judgment.status != "match":
        raise ValueError("操作前规则复核未通过：" + "；".join(judgment.reasons[-2:]))
    if rule.mode == "delete":
        selected, reason = select_formal_delete_rule(runtime, current, existing=existing)
        if selected is None or selected.id != rule.id or selected.revision != rule.revision:
            raise ValueError(reason or "正式规则优先级已变化，停止旧删除候选")


def capture_queue(plugin, snapshot):
    """只保存原校验项用于结束后精确清理，不覆盖事件后来写入的新项。"""
    from .recheck import load_seed_recheck_queue

    return {key: deepcopy(item) for key, item in load_seed_recheck_queue(plugin).items()
            if item.get("downloader") == snapshot.downloader and item.get("hash") == snapshot.hash}


def cleanup_queue(plugin, originals):
    """锁内 compare-and-set 移除旧队列，新建队列项继续保留。"""
    from .recheck import _queue_lock, load_seed_recheck_queue, save_seed_recheck_queue

    with _queue_lock(plugin):
        queue = load_seed_recheck_queue(plugin)
        changed = False
        for key, original in originals.items():
            if queue.get(key) == original:
                queue.pop(key)
                changed = True
        if changed:
            save_seed_recheck_queue(plugin, queue)
            if load_seed_recheck_queue(plugin) != queue:
                raise StorageError("旧校验队列清理结果未确认")


def check_protection_epoch(runtime, job, epoch):
    """每个执行检查点都要求任务代次与保护归属仍有效。"""
    current = runtime.store.get(job["id"])
    block = runtime.store.blocks().get(job["id"])
    if (current["protection_epoch"] != epoch or block is None
            or block["identity"] != job["identity"]):
        raise StaleProtection("任务保护代次已变化，作废旧扫描结果")


def execute_job(runtime, job, rule, snapshot, *, existing=False):
    """暂停与每个删除阶段先存意图，结果未知时绝不重放。"""
    store, adapter = runtime.store, runtime.adapter
    expected_epoch = job.get("protection_epoch", 0)
    try:
        runtime.check()
        with operation_guard(runtime):
            if existing:
                latest = store.get(job["id"])
                block = store.blocks().get(job["id"])
                if (latest["state"] != "approved" or latest["protection_epoch"] != expected_epoch
                        or block is None or block["identity"] != job["identity"]):
                    return latest
                job = latest
            else:
                store.save(job)
                store.protect(job)
            check_protection_epoch(runtime, job, expected_epoch)
            if other_protection(runtime, snapshot.identity, job, coowners=rule.mode == "delete"):
                raise ValueError("该任务仍受其他调试规则或同步删除保护")
            related = [item for item in runtime.settings.rules if item.enabled and snapshot.downloader in item.downloaders]
            current = refetch(runtime, snapshot, related)
            if current is None:
                job["state"] = "absent"
            else:
                validate_live_match(runtime, job, rule, current, existing=existing)
                if rule.mode == "delete":
                    runtime.check_rule(rule)
                if not existing:
                    job["was_running"] = not current.paused
                    job["before_pause"] = public_snapshot(current)
                    job["recheck_snapshot"] = capture_queue(runtime.plugin, snapshot)
                job.update(state="pausing", stage="pausing")
                check_protection_epoch(runtime, job, expected_epoch)
                store.save(job)
                paused = adapter.pause(snapshot)
                if paused is None:
                    job["state"] = "absent"
                else:
                    job.update(state="paused", stage="paused")
                    check_protection_epoch(runtime, job, expected_epoch)
                    store.save(job)
                    store.protect(job)
                    if rule.mode == "delete":
                        runtime.check_rule(rule)
                        originals = capture_relations(runtime, snapshot)
                        job["relation_keys"] = list(originals)
                        if rule.action == "data":
                            prepared = adapter.prepare_files(snapshot, runtime.settings)
                            if job.get("file_list_fingerprint") and digest(prepared) != job["file_list_fingerprint"]:
                                raise ValueError("旧文件清单已变化，不能直接重放")
                            job.update(files=prepared, file_list_fingerprint=digest(prepared), state="deleting", stage="deleting")
                            check_protection_epoch(runtime, job, expected_epoch)
                            store.save(job)
                            shared_reference_index = None
                            for offset, file_item in enumerate(job["files"]):
                                runtime.check_rule(rule)
                                check_protection_epoch(runtime, job, expected_epoch)
                                adapter.require_paused(snapshot)
                                if offset % 32 == 0 and hasattr(adapter, "build_shared_reference_index"):
                                    shared_reference_index = adapter.build_shared_reference_index(
                                        snapshot, [item["path"] for item in job["files"][offset:offset + 32]]
                                    )
                                if shared_reference_index is None:
                                    adapter.check_shared_references(snapshot, [file_item["path"]])
                                else:
                                    adapter.check_shared_references(
                                        snapshot, [file_item["path"]], shared_reference_index
                                    )
                                # Persist the attempt before crossing the filesystem boundary; an exception
                                # after unlink cannot be distinguished from a pre-delete failure after reload.
                                file_item["delete_started"] = True
                                store.save(job)
                                check_protection_epoch(runtime, job, expected_epoch)
                                outcome = adapter.delete_file(file_item, expected=snapshot)
                                file_item["absent"] = outcome == "absent"
                                file_item["deleted"] = not file_item["absent"]
                                file_item["delete_started"] = False
                                check_protection_epoch(runtime, job, expected_epoch)
                                store.save(job)
                            job["data_deleted"] = any(item["deleted"] for item in job["files"])
                        runtime.check_rule(rule)
                        check_protection_epoch(runtime, job, expected_epoch)
                        job.update(state="removing", stage="removing")
                        store.save(job)
                        adapter.remove(snapshot)
                        job["task_removed"] = True
                        job.update(state="deleted" if job["data_deleted"] else "removed", stage="settling")
                        store.save(job)
                        retire_relations(runtime, snapshot, job, originals)
                        cleanup_queue(runtime.plugin, job.get("recheck_snapshot", {}))
            job["stage"] = "finished" if job["state"] != "paused" else "paused"
            store.save(job)
            if job["state"] in {"removed", "deleted", "absent"}:
                store.unprotect(job["id"])
    except StaleProtection:
        return store.get(job["id"])
    except StorageError:
        runtime.stop.set()
        raise
    except (ValueError, RuntimeError, TypeError, OSError, KeyError, AttributeError) as error:
        job.update(state="review", error=safe_error(error))
        store.save(job)
        store.protect(job)
    except Exception as error:  # noqa: BLE001 - normalize unknown SDK failures into manual review
        job.update(state="review", error=safe_error(error))
        store.save(job)
        store.protect(job)
    return job


def release_jobs(runtime, job_ids, restore=False):
    """管理员可明确恢复原运行状态；多条任务保留逐项结果，不整批重试。"""
    originals = [runtime.store.get(job_id) for job_id in dict.fromkeys(job_ids)]
    results = []
    for original in originals:
        if isinstance(original, dict) and original.get("state") in TERMINAL_STATES:
            results.append(original)
            continue
        job = original
        try:
            with operation_guard(runtime, recovery=True):
                job = runtime.store.get(original["id"])
                if job.get("state") in TERMINAL_STATES:
                    results.append(job)
                    continue
                snapshot = Snapshot.model_validate(job["snapshot"])
                if job["id"] not in runtime.store.blocks():
                    raise ValueError("任务没有本模块活动保护")
                if restore and (job["task_removed"] or any(
                    item["deleted"] or item.get("absent") or item.get("delete_started") for item in job["files"]
                )):
                    raise ValueError("任务或部分数据已移除，不能自动恢复做种")
                if restore and job.get("was_running"):
                    if other_protection(runtime, snapshot.identity, job):
                        raise ValueError("其他规则仍保护此任务，不能恢复")
                    runtime.adapter.current(snapshot)
                    job.update(state="restoring", stage="restoring")
                    runtime.store.save(job)
                    runtime.adapter.restore(snapshot, check=runtime.check_recovery)
                job["protection_epoch"] += 1
                job.update(state="released", stage="finished", error="")
                runtime.store.save(job)
                runtime.store.unprotect(job["id"])
                runtime.samples = {key: value for key, value in runtime.samples.items()
                                   if value.get("identity") != snapshot.identity}
        except StorageError:
            raise
        except (ValueError, RuntimeError, TypeError, OSError, KeyError, AttributeError) as error:
            job.update(state="review", error=safe_error(error))
            runtime.store.save(job)
        results.append(job)
    return results
