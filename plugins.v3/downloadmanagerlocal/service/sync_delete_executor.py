"""同步删除分阶段执行器，保留逐目标复核、保存检查点与失败恢复。"""

from pathlib import PurePosixPath
from time import time

from ..model.sync_delete import (
    BLOCKS_KEY,
    MEDIA_EXTENSIONS,
    PLAN_VERSION,
    DeleteRejected,
    DeleteRetryable,
    DeleteSkipped,
    fingerprint,
    mapped_scope,
    text,
)
from ..model.sync_delete_review import native_delete_rejection, side_effect_rejection
from .coordination import operation_lock
from .muvyo_sync import confirm_deep_delete
from .sync_delete_planner import (
    check_history_plan,
    check_sidecar_references,
    check_source_download_references,
    relation_records,
    require_completed_task,
)


class DeleteExecutor:
    """只执行已受理任务；准入、排队和失败结算仍由运行队列负责。"""

    def __init__(self, runtime, job, config, adapter, plan_builder, log):
        """固定本轮配置和适配器，复用运行队列的持久化与停止检查。"""
        self.runtime = runtime
        self.plugin = runtime.plugin
        self.job = job
        self.config = config
        self.adapter = adapter
        self.plan_builder = plan_builder
        self.log = log
        self.plan = None
        self.record_ids = set()
        self.source_validator = None
        self.source_paths = set()

    def _check(self):
        """每个原检查点都复验本轮配置及停止信号。"""
        self.runtime.check(self.config)

    def _save(self):
        """每个原保存点都确认当前任务状态持久化。"""
        self.runtime.save(self.job)

    def _begin_write(self):
        """写前持久化结果未知标记，外部异常不能被降级为无需处理。"""
        self._check()
        self.job["side_effect_operation"] = "external_write_pending"
        if not self.job.get("side_effects_started"):
            self.job["side_effects_started"] = True
            self._save()

    def _source_check(self, *, required=False, target=None):
        """源删除通道复核任务和文件，下载记录不能绕过此通道验证。"""
        if self.source_validator is not None:
            self.source_validator(self.plugin, self.plan, self.adapter, target=target)
        elif required:
            raise DeleteRejected("下载记录清单缺少源删除通道验证")

    def _check_tasks_complete(self):
        """实体写入前再次确认任务身份与完成态。"""
        for task in self.plan["tasks"]:
            if task["status"] == "removed":
                continue
            current = self.adapter.torrent(task["downloader"], task["id"])
            if current is None or current["identity"] != task["identity"]:
                raise DeleteSkipped("关联下载任务身份消失或变化，停止旧删除任务")
            require_completed_task(current)

    def _prepare(self):
        """开始处理，复验或生成计划，并在执行实体前保存关联清单。"""
        self._check()
        reason = native_delete_rejection(self.job)
        if reason:
            raise DeleteRejected(reason)
        self.job.update(state="running", updated_at=time())
        self.log.info(f"同步删除开始处理 {_log_target(self.job)}")
        if not self.job.get("plan"):
            if (self.job["event"].get("plan_version") != PLAN_VERSION
                    or self.job["event"].get("config_fingerprint") != fingerprint(self.config)):
                raise DeleteRejected("旧事件缺少当前版本或配置快照，不能直接重试")
            self.job["plan"] = self.plan_builder(self.plugin, self.job["event"], self.config, self.adapter)
        self.plan = self.job["plan"]
        self.source_paths = {item["path"] for item in self.plan["source_files"]}
        if self.plan.get("version") != PLAN_VERSION:
            raise DeleteRejected("旧版本删除计划需人工核验，不能直接重试")
        if self.plan["config_fingerprint"] != fingerprint(self.config):
            raise DeleteRejected("任务配置快照与当前配置不同")
        self._save()
        self.log.info(f"同步删除关联完成 {_log_target(self.job)}：网盘 {len(self.plan['cloud_files'])} 项、"
                      f"本地 {len(self.plan['source_files'])} 项、种子 {len(self.plan['tasks'])} 个、"
                      f"整理记录 {len(self.plan['records'])} 条")

    def _verify_resume(self):
        """断点执行前复验已处理路径、下载任务身份和新增引用。"""
        for scope_path in self.job["event"]["paths"]:
            if self.plan.get("channel") == "download":
                continue
            scope = mapped_scope(scope_path, self.config)
            if self.adapter.lookup("local", scope["local_path"], scope["local"]) is not None:
                raise DeleteSkipped("媒体库路径重新出现，停止旧删除任务")
        for target in self.plan["cloud_files"] + self.plan["source_files"]:
            current = self.adapter.lookup(target["storage"], target["path"], target["root"])
            if target["status"] in {"deleted", "absent"} and current is not None:
                raise DeleteSkipped("已处理路径出现新文件，停止旧任务重试")
            if current is not None and current.get("identity") != target.get("identity"):
                raise DeleteSkipped("文件身份已变化，停止旧删除任务")
        self.record_ids = {record["id"] for record in self.plan["records"]}
        check_history_plan(self.plan, self.adapter, self.job.get("records_done", ()), config=self.config)
        for target in self.plan["source_files"]:
            if any(row["id"] not in self.record_ids for row in self.adapter.histories(source=target["path"])):
                raise DeleteSkipped("源文件已有其它整理记录引用，停止旧任务重试")
        check_source_download_references(self.plan, self.adapter)
        newly_retained_files = False
        for task in self.plan["tasks"]:
            current = self.adapter.torrent(task["downloader"], task["id"])
            if current is None:
                if task["status"] == "removed":
                    continue
                raise DeleteSkipped("关联下载任务消失，身份无法复核")
            if task["status"] == "removed":
                raise DeleteSkipped("已移除的下载任务被重建，停止旧任务重试")
            if current["identity"] != task["identity"]:
                raise DeleteSkipped("关联下载任务身份已变化，停止旧任务重试")
            require_completed_task(current)
            previous_files, current_files = set(task["files"]), set(current["files"])
            if not previous_files.issubset(current_files):
                raise DeleteSkipped("关联下载任务文件清单减少，停止旧任务重试")
            delete_files = set(task.get("delete_files") or ())
            if not delete_files:
                delete_files = self.source_paths & previous_files
            if not delete_files.issubset(current_files):
                raise DeleteSkipped("待删文件已不属于关联下载任务，停止旧任务重试")
            remaining = [path for path in current_files - delete_files
                         if PurePosixPath(path).suffix.lower() in MEDIA_EXTENSIONS
                         and self.adapter.lookup("local", path, self.adapter.source_root(path)) is not None]
            newly_retained_files = newly_retained_files or any(
                path not in previous_files for path in remaining)
            action = "pause" if remaining or not self.config["sync_delete_torrents"] else task["action"]
            if task.get("action") == "pause":
                action = "pause"
            if task["files"] != sorted(current_files) or task.get("remaining") != len(remaining) or task["action"] != action:
                task.update(files=sorted(current_files), remaining=len(remaining), action=action)
                self._save()
        if newly_retained_files:
            for task in self.plan["tasks"]:
                if task["action"] != "pause":
                    task["action"] = "pause"
                    self._save()
        if self.plan.get("channel") == "download":
            from .source_delete import check_source_plan

            self.source_validator = check_source_plan
            self._source_check()

    def _pause_tasks(self):
        """先确认自动任务避让标记，再暂停尚未移除的下载任务。"""
        blocks = self.plugin.get_data(BLOCKS_KEY) or {}
        for task in self.plan["tasks"]:
            blocks[task["downloader"] + "::" + task["id"]] = {
                "downloader": task["downloader"], "identity": task["identity"], "job_id": self.job["id"],
            }
        self.plugin.save_data(BLOCKS_KEY, blocks)
        if self.plugin.get_data(BLOCKS_KEY) != blocks:
            raise DeleteRejected("自动任务避让标记保存失败")
        for task in self.plan["tasks"]:
            if task["status"] != "removed":
                self._begin_write()
                self.adapter.pause(task)
                task["status"] = "paused"
                self._save()

    def _delete_files(self):
        """按原网盘/本地顺序逐文件复核并保存，不合并删除检查点。"""
        for key in ("cloud_files", "source_files"):
            for target in self.plan[key]:
                self._check()
                if target["status"] not in {"deleted", "absent"}:
                    if key == "source_files":
                        self._check_tasks_complete()
                        if self.source_validator is None:
                            check_source_download_references({**self.plan, "source_files": [target]}, self.adapter)
                        check_sidecar_references(self.plan, self.adapter, target=target)
                    check_history_plan(self.plan, self.adapter, self.job.get("records_done", ()),
                                       source_target=target if key == "source_files" else None,
                                       config=self.config)
                    self._source_check(target=target)
                    self._begin_write()
                    outcome = self.adapter.delete_file(target)
                    target["status"] = outcome if outcome in {"deleted", "absent"} else "deleted"
                    self._save()

    def _prune_parents(self):
        """实体处理后按原条件清理空父目录。"""
        for target in self.plan["source_files"]:
            self._check()
            prune = getattr(self.adapter, "prune_local_parents", None)
            if prune:
                prune(target)

    def _settle_torrents(self):
        """逐种子移除或暂停保留，再保存实体处理完成标记。"""
        for task in self.plan["tasks"]:
            self._check()
            if task["status"] == "removed":
                continue
            if task["action"] == "remove":
                check_history_plan(self.plan, self.adapter, self.job.get("records_done", ()), config=self.config)
                current = self.adapter.torrent(task["downloader"], task["id"])
                if current is None or current["identity"] != task["identity"]:
                    raise DeleteSkipped("删除前关联任务身份消失或变化，停止删除")
                require_completed_task(current)
                delete_files = set(task.get("delete_files") or ())
                if not delete_files:
                    delete_files = self.source_paths.intersection(task["files"])
                if not delete_files.issubset(set(current["files"])):
                    raise DeleteSkipped("删除前待删文件不再属于关联任务")
                retained = [path for path in set(current["files"]) - delete_files
                            if PurePosixPath(path).suffix.lower() in MEDIA_EXTENSIONS
                            and self.adapter.lookup("local", path, self.adapter.source_root(path)) is not None]
                if retained:
                    task.update(files=sorted(current["files"]), remaining=len(retained), action="pause")
                    self.adapter.pause(task)
                    task["status"] = "paused"
                    self._save()
                    continue
                self._source_check()
                self._begin_write()
                self.adapter.remove(task)
                task["status"] = "removed"
            else:
                task["status"] = "paused"
            self._save()
        self.job["entities_complete"] = True
        self._save()

    def _mark_download_records(self):
        """按已捕获主键处理下载记录，不重新捕获后来下载的行。"""
        for record in self.plan.get("download_records", []):
            self._check()
            self._source_check(required=True)
            done = self.job.setdefault("download_records_done", [])
            if record["id"] not in done:
                self._begin_write()
                self.adapter.mark_download_record_deleted(record)
                done.append(record["id"])
                self._save()

    def _mark_sources(self):
        """旧源路径仍未重现时更新捕获的下载文件记录。"""
        for src in self.plan["sources"]:
            self._check()
            if src not in self.job["sources_marked"]:
                for record in self.plan["source_record_snapshots"].get(src, []):
                    if self.adapter.lookup("local", src, self.adapter.source_root(src)) is not None:
                        raise DeleteSkipped("已删除源路径出现新文件，保留新下载记录")
                    self._begin_write()
                    self.adapter.mark_download_record_deleted(record)
                self.job["sources_marked"].append(src)
                self._save()

    def _delete_history(self):
        """仅启用记录清理时逐条删除整理记录并保存进度。"""
        if self.config["sync_delete_records"]:
            for record in self.plan["records"]:
                self._check()
                if record["id"] not in self.job["records_done"]:
                    check_history_plan(self.plan, self.adapter, self.job.get("records_done", ()), config=self.config)
                    self._begin_write()
                    self.adapter.delete_record(record)
                    self.job["records_done"].append(record["id"])
                    self._save()

    def _finish(self):
        """退休已处理关联和避让标记，确认完成状态后输出结果。"""
        self._check()
        retire_relations(self.plugin, self.plan)
        blocks = self.plugin.get_data(BLOCKS_KEY) or {}
        for task in self.plan["tasks"]:
            key = task["downloader"] + "::" + task["id"]
            if task["status"] == "removed" and blocks.get(key, {}).get("job_id") == self.job["id"]:
                blocks.pop(key, None)
        self.plugin.save_data(BLOCKS_KEY, blocks)
        self.job.update(state="completed", updated_at=time(), error="")
        self._save()
        self.log.info(f"同步删除{'无需处理' if self.job['state'] == 'skipped' else '完成'} {_log_target(self.job)}："
                      f"{self.plan.get('skip_reason') or _log_result(self.job)}")

    def run(self):
        """按原顺序推进阶段，任何失败交还运行队列结算。"""
        self._prepare()
        if self.config.get("sync_delete_mv_enabled"):
            confirm_deep_delete(self.runtime, self.job, self.config, self.adapter)
        if not self.job.get("mv_deadline"):
            return self._run_local()
        guard = operation_lock(self.plugin)
        if not guard.acquire(blocking=False):
            raise DeleteRetryable("等待下载器操作完成后重新确认")
        try:
            self._run_local()
        finally:
            guard.release()

    def _run_local(self):
        """取得实例互斥后，重查所有本地对象和任务身份再执行。"""
        self._check()
        self._verify_resume()
        if self.job.get("mv_deadline") and time() >= self.job["mv_deadline"]:
            raise DeleteRejected("MV 确认超过 120 秒，保留本地源与任务")
        if self.plan.get("skip_reason"):
            blocks = self.plugin.get_data(BLOCKS_KEY)
            rejection = side_effect_rejection(self.job, {} if blocks is None else blocks)
            if rejection:
                raise DeleteRejected(rejection)
            self.job.update(state="skipped", skip_reason=self.plan["skip_reason"], error="", updated_at=time())
            self._save()
            self.log.info(f"同步删除无需处理 {_log_target(self.job)}：{self.job['skip_reason']}")
            return
        self._pause_tasks()
        self._delete_files()
        self._prune_parents()
        self._settle_torrents()
        self._mark_download_records()
        self._mark_sources()
        self._delete_history()
        self._finish()


