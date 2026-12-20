"""管理手动、定时和 Telegram 重试任务的进度及生命周期。"""

import asyncio
import logging
from concurrent.futures import Future, ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping

from ..model.config import configured_identities


logger = logging.getLogger(__name__)


class RuntimeTasks:
    """由当前运行时持有任务，停止时统一取消。"""

    @staticmethod
    def _display_name(profile_id: str, config: Mapping[str, Any]) -> str:
        """返回稳定画像身份对应的 Emby 显示名。"""
        for identity in configured_identities(config):
            if identity.profile_id == profile_id:
                return identity.username
        return ""

    def _update_run_progress(self, payload: Mapping[str, Any]) -> None:
        """接收编排器发布的安全阶段快照。"""
        profile_id = str((payload or {}).get("profile_id") or "").strip()
        if profile_id:
            self._run_progress.update(profile_id, payload)

    def run_progress(self, profile_id: str) -> Dict[str, Any]:
        """返回指定画像可在页面重连读取的当前进度。"""
        return self._run_progress.snapshot(
            profile_id,
            username=self._display_name(profile_id, self.config),
        )

    async def _execute_refresh(self, profile_id: str, *, source: str) -> Any:
        """执行一次推荐并确保所有出口都收束实时进度。"""
        self._run_progress.begin(profile_id)
        try:
            repository = getattr(self.plugin, "_repository", None)
            first_profile_run = bool(
                repository is not None and repository.load_profile(profile_id) is None
            )
            result = await self.orchestrator.run(
                profile_id,
                self.config,
                trigger_reason=source,
            )
        except asyncio.CancelledError:
            self._run_progress.finish(
                profile_id,
                status="stopped",
                message="榜单生成已停止",
            )
            raise
        except Exception:
            self._run_progress.finish(
                profile_id,
                status="runtime_exception",
                message="榜单生成失败，请稍后重试",
            )
            logger.exception("AgentRank %s运行异常 profile_id=%s", source, profile_id)
            raise

        if str(getattr(result, "status", "") or "") == "running":
            return result
        try:
            if first_profile_run:
                self._create_playback_calibration(profile_id)
            self._apply_post_action(profile_id, result, source=source)
        except Exception:
            self._run_progress.finish(
                profile_id,
                status="post_action_failed",
                run_id=str(getattr(result, "run_id", "") or ""),
                message="榜单已生成，后续处理失败",
                final_count=int(getattr(result, "final_count", 0) or 0),
            )
            logger.exception(
                "AgentRank %s后处理异常 profile_id=%s", source, profile_id
            )
            raise
        self._run_progress.finish(
            profile_id,
            status=str(getattr(result, "status", "failed") or "failed"),
            run_id=str(getattr(result, "run_id", "") or ""),
            message=str(getattr(result, "message", "") or "榜单生成已结束"),
            final_count=int(getattr(result, "final_count", 0) or 0),
        )
        return result

    def _forget_manual_task(self, profile_id: str, task: asyncio.Task) -> None:
        """释放后台任务强引用并消费已记录的异常。"""
        self._active_tasks.discard(task)
        if self._manual_tasks.get(profile_id) is task:
            self._manual_tasks.pop(profile_id, None)
        if task.cancelled():
            return
        try:
            task.exception()
        except asyncio.CancelledError:
            pass

    def start_refresh(self, profile_id: str) -> Dict[str, Any]:
        """立即受理一次手动刷新并在当前事件循环后台执行。"""
        if self._stopped:
            raise RuntimeError("AgentRank runtime is stopped")
        get_state = getattr(self.plugin, "get_state", None)
        if callable(get_state) and not get_state():
            enablement = getattr(self.plugin, "_enablement", {}) or {}
            raise RuntimeError(
                str(enablement.get("message") or "AgentRank 插件当前不可用")
            )
        current = self._manual_tasks.get(profile_id)
        if current is not None and not current.done():
            return self.run_progress(profile_id)
        with self._retry_lock:
            retry = self._retry_jobs.get(profile_id)
            if retry is not None and not retry.done():
                return self.run_progress(profile_id)
        self._run_progress.begin(profile_id)
        task = asyncio.create_task(
            self.refresh(profile_id),
            name=f"AgentRank.manual.{profile_id}",
        )
        self._manual_tasks[profile_id] = task
        self._active_tasks.add(task)
        task.add_done_callback(
            lambda completed, target=profile_id: self._forget_manual_task(
                target, completed
            )
        )
        return self.run_progress(profile_id)

    def start_retry(self, profile_id: str) -> dict[str, Any]:
        """从同步消息回调受理重试，按画像去重并交给单个后台工作线程。"""
        with self._retry_lock:
            if self._stopped:
                raise RuntimeError("AgentRank runtime is stopped")
            get_state = getattr(self.plugin, "get_state", None)
            if callable(get_state) and not get_state():
                raise RuntimeError("AgentRank 插件当前不可用")
            if profile_id not in {item.profile_id for item in configured_identities(self.config)}:
                raise ValueError("AgentRank 重试画像已不在配置中")
            current = self._retry_jobs.get(profile_id)
            if (
                (current is not None and not current.done())
                or self.run_progress(profile_id).get("active")
            ):
                return {"accepted": False, "status": "running"}
            progress = self._run_progress.begin(profile_id)
            try:
                if self._retry_executor is None:
                    self._retry_executor = ThreadPoolExecutor(
                        max_workers=1, thread_name_prefix="agentrank-retry"
                    )
                future = self._retry_executor.submit(self._run_retry_worker, profile_id)
            except Exception:
                self._run_progress.finish(
                    profile_id, status="failed", message="重试暂未受理，请稍后重试"
                )
                raise
            self._retry_jobs[profile_id] = future
            future.add_done_callback(
                lambda completed, target=profile_id: self._forget_retry_job(target, completed)
            )
            return {**progress, "accepted": True}

    def _run_retry_worker(self, profile_id: str) -> None:
        """在自有事件循环中执行一次重试，不阻塞宿主消息回调。"""
        asyncio.run(self._execute_retry(profile_id))

    def _retry_card_key(self, profile_id: str) -> tuple[str, int] | None:
        """识别本次重试是否已经绑定可持续编辑的原通知。"""
        getter = getattr(self.retry_service, "active_key", None)
        return getter(profile_id) if callable(getter) else None

    def retry_in_progress(self, profile_id: str) -> bool:
        """区分仍在排队或执行的任务与重载后遗留的已提交会话。"""
        with self._retry_lock:
            future = self._retry_jobs.get(profile_id)
            return bool(
                (future is not None and not future.done())
                or self.run_progress(profile_id).get("active")
            )

    async def _refresh_retry_card(self, profile_id: str, key: tuple[str, int]) -> None:
        """每五秒合并一次真实阶段快照，编辑耗时不阻塞榜单生成。"""
        while not self._stopped:
            await asyncio.sleep(self.retry_progress_interval_seconds)
            if self._stopped or self._retry_card_key(profile_id) != key:
                return
            try:
                await asyncio.to_thread(
                    self.retry_service.update_progress,
                    profile_id, key, self.run_progress(profile_id),
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("AgentRank 阶段通知更新失败 profile_id=%s", profile_id, exc_info=True)

    async def _finish_retry_card(self, profile_id: str, key: tuple[str, int], result: Any) -> None:
        """最终状态立即编辑；短暂失败仅有界重试编辑，不另发通知。"""
        if await asyncio.to_thread(self.retry_service.finish, profile_id, key, result):
            return
        for delay in (1.0, 2.0):
            await asyncio.sleep(delay)
            if await asyncio.to_thread(self.retry_service.refresh_result, profile_id, key):
                return

    async def _execute_retry(self, profile_id: str) -> None:
        """让阶段、成功、失败与停止持续更新同一条重试通知。"""
        task = asyncio.current_task()
        with self._retry_lock:
            if self._stopped:
                return
            self._retry_tasks.add(task)
        key = self._retry_card_key(profile_id)
        progress_task = (
            asyncio.create_task(self._refresh_retry_card(profile_id, key))
            if key is not None else None
        )
        result = None
        try:
            result = await self._execute_refresh(profile_id, source="telegram_retry")
        except asyncio.CancelledError:
            result = SimpleNamespace(status="stopped", run_id="", message="本次重试已停止")
            raise
        except Exception as error:
            logger.exception("AgentRank Telegram 重试异常 profile_id=%s", profile_id)
            result = SimpleNamespace(
                status="runtime_exception", run_id=self.run_progress(profile_id).get("run_id", ""),
                message=str(error), old_board_preserved=True,
            )
            if key is None:
                self._notify_exception(profile_id, "telegram_retry", error)
        finally:
            try:
                if progress_task is not None:
                    progress_task.cancel()
                    try:
                        await progress_task
                    except asyncio.CancelledError:
                        pass
                if key is not None and result is not None:
                    try:
                        await self._finish_retry_card(profile_id, key, result)
                    except Exception:
                        logger.warning("AgentRank 运行结果更新失败 profile_id=%s", profile_id, exc_info=True)
            finally:
                with self._retry_lock:
                    self._retry_tasks.discard(task)

    def _forget_retry_job(self, profile_id: str, future: Future) -> None:
        """释放完成的重试任务，并消费后台异常以免静默丢失。"""
        with self._retry_lock:
            if self._retry_jobs.get(profile_id) is future:
                self._retry_jobs.pop(profile_id, None)
        if future.cancelled() or self._stopped:
            key = self._retry_card_key(profile_id)
            if key is not None:
                try:
                    self.retry_service.finish(
                        profile_id, key,
                        SimpleNamespace(status="stopped", run_id="", message="排队任务已停止"),
                    )
                except Exception:
                    logger.warning("AgentRank 排队任务通知更新失败 profile_id=%s", profile_id, exc_info=True)
        if not future.cancelled():
            error = future.exception()
            if error is not None and not isinstance(error, asyncio.CancelledError):
                logger.error("AgentRank 重试后台任务异常 profile_id=%s: %s", profile_id, error)

    async def refresh(self, profile_id: str) -> Any:
        """执行一次手动身份刷新；停止后拒绝新任务。"""
        if self._stopped:
            raise RuntimeError("AgentRank runtime is stopped")
        get_state = getattr(self.plugin, "get_state", None)
        if callable(get_state) and not get_state():
            enablement = getattr(self.plugin, "_enablement", {}) or {}
            raise RuntimeError(
                str(enablement.get("message") or "AgentRank 插件当前不可用")
            )
        return await self._execute_refresh(profile_id, source="manual")

    async def run_scheduled(self) -> List[Dict[str, Any]]:
        """顺序处理画像身份，单个身份异常不阻断后续身份。"""
        if self._stopped or not self.config.get("enabled"):
            return []
        task = asyncio.current_task()
        if task is not None:
            self._active_tasks.add(task)
        results: List[Dict[str, Any]] = []
        try:
            for identity in configured_identities(self.config):
                if self._stopped:
                    break
                profile_id = identity.profile_id
                try:
                    result = await self._execute_refresh(profile_id, source="scheduled")
                    results.append(
                        {
                            "profile_id": profile_id,
                            "username": identity.username,
                            "status": getattr(result, "status", "unknown"),
                        }
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    logger.exception(
                        "AgentRank 定时运行异常 profile_id=%s", profile_id
                    )
                    self._notify_exception(profile_id, "scheduled_run", error)
                    results.append(
                        {
                            "profile_id": profile_id,
                            "username": identity.username,
                            "status": "failed",
                            "message": str(error),
                        }
                    )
            return results
        finally:
            if task is not None:
                self._active_tasks.discard(task)

    def stop(self) -> None:
        """幂等停止运行时并取消所有进行中的调度任务。"""
        with self._retry_lock:
            if self._stopped:
                return
            self._stopped = True
            retry_tasks = list(self._retry_tasks)
            retry_executor = self._retry_executor
            self._retry_executor = None
        for task in retry_tasks:
            loop = task.get_loop()
            if not task.done() and not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(task.cancel)
                except RuntimeError:
                    if not loop.is_closed():
                        raise
        if retry_executor is not None:
            retry_executor.shutdown(wait=False, cancel_futures=True)
        if self.feedback_queue is not None and hasattr(self.feedback_queue, "stop"):
            self.feedback_queue.stop()
        if self.conversation_service is not None and hasattr(
            self.conversation_service, "stop"
        ):
            self.conversation_service.stop()
        current = None
        try:
            current = asyncio.current_task()
        except RuntimeError:
            pass
        for task in list(self._active_tasks):
            if task is not current and not task.done():
                task.cancel()
        self._active_tasks.clear()
        self._manual_tasks.clear()
        self._run_progress.stop_all()
