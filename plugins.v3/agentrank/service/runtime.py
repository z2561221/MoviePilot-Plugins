"""AgentRank 运行时依赖组装与宿主调度入口。"""

import asyncio
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Mapping

from ..model.config import configured_identities
from .run_progress import RunProgressStore
from .prompt import configured_agent_display_name, effective_persona_prompt
from .runtime_actions import RuntimeActions
from .runtime_tasks import RuntimeTasks


logger = logging.getLogger(__name__)


class AgentRankRuntime(RuntimeTasks, RuntimeActions):
    """持有插件运行期领域服务并管理宿主调度入口。"""

    retry_progress_interval_seconds = 5.0

    def __init__(
        self,
        plugin: Any,
        config: Dict[str, Any],
        orchestrator: Any = None,
        trigger_factory: Callable[[str], Any] = None,
        subscription_service: Any = None,
        notification_service: Any = None,
        interaction_service: Any = None,
        date_trigger_factory: Callable[[], Any] = None,
        feedback_queue: Any = None,
        feedback_handler: Callable[[Any], Any] = None,
        feedback_understanding_service: Any = None,
        feedback_response_service: Any = None,
        memory_projection_service: Any = None,
        conversation_service: Any = None,
        pending_center_service: Any = None,
        attribution_service: Any = None,
        attribution_trigger_factory: Callable[[], Any] = None,
        retry_service: Any = None,
    ):
        """组装真实依赖或接受测试注入。"""
        self.plugin = plugin
        self.config = config
        self._run_progress = RunProgressStore(
            configured_agent_display_name(config.get("agent_display_name"))
        )
        self._manual_tasks: Dict[str, asyncio.Task] = {}
        self._retry_lock = threading.RLock()
        self._retry_executor: ThreadPoolExecutor | None = None
        self._retry_jobs: dict[str, Future] = {}
        self._retry_tasks: set[asyncio.Task] = set()
        self.orchestrator = orchestrator or self._build_orchestrator(plugin, config)
        self._trigger_factory = trigger_factory or self._default_trigger_factory
        self._date_trigger_factory = (
            date_trigger_factory or self._default_date_trigger_factory
        )
        self._attribution_trigger_factory = (
            attribution_trigger_factory or self._default_attribution_trigger_factory
        )
        attribution_service = attribution_service or getattr(
            plugin, "_attribution_service", None
        )
        if orchestrator is None:
            from .notification import NotificationService
            from .subscription import SubscriptionService
            from .telegram_interaction import TelegramSelectionService
            from .telegram_retry import TelegramRunRetryService
            from ..adapter.subscription import SubscriptionAdapter

            subscription_service = subscription_service or SubscriptionService(
                plugin._repository,
                subscription_adapter=SubscriptionAdapter(),
                attribution_service=attribution_service,
            )
            interaction_service = interaction_service or TelegramSelectionService(
                plugin=plugin,
                repository=plugin._repository,
                subscription_service=subscription_service,
                config=config,
            )
            retry_service = retry_service or TelegramRunRetryService(
                plugin, plugin._repository, config, self.start_retry
            )
            notification_service = notification_service or NotificationService(
                plugin, interaction_service, retry_service
            )
        self.subscription_service = subscription_service
        self.notification_service = notification_service
        self.interaction_service = interaction_service
        self.retry_service = retry_service
        self.attribution_service = attribution_service
        plugin._attribution_service = attribution_service
        repository = getattr(plugin, "_repository", None)
        if (
            feedback_handler is None
            and feedback_understanding_service is None
            and repository is not None
        ):
            from ..adapter.agent import AgentRankAgentAdapter
            from .feedback_understanding import FeedbackUnderstandingService

            feedback_understanding_service = FeedbackUnderstandingService(
                repository,
                AgentRankAgentAdapter(),
                analysis_limit=int(config.get("analysis_record_limit") or 500),
                critic_prompt=str(config.get("critic_prompt") or ""),
                persona_prompt=effective_persona_prompt(
                    config.get("persona_preset"), config.get("persona_prompt")
                ),
                interaction_mode=str(config.get("interaction_mode") or "auto"),
            )
        if feedback_handler is None and feedback_understanding_service is not None:
            feedback_handler = getattr(
                feedback_understanding_service, "handle_job", None
            )
        self.feedback_understanding_service = feedback_understanding_service
        plugin._feedback_understanding = feedback_understanding_service
        if feedback_queue is None and repository is not None:
            from .feedback_queue import FeedbackQueueService

            feedback_queue = FeedbackQueueService(
                repository,
                handler=feedback_handler,
                attention_handler=self._notify_feedback_attention,
                profile_ids=(
                    identity.profile_id for identity in configured_identities(config)
                ),
                max_workers=2,
                queue_limit=int(config.get("feedback_queue_limit") or 200),
                max_attempts=3,
            )
        elif feedback_queue is not None and feedback_handler is not None:
            set_handler = getattr(feedback_queue, "set_handler", None)
            if callable(set_handler):
                set_handler(feedback_handler)
        self.feedback_queue = feedback_queue
        plugin._feedback_queue = feedback_queue
        if feedback_response_service is None and repository is not None:
            from .feedback_response import FeedbackResponseService

            feedback_response_service = FeedbackResponseService(
                repository, feedback_queue=feedback_queue
            )
        self.feedback_response_service = feedback_response_service
        plugin._feedback_response = feedback_response_service
        if memory_projection_service is None and repository is not None:
            from .memory_projection import MemoryProjectionService

            memory_projection_service = MemoryProjectionService(repository)
        self.memory_projection_service = memory_projection_service
        plugin._memory_projection = memory_projection_service
        if conversation_service is None and repository is not None:
            from ..adapter.agent import AgentRankAgentAdapter
            from .conversation import ConversationService

            conversation_service = ConversationService(
                repository,
                AgentRankAgentAdapter(),
                plugin=plugin,
                message_limit=int(config.get("conversation_message_limit") or 200),
                critic_prompt=str(config.get("critic_prompt") or ""),
                persona_prompt=effective_persona_prompt(
                    config.get("persona_preset"), config.get("persona_prompt")
                ),
                agent_name=configured_agent_display_name(
                    config.get("agent_display_name")
                ),
                profile_ids=(
                    identity.profile_id for identity in configured_identities(config)
                ),
                max_workers=2,
                total_timeout_seconds=90.0,
            )
        self.conversation_service = conversation_service
        plugin._conversation = conversation_service
        if (
            pending_center_service is None
            and repository is not None
            and feedback_response_service is not None
            and memory_projection_service is not None
            and conversation_service is not None
        ):
            from .pending_center import PendingCenterService

            pending_center_service = PendingCenterService(
                repository,
                feedback_response=feedback_response_service,
                memory_projection=memory_projection_service,
                conversation=conversation_service,
                persona_prompt=effective_persona_prompt(
                    config.get("persona_preset"), config.get("persona_prompt")
                ),
                agent_name=configured_agent_display_name(
                    config.get("agent_display_name")
                ),
            )
        self.pending_center_service = pending_center_service
        plugin._pending_center = pending_center_service
        if interaction_service is not None and pending_center_service is not None:
            set_pending_center = getattr(interaction_service, "set_pending_center", None)
            if callable(set_pending_center):
                set_pending_center(pending_center_service)
            set_resolution_handler = getattr(
                pending_center_service, "set_resolution_handler", None
            )
            resolve_pending_item = getattr(
                interaction_service, "resolve_pending_item", None
            )
            if callable(set_resolution_handler) and callable(resolve_pending_item):
                set_resolution_handler(resolve_pending_item)
            set_pending_handler = getattr(
                pending_center_service, "set_pending_handler", None
            )
            if callable(set_pending_handler):
                set_pending_handler(self._notify_pending_notice)
            reconcile_pending_sessions = getattr(
                interaction_service, "reconcile_pending_sessions", None
            )
            if callable(reconcile_pending_sessions):
                try:
                    reconcile_pending_sessions()
                except Exception:
                    logger.warning(
                        "AgentRank Telegram 历史待办消息对账失败",
                        exc_info=True,
                    )
        if conversation_service is not None:
            set_pending_handler = getattr(
                conversation_service, "set_pending_handler", None
            )
            if callable(set_pending_handler):
                set_pending_handler(self._notify_conversation_pending)
        if feedback_queue is not None:
            set_completion_handler = getattr(
                feedback_queue, "set_completion_handler", None
            )
            if callable(set_completion_handler):
                set_completion_handler(self._notify_feedback_completion)
        self._stopped = False
        self._active_tasks: set[asyncio.Task] = set()

    def start_background(self) -> None:
        """在插件硬门禁通过后启动可恢复后台队列。"""
        queue = self.feedback_queue
        if queue is not None and hasattr(queue, "start"):
            queue.start()
        conversation = self.conversation_service
        if conversation is not None and hasattr(conversation, "start"):
            conversation.start()

    def _build_orchestrator(self, plugin: Any, config: Mapping[str, Any]) -> Any:
        """延迟导入 MoviePilot 宿主依赖并创建推荐编排器。"""
        from ..adapter.agent import AgentRankAgentAdapter
        from ..adapter.discovery import DiscoveryAdapter
        from ..adapter.library import LibraryAdapter
        from ..adapter.media import MediaRecognitionAdapter
        from ..adapter.subscription import SubscriptionAdapter
        from ..adapter.tmdb_keyword import TmdbKeywordAdapter
        from ..adapter.emby import EmbyServiceAccess
        from ..adapter.playback_reporting import PlaybackReportingAdapter
        from ..storage.repository import AgentRankRepository
        from .candidate import CandidateCollectionService
        from .data_lifecycle import DataLifecycleService
        from .keyword_resolution import ControlledRetrievalPlanResolver
        from .poster import (
            BoardPosterRepairService,
            BoardSourceRepairService,
            PosterImageService,
        )
        from .playback_profile import PlaybackProfileService
        from .attribution import OutcomeAttributionService
        from .recommendation import RecommendationOrchestrator
        from .storage_migration import AgentRankStorageMigrationService

        repository = AgentRankRepository(
            plugin,
            history_limit=int(config.get("history_limit") or 50),
            candidate_snapshot_limit=int(
                config.get("candidate_snapshot_limit") or 20
            ),
            feedback_event_limit=int(config.get("feedback_event_limit") or 1000),
        )
        plugin._repository = repository
        plugin._poster_service = PosterImageService()
        subscription_adapter = SubscriptionAdapter()
        library_adapter = LibraryAdapter()
        attribution_service = OutcomeAttributionService(
            repository,
            subscription_adapter=subscription_adapter,
            library_adapter=library_adapter,
            record_limit=int(config.get("attribution_record_limit") or 500),
        )
        plugin._attribution_service = attribution_service
        playback_access = EmbyServiceAccess()
        plugin._emby_access = playback_access
        playback_service = PlaybackProfileService(
            repository=repository,
            reporting_adapter=PlaybackReportingAdapter(playback_access),
            attribution_service=attribution_service,
        )
        plugin._playback_service = playback_service
        media_adapter = MediaRecognitionAdapter()
        profile_ids = [
            identity.profile_id for identity in configured_identities(config)
        ]
        plugin._migration_status = AgentRankStorageMigrationService(
            repository
        ).migrate_profiles(profile_ids).to_dict()
        BoardPosterRepairService(repository, media_adapter).repair_profiles(profile_ids)
        BoardSourceRepairService(repository, media_adapter).repair_profiles(profile_ids)
        lifecycle_service = DataLifecycleService(repository, config)
        plugin._data_lifecycle = lifecycle_service
        lifecycle_profiles = []
        for profile_id in profile_ids:
            try:
                pruned = lifecycle_service.prune_profile(profile_id)
                lifecycle_profiles.append(
                    {"profile_id": profile_id, "status": "ready", "pruned": pruned}
                )
            except Exception:
                lifecycle_profiles.append(
                    {
                        "profile_id": profile_id,
                        "status": "failed",
                        "pruned": {},
                        "message": "数据保留维护失败，已保留现有数据",
                    }
                )
        plugin._data_lifecycle_status = {
            "status": (
                "partial_failed"
                if any(item["status"] == "failed" for item in lifecycle_profiles)
                else "ready"
            ),
            "profiles": lifecycle_profiles,
            "retention_policy": lifecycle_service.policy.to_dict(),
        }
        return RecommendationOrchestrator(
            repository=repository,
            candidate_service=CandidateCollectionService(
                DiscoveryAdapter(),
                repository,
                media_adapter,
                library_adapter=library_adapter,
                subscription_adapter=subscription_adapter,
            ),
            agent_adapter=AgentRankAgentAdapter(),
            playback_service=playback_service,
            retrieval_plan_resolver=ControlledRetrievalPlanResolver(
                keyword_searcher=TmdbKeywordAdapter().search
            ),
            progress_callback=self._update_run_progress,
        )

    @staticmethod
    def _default_trigger_factory(cron: str) -> Any:
        """通过 APScheduler 解析标准五段 Cron。"""
        from apscheduler.triggers.cron import CronTrigger

        return CronTrigger.from_crontab(cron)

    @staticmethod
    def _default_date_trigger_factory() -> Any:
        """创建延迟三秒执行的一次性调度触发器。"""
        from datetime import datetime, timedelta

        from apscheduler.triggers.date import DateTrigger

        return DateTrigger(run_date=datetime.now() + timedelta(seconds=3))

    @staticmethod
    def _default_attribution_trigger_factory() -> Any:
        """创建每十分钟复查一次结果归因的稳定触发器。"""
        from apscheduler.triggers.interval import IntervalTrigger

        return IntervalTrigger(minutes=10)

    def _config_errors(self) -> List[str]:
        """返回可原地追加的配置错误列表。"""
        errors = self.config.get("_validation_errors")
        if not isinstance(errors, list):
            errors = []
            self.config["_validation_errors"] = errors
        return errors

    def get_services(self) -> List[Dict[str, Any]]:
        """按启用状态返回一次性任务与稳定周期服务。"""
        if self._stopped:
            return []
        if not self.config.get("enabled"):
            return []
        services: List[Dict[str, Any]] = []
        run_once_requested = bool(self.config.get("onlyonce"))
        self.config["onlyonce"] = False
        if run_once_requested:
            try:
                services.append(
                    {
                        "id": "AgentRank.Recommendation.Once",
                        "name": "Agent榜单中心立即生成",
                        "trigger": self._date_trigger_factory(),
                        "func": self.run_scheduled,
                        "kwargs": {},
                    }
                )
            except Exception as error:
                message = f"date trigger invalid: {error}"
                errors = self._config_errors()
                if message not in errors:
                    errors.append(message)
        if self.config.get("schedule_enabled"):
            cron = str(self.config.get("cron") or "").strip()
            try:
                trigger = self._trigger_factory(cron)
            except Exception as error:
                message = f"cron invalid: {error}"
                errors = self._config_errors()
                if message not in errors:
                    errors.append(message)
            else:
                services.append(
                    {
                        "id": "AgentRank.Recommendation",
                        "name": "Agent榜单中心周期生成",
                        "trigger": trigger,
                        "func": self.run_scheduled,
                        "kwargs": {},
                    }
                )
        if self.attribution_service is not None:
            try:
                attribution_trigger = self._attribution_trigger_factory()
            except Exception as error:
                message = f"outcome attribution trigger invalid: {error}"
                errors = self._config_errors()
                if message not in errors:
                    errors.append(message)
            else:
                services.append(
                    {
                        "id": "AgentRank.OutcomeAttribution",
                        "name": "Agent榜单中心结果归因复查",
                        "trigger": attribution_trigger,
                        "func": self.verify_outcomes,
                        "kwargs": {},
                    }
                )
        return services