def retire_relations(plugin, plan):
    """只退出已核验移除目标的活动关系，保留暂停合集与并发新增关系。"""
    removed = {(task["downloader"], task["id"]) for task in plan["tasks"] if task["status"] == "removed"}
    for key, original in plan.get("relations", {}).items():
        if isinstance(original, dict) and (text(original.get("to_download")), text(original.get("to_download_id"))) in removed:
            if plugin.get_data(key) == original:
                plugin.del_data(key)
        elif key.startswith("iyuu_") and isinstance(original, list):
            current = plugin.get_data(key)
            if current != original:
                continue
            remaining = []
            for row in original:
                values = row.get("torrents") or []
                if isinstance(values, str):
                    values = [values]
                kept = [value for value in values if (text(row.get("downloader")), text(value)) not in removed]
                if kept:
                    remaining.append(dict(row, torrents=kept))
            if remaining != original:
                if remaining:
                    plugin.save_data(key, remaining)
                else:
                    plugin.del_data(key)
    for key, original in plan.get("relations", {}).items():
        if not key.startswith("iyuu_source_") or not isinstance(original, str):
            continue
        seed_hash = key[len("iyuu_source_"):]
        if not any(torrent_id == seed_hash for _, torrent_id in removed):
            continue
        if any(task["id"] == seed_hash and task["status"] != "removed" for task in plan["tasks"]):
            continue
        # 反查按 hash 保存，另一下载器仍保留同 hash 时不能清掉共享反查。
        remaining = relation_records(plugin)
        if any(seed_hash in (row.get("torrents") or [])
               for value in remaining.values() if isinstance(value, list) for row in value):
            continue
        if plugin.get_data(key) == original:
            plugin.del_data(key)


def _log_target(job: dict) -> str:
    """日志只记录任务和媒体标识，不输出 Webhook 原文或播放链接。"""
    event = job.get("event") or {}
    name = text(event.get("name"))
    if not name:
        paths = event.get("paths") or []
        name = PurePosixPath(paths[0]).name if paths else "媒体"
    name = " ".join(name.split())[:240]
    return f"[{job['id']}] {name}"


def _log_result(job: dict) -> str:
    """区分实际删除、原已不存在和合集保留，不能把跳过项记作删除。"""
    plan = job["plan"]
    cloud, local, tasks = plan["cloud_files"], plan["source_files"], plan["tasks"]
    return (f"网盘已删除 {sum(item['status'] == 'deleted' for item in cloud)}、"
            f"已不存在 {sum(item['status'] == 'absent' for item in cloud)}；"
            f"本地已删除 {sum(item['status'] == 'deleted' for item in local)}、"
            f"已不存在 {sum(item['status'] == 'absent' for item in local)}；"
            f"种子已移除 {sum(item['status'] == 'removed' for item in tasks)}、"
            f"保留并暂停 {sum(item['status'] == 'paused' for item in tasks)}；"
            f"整理记录已清理 {len(job['records_done'])}/{len(plan['records'])}")

