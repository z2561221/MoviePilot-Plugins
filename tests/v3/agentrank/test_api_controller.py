"""AgentRank bearer route, participating-user, response, and error tests."""

import asyncio
import importlib
import inspect
import json
import queue
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import fastapi as fastapi_module
import pytest
from fastapi.params import Depends as DependsParam

from app import schemas as schemas_module
from app.sdk.security import verify_token


PACKAGE_NAME = "app.plugins.agentrank"
TokenPayload = schemas_module.TokenPayload

board_module = importlib.import_module(f"{PACKAGE_NAME}.model.board")
analysis_module = importlib.import_module(f"{PACKAGE_NAME}.model.analysis")
profile_module = importlib.import_module(f"{PACKAGE_NAME}.model.profile")
preferences_module = importlib.import_module(f"{PACKAGE_NAME}.model.profile_preferences")
run_module = importlib.import_module(f"{PACKAGE_NAME}.model.run")
archive_module = importlib.import_module(f"{PACKAGE_NAME}.model.archive")
playback_module = importlib.import_module(f"{PACKAGE_NAME}.model.playback")
identity_module = importlib.import_module(f"{PACKAGE_NAME}.model.identity")
repository_module = importlib.import_module(f"{PACKAGE_NAME}.storage.repository")
controller_module = importlib.import_module(f"{PACKAGE_NAME}.controller.api")
attribution_api_module = importlib.import_module(
    f"{PACKAGE_NAME}.controller.attribution_api"
)
queue_service_module = importlib.import_module(
    f"{PACKAGE_NAME}.service.feedback_queue"
)
understanding_service_module = importlib.import_module(
    f"{PACKAGE_NAME}.service.feedback_understanding"
)
profile_preferences_service_module = importlib.import_module(
    f"{PACKAGE_NAME}.service.profile_preferences"
)

RecommendationBoard = board_module.RecommendationBoard
RecommendationItem = board_module.RecommendationItem
RecommendationAnalysis = analysis_module.RecommendationAnalysis
UserProfile = profile_module.UserProfile
ProfilePreferences = preferences_module.ProfilePreferences
RecommendationRun = run_module.RecommendationRun
ArchiveFeedback = archive_module.ArchiveFeedback
ArchiveEntry = archive_module.ArchiveEntry
PlaybackSnapshot = playback_module.PlaybackSnapshot
PlaybackSample = playback_module.PlaybackSample
EmbyIdentity = identity_module.EmbyIdentity
AgentRankRepository = repository_module.AgentRankRepository
AgentRankApiController = controller_module.AgentRankApiController
ApiContractError = controller_module.ApiContractError
build_api_routes = controller_module.build_api_routes
FeedbackQueueService = queue_service_module.FeedbackQueueService
FeedbackUnderstandingService = (
    understanding_service_module.FeedbackUnderstandingService
)
ProfilePreferenceService = profile_preferences_service_module.ProfilePreferenceService

HOME_PROFILE = "emby:home:user-1"
REMOTE_PROFILE = "emby:remote:user-1"
HOME_IDENTITY = {
    "server_name": "home",
    "user_id": "user-1",
    "username": "Alice",
    "profile_id": HOME_PROFILE,
    "schema_version": 1,
}
REMOTE_IDENTITY = {
    "server_name": "remote",
    "user_id": "user-1",
    "username": "Alice",
    "profile_id": REMOTE_PROFILE,
    "schema_version": 1,
}


class FakePlugin:
    """In-memory plugin with configurable runtime refresh results."""

    plugin_version = "1.0.0"

    def __init__(self):
        self.data = {}
        self._enabled = True
        self._config = {
            "enabled": True,
            "emby_identities": [HOME_IDENTITY, REMOTE_IDENTITY],
            "default_profile_id": HOME_PROFILE,
            "weights": {"rating_weight": 0.7},
            "_validation_errors": [],
        }
        self._enablement = {
            "requested": True,
            "allowed": True,
            "status": "ready",
            "message": "Playback Reporting 已就绪",
            "capabilities": {},
        }
        self._migration_status = {
            "status": "ready",
            "profile_count": 2,
            "failure_count": 0,
            "profiles": [
                {
                    "profile_id": HOME_PROFILE,
                    "status": "ready",
                    "created_keys": ["feedback_event_index"],
                    "observed": {"profile_present": True},
                    "error": "",
                },
                {
                    "profile_id": REMOTE_PROFILE,
                    "status": "ready",
                    "created_keys": ["preference_memory"],
                    "observed": {"profile_present": False},
                    "error": "",
                },
            ],
        }
        self._repository = AgentRankRepository(self)
        self.refresh_result = SimpleNamespace(
            status="success", message="ok", run_id="run-new", final_count=5
        )
        self._runtime = SimpleNamespace(
            refresh=self._refresh,
            run_progress=lambda profile_id: {
                "profile_id": profile_id,
                "username": "Alice",
                "status": "idle",
                "active": False,
            },
        )

    def get_state(self):
        return self._enabled

    def get_data(self, key=None):
        return self.data.get(key)

    def save_data(self, key=None, value=None):
        self.data[key] = value

    def del_data(self, key=None):
        self.data.pop(key, None)

    async def _refresh(self, profile_id):
        if isinstance(self.refresh_result, Exception):
            raise self.refresh_result
        return self.refresh_result


class FakeFeedbackAgent:
    """返回合法但不形成稳定信号的反馈理解结果。"""

    async def run_feedback(self, _prompt, _trusted_context):
        """模拟一次受限 Agent JSON 响应。"""
        return json.dumps(
            {
                "outcome": "ambiguous",
                "restatement": "已记录喜欢，但具体原因仍需确认",
                "signals": [],
                "uncertainties": ["需要确认具体喜欢的内容特征"],
                "clarification": {
                    "question": "你给《测试作品》点赞时，最认可它的哪项具体表现？",
                    "options": ["案件推进", "人物对手戏", "冷峻画面"],
                    "allow_custom_answer": True,
                    "preference_dimension": "candidate_like_reason",
                    "exploration_level": 1,
                    "confidence_gap": 0.8,
                },
            },
            ensure_ascii=False,
        )


def _seed(plugin):
    plugin._repository.save_profile(
        UserProfile(
            profile_id=HOME_PROFILE,
            username="Alice",
            summary="画像",
            run_id="run-old",
        )
    )
    plugin._repository.save_board(
        RecommendationBoard(
            profile_id=HOME_PROFILE,
            username="Alice",
            run_id="run-old",
            status="success",
            recommendations=[
                RecommendationItem(candidate_id="tmdb:1", rank=1, title="One")
            ],
        )
    )
    plugin._repository.append_run(
        RecommendationRun(
            profile_id=HOME_PROFILE,
            username="Alice",
            run_id="run-old",
            status="success",
        )
    )


def _interaction_clock(monkeypatch):
    """让两段记录使用相同且可推进的测试时钟。"""
    current = [datetime(2026, 11, 15, 18, 3, 35, tzinfo=timezone.utc)]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return current[0].astimezone(tz) if tz else current[0].replace(tzinfo=None)

    monkeypatch.setattr(controller_module, "datetime", Clock)
    monkeypatch.setattr(attribution_api_module, "datetime", Clock)
    return current


def _interaction_payload(plugin):
    board = plugin._repository.load_board(HOME_PROFILE)
    return {
        "profile_id": HOME_PROFILE,
        "run_id": board.run_id,
        "board_revision": board.revision,
        "candidate_id": "tmdb:1",
    }


def _track_lock_attempt(monkeypatch, repository, thread_name, lock_kind, outcomes):
    """Record the target thread's first nonblocking attempt on a shared lock."""
    locks = repository._locks
    original_lock = locks.lock
    reported = False

    def tracked_lock(kind, profile_scope=""):
        lock = original_lock(kind, profile_scope)
        if threading.current_thread().name != thread_name or kind != lock_kind:
            return lock

        class LockProbe:
            def __enter__(self):
                nonlocal reported
                acquired = lock.acquire(blocking=False)
                if not reported:
                    outcomes.put(("lock", acquired))
                    reported = True
                if not acquired:
                    lock.acquire()
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                lock.release()
                return False

        return LockProbe()

    monkeypatch.setattr(locks, "lock", tracked_lock)


def test_detail_opened_retry_keeps_original_consumption_and_signal(monkeypatch):
    """不同时间重复打开同条详情成功，计数及信号衰减起点不变。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    clock = _interaction_clock(monkeypatch)
    payload = _interaction_payload(plugin)
    first = controller.record_detail_opened(payload)["data"]

    clock[0] = datetime(2026, 11, 15, 18, 27, tzinfo=timezone.utc)
    replay = controller.record_detail_opened(payload)["data"]

    assert first["short_term"]["created"] is True
    assert replay["short_term"]["created"] is False
    assert replay["consumption"] == first["consumption"]
    assert replay["consumption"]["detail_open_count"] == 1
    assert replay["short_term"]["signal"] == first["short_term"]["signal"]
    assert len(plugin._repository.load_short_term_signals(HOME_PROFILE)) == 1


def test_detail_opened_retry_recovers_after_only_consumption_was_saved(monkeypatch):
    """首次信号保存失败后可重试，已保存的消费记录不重复计数。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    clock = _interaction_clock(monkeypatch)
    payload = _interaction_payload(plugin)
    signal_key = plugin._repository._learning_key("short_term_signals", HOME_PROFILE)
    original_save = plugin.save_data
    failures = []

    def fail_first_signal_save(key=None, value=None):
        if key == signal_key and not failures:
            failures.append(key)
            raise RuntimeError("injected signal save failure")
        original_save(key, value)

    monkeypatch.setattr(plugin, "save_data", fail_first_signal_save)
    with pytest.raises(ApiContractError) as caught:
        controller.record_detail_opened(payload)
    assert caught.value.code == "detail_record_failed"
    assert str(caught.value.__cause__) == "injected signal save failure"
    original_consumption = plugin._repository.load_board_consumption(
        HOME_PROFILE, payload["run_id"], payload["board_revision"]
    )
    assert original_consumption.detail_open_count == 1
    assert plugin._repository.load_short_term_signals(HOME_PROFILE) == []

    clock[0] = datetime(2026, 11, 15, 18, 27, tzinfo=timezone.utc)
    recovered = controller.record_detail_opened(payload)["data"]

    assert recovered["consumption"] == original_consumption.to_dict()
    assert recovered["short_term"]["created"] is True
    assert len(plugin._repository.load_short_term_signals(HOME_PROFILE)) == 1


@pytest.mark.parametrize(
    "kind", ["subscribe", "playback_start", "playback_completed", "playback_abandoned"]
)
def test_consumption_retry_keeps_original_short_term_signal(monkeypatch, kind):
    """订阅及播放结果重试也保持原始短期信号，不放大近期偏好。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    clock = _interaction_clock(monkeypatch)
    payload = {**_interaction_payload(plugin), "kind": kind}
    first = controller.record_consumption_interaction(payload)["data"]

    clock[0] = datetime(2026, 11, 15, 18, 27, tzinfo=timezone.utc)
    replay = controller.record_consumption_interaction(payload)["data"]

    assert first["short_term"]["created"] is True
    assert replay["short_term"]["created"] is False
    assert replay["short_term"]["signal"] == first["short_term"]["signal"]
    assert len(plugin._repository.load_short_term_signals(HOME_PROFILE)) == 1


def test_concurrent_board_consumption_updates_keep_both_changes(monkeypatch):
    """曝光与详情并发更新同一记录时，后写入者基于最新值合并。"""
    plugin = FakePlugin()
    repository = plugin._repository
    first_read_complete = threading.Event()
    release_first_read = threading.Event()
    lock_outcomes = queue.Queue()
    _track_lock_attempt(
        monkeypatch, repository, "consumption-second", "feedback", lock_outcomes
    )
    original_load = repository.load_board_consumption

    def pause_first_read(profile_id, run_id, board_revision):
        result = original_load(profile_id, run_id, board_revision)
        if threading.current_thread().name == "consumption-first":
            first_read_complete.set()
            if not release_first_read.wait(timeout=5):
                raise TimeoutError("first consumption read was not released")
        return result

    monkeypatch.setattr(repository, "load_board_consumption", pause_first_read)
    errors = []
    results = []

    def record_exposure():
        try:
            results.append(
                repository.record_board_exposure(
                    HOME_PROFILE,
                    "run-concurrent",
                    1,
                    ["tmdb:1"],
                    "2026-12-20T00:00:00+00:00",
                )
            )
        except BaseException as error:
            errors.append(error)

    def record_detail():
        try:
            results.append(
                repository.record_board_detail_opened(
                    HOME_PROFILE,
                    "run-concurrent",
                    1,
                    "tmdb:1",
                    "2026-12-20T00:00:01+00:00",
                )
            )
        except BaseException as error:
            errors.append(error)

    first = threading.Thread(target=record_exposure, name="consumption-first")
    second = threading.Thread(target=record_detail, name="consumption-second")
    first.start()
    assert first_read_complete.wait(timeout=5)
    second.start()
    outcome = lock_outcomes.get(timeout=5)
    release_first_read.set()
    first.join(timeout=5)
    second.join(timeout=5)

    assert not first.is_alive()
    assert not second.is_alive()
    assert errors == []
    assert outcome == ("lock", False)
    consumption = repository.load_board_consumption(HOME_PROFILE, "run-concurrent", 1)
    assert consumption.exposed_candidate_ids == ("tmdb:1",)
    assert consumption.detail_open_count == 1
    assert consumption.detail_opened_candidate_ids == ("tmdb:1",)


def test_concurrent_profile_tag_additions_keep_both_tags(monkeypatch):
    """两个并发人工标签更新串行读改写，不覆盖另一请求新增的标签。"""
    plugin = FakePlugin()
    repository = plugin._repository
    service = ProfilePreferenceService(repository)
    first_read_complete = threading.Event()
    release_first_read = threading.Event()
    outcomes = queue.Queue()
    _track_lock_attempt(
        monkeypatch, repository, "tag-second", "feedback", outcomes
    )
    original_load = repository.load_profile_preferences

    def pause_first_read(profile_id):
        result = original_load(profile_id)
        thread_name = threading.current_thread().name
        if thread_name == "tag-first":
            first_read_complete.set()
            if not release_first_read.wait(timeout=5):
                raise TimeoutError("first profile preference read was not released")
        elif thread_name == "tag-second":
            outcomes.put(("load", None))
        return result

    monkeypatch.setattr(repository, "load_profile_preferences", pause_first_read)
    errors = []

    def add_tag(tag):
        try:
            service.update(HOME_PROFILE, "positive", "add", tag)
        except BaseException as error:
            errors.append(error)

    first = threading.Thread(target=add_tag, args=("冷门佳作",), name="tag-first")
    second = threading.Thread(target=add_tag, args=("悬疑",), name="tag-second")
    first.start()
    assert first_read_complete.wait(timeout=5)
    second.start()
    outcome = outcomes.get(timeout=5)
    release_first_read.set()
    first.join(timeout=5)
    second.join(timeout=5)

    assert not first.is_alive()
    assert not second.is_alive()
    assert errors == []
    assert outcome == ("lock", False)
    assert repository.load_profile_preferences(HOME_PROFILE).custom_tags == [
        "冷门佳作",
        "悬疑",
    ]


def test_route_table_covers_frontend_contract_and_every_route_is_bearer():
    """All profile and mutation surfaces are registered as bearer-only routes."""
    routes = build_api_routes(FakePlugin())
    paths = {route["path"] for route in routes}
    assert paths == {
        "/status",
        "/overview",
        "/config/options",
        "/board",
        "/profile",
        "/run-progress",
        "/refresh",
        "/playback/sync",
        "/attribution",
        "/attribution/native-drawer-opened",
        "/attribution/verify",
        "/archive",
        "/feedback",
        "/analysis",
        "/analysis/comment",
        "/conversation",
        "/conversation/status",
        "/conversation/messages",
        "/conversation/messages/retry",
        "/conversation/commands/respond",
        "/pending",
        "/pending/respond",
        "/pending/interview/start",
        "/restore",
        "/archive/delete",
        "/profile/clear",
        "/profile/tags",
        "/run-history",
        "/board-history",
        "/learning-health",
        "/consumption/exposure",
        "/consumption/detail-opened",
        "/consumption/interaction",
        "/data/export",
        "/data/reset/learning",
        "/data/reset/full/prepare",
        "/data/reset/full",
        "/subscribe",
    }
    assert all(route["auth"] == "bear" for route in routes)
    for route in routes:
        token_parameters = [
            parameter
            for parameter in inspect.signature(route["endpoint"]).parameters.values()
            if isinstance(parameter.default, DependsParam)
        ]
        assert len(token_parameters) == 1
        assert token_parameters[0].default.dependency is verify_token


def test_current_analysis_read_is_profile_authorized_and_revision_bound():
    """结构化分析只允许读取当前榜单绑定的活动版本。"""
    plugin = FakePlugin()
    item = RecommendationItem(
        candidate_id="tmdb:1",
        rank=1,
        title="One",
        analysis_id="analysis-1",
    )
    board = RecommendationBoard(
        profile_id=HOME_PROFILE,
        username="Alice",
        run_id="run-analysis",
        status="success",
        recommendations=[item],
    )
    analysis = RecommendationAnalysis(
        analysis_id="analysis-1",
        profile_id=HOME_PROFILE,
        candidate_id="tmdb:1",
        run_id="run-analysis",
        selection_source="agent",
        summary="结构化简介",
        reason="结构化推荐理由",
        positive_evidence=[],
        counter_evidence=[],
        uncertainties=[],
        data_sources=["policy_snapshot"],
        support_percentage=75,
        policy_version="policy-v1",
        memory_revision=1,
        persona_version="1.0",
        skills_version="1.0",
        prompt_fingerprint="a" * 64,
        created_at="2026-07-28T12:00:00+00:00",
    )
    plugin._repository.save_board_with_recommendation_analyses(board, [analysis])
    controller = AgentRankApiController(plugin)
    owner = TokenPayload(sub=7, username="alice", super_user=False)

    response = controller.endpoint_analysis(
        HOME_PROFILE, "tmdb:1", "analysis-1", owner
    )
    assert response["analysis_id"] == "analysis-1"
    assert response["reason"] == "结构化推荐理由"

    with pytest.raises(fastapi_module.HTTPException) as stale:
        controller.endpoint_analysis(HOME_PROFILE, "tmdb:1", "analysis-old", owner)
    assert stale.value.status_code == 409
    assert stale.value.detail == "推荐分析已更新，请刷新榜单后重试"
    assert stale.value.headers["X-AgentRank-Error-Code"] == "analysis_revision_conflict"

def test_logged_in_user_can_access_every_configured_profile_and_full_options():
    """任一已登录用户均可读取全部已配置画像身份与完整配置选项。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    token = TokenPayload(sub=8, username="Alice", super_user=False)

    assert controller.endpoint_overview(HOME_PROFILE, token)["profile_id"] == HOME_PROFILE
    assert controller.endpoint_board(REMOTE_PROFILE, token)["profile_id"] == REMOTE_PROFILE
    options = controller.endpoint_config_options(token)
    assert "profile_access_map" not in options["config"]


def test_regular_user_can_read_and_write_every_configured_profile():
    """普通用户无需映射即可读写任一已配置画像。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    allowed = TokenPayload(sub=7, username="Alice", super_user=False)
    unmapped_same_name = TokenPayload(sub=8, username="Alice", super_user=False)

    assert controller.endpoint_overview(HOME_PROFILE, allowed)["profile_id"] == HOME_PROFILE
    archived = controller.endpoint_archive(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"}, allowed
    )
    assert archived["changed"] is True

    assert controller.endpoint_profile(REMOTE_PROFILE, allowed)["profile_id"] == REMOTE_PROFILE
    assert controller.endpoint_profile(HOME_PROFILE, unmapped_same_name)["profile_id"] == HOME_PROFILE
    second_user_archive = controller.endpoint_archive(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"},
        unmapped_same_name,
    )
    assert second_user_archive["event"]["candidate_id"] == "tmdb:1"

    with pytest.raises(fastapi_module.HTTPException) as caught:
        controller.endpoint_profile("emby:unknown:user-9", allowed)
    assert caught.value.status_code == 404
    assert caught.value.detail == "画像身份不在已选 Emby 用户中"
    assert caught.value.headers["X-AgentRank-Error-Code"] == "unknown_profile"


def test_attribution_routes_accept_any_logged_in_user_for_configured_profile():
    """归因读取、抽屉记录和主动复查允许任一已登录用户操作配置画像。"""
    plugin = FakePlugin()

    class AttributionService:
        """记录控制器实际委托的归因调用。"""

        def __init__(self):
            """创建空调用列表。"""
            self.calls = []

        def public_records(self, profile_id):
            """返回一个安全状态。"""
            self.calls.append(("list", profile_id))
            return [{"state": "native_drawer_opened"}]

        def record_native_drawer_opened(self, profile_id, candidate_id):
            """返回抽屉打开记录。"""
            self.calls.append(("opened", profile_id, candidate_id))
            return SimpleNamespace(
                to_public_dict=lambda: {
                    "profile_id": profile_id,
                    "candidate_id": candidate_id,
                    "state": "native_drawer_opened",
                }
            )

        def verify_profile(self, profile_id):
            """返回一次空复查摘要。"""
            self.calls.append(("verify", profile_id))
            return SimpleNamespace(
                to_dict=lambda: {"profile_id": profile_id, "checked": 0}
            )

    attribution = AttributionService()
    plugin._attribution_service = attribution
    controller = AgentRankApiController(plugin)
    allowed = TokenPayload(sub=7, username="Alice", super_user=False)
    another_user = TokenPayload(sub=8, username="Alice", super_user=False)

    assert controller.endpoint_attribution(HOME_PROFILE, allowed)["profile_id"] == HOME_PROFILE
    opened = controller.endpoint_native_drawer_opened(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:movie:1"},
        allowed,
    )
    assert opened["state"] == "native_drawer_opened"
    assert controller.endpoint_verify_attribution(
        {"profile_id": HOME_PROFILE}, allowed
    )["profile_id"] == HOME_PROFILE

    controller.endpoint_native_drawer_opened(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:movie:1"},
        another_user,
    )
    assert attribution.calls == [
        ("list", HOME_PROFILE),
        ("opened", HOME_PROFILE, "tmdb:movie:1"),
        ("verify", HOME_PROFILE),
        ("opened", HOME_PROFILE, "tmdb:movie:1"),
    ]


def test_lazy_conversation_uses_service_factory_and_caches_adapter(monkeypatch):
    """迁移后仍延迟解析适配器，完整传递配置且仅装配一次。"""
    adapter_module = importlib.import_module(f"{PACKAGE_NAME}.adapter.agent")
    calls = []
    adapter = object()

    def factory():
        calls.append(True)
        return adapter

    monkeypatch.setattr(adapter_module, "AgentRankAgentAdapter", factory)
    plugin = FakePlugin()
    plugin._config.update({
        "conversation_message_limit": 37,
        "agent_display_name": "  实验室   推荐员  ",
        "persona_preset": "custom",
        "persona_prompt": "先说明可核对的证据。",
    })
    controller = AgentRankApiController(plugin)
    service = controller._conversation_service()
    assert service is plugin._conversation
    assert controller._conversation_service() is service
    assert calls == [True]
    assert service._repository is plugin._repository
    assert service._agent_adapter is adapter
    assert service._plugin is plugin
    assert service._message_limit == 37
    assert service._agent_name == "实验室 推荐员"
    assert service._persona_prompt == plugin._config["persona_prompt"]
    assert service.started is False


def test_lazy_conversation_checks_repository_before_adapter_creation(monkeypatch):
    """仓储未就绪保持 503，提前注入的会话仍直接复用。"""
    adapter_module = importlib.import_module(f"{PACKAGE_NAME}.adapter.agent")

    def forbidden_factory():
        raise AssertionError("adapter must not be created")

    monkeypatch.setattr(adapter_module, "AgentRankAgentAdapter", forbidden_factory)
    plugin = FakePlugin()
    plugin._repository = None
    controller = AgentRankApiController(plugin)
    with pytest.raises(ApiContractError) as caught:
        controller._conversation_service()
    assert caught.value.status_code == 503
    assert caught.value.code == "runtime_unavailable"
    plugin._conversation = object()
    assert controller._conversation_service() is plugin._conversation


def test_conversation_endpoints_allow_profiles_and_pass_actor_privilege():
    """对话读写允许配置画像，并把真实操作者与管理员标志传给服务。"""

    class FakeConversationService:
        """记录控制器传入的对话参数。"""

        def __init__(self):
            self.calls = []

        def snapshot(self, profile_id, *, actor_id="", mark_read=False):
            """返回空对话快照。"""
            self.calls.append(("snapshot", profile_id))
            data = {"thread": None, "messages": [], "commands": []}
            if actor_id:
                data["status"] = self.status(profile_id, actor_id=actor_id, mark_read=mark_read)
            return data

        def status(self, profile_id, *, actor_id, mark_read=False):
            """记录未读状态查询与已读动作。"""
            self.calls.append(("status", profile_id, actor_id, mark_read))
            return {"profile_id": profile_id, "unread_count": 0, "has_pending": False}

        async def send(self, **kwargs):
            """记录发送参数。"""
            self.calls.append(("send", kwargs))
            return {"created": True, "messages": [], "commands": []}

        async def retry(self, **kwargs):
            """记录重试参数。"""
            self.calls.append(("retry", kwargs))
            return {"created": False, "messages": [], "commands": []}

        def respond_command(self, **kwargs):
            """记录命令回应参数。"""
            self.calls.append(("respond", kwargs))
            return {"command": {"status": "confirmed"}}

    plugin = FakePlugin()
    service = FakeConversationService()
    plugin._conversation = service
    controller = AgentRankApiController(plugin)
    allowed = TokenPayload(sub=7, username="Alice", super_user=False)
    another_user = TokenPayload(sub=8, username="Alice", super_user=False)
    admin = TokenPayload(sub=1, username="admin", super_user=True)

    assert controller.endpoint_conversation(HOME_PROFILE, allowed, True)["status"]["profile_id"] == HOME_PROFILE
    assert controller.endpoint_conversation_status(HOME_PROFILE, allowed)["profile_id"] == HOME_PROFILE
    sent = asyncio.run(
        controller.endpoint_conversation_message(
            {
                "profile_id": HOME_PROFILE,
                "content": "说明推荐依据",
                "idempotency_key": "conversation-1",
            },
            allowed,
        )
    )
    assert sent["created"] is True
    controller.endpoint_respond_conversation_command(
        {
            "profile_id": HOME_PROFILE,
            "command_id": "command-1",
            "action": "confirm",
        },
        allowed,
    )
    controller.endpoint_respond_conversation_command(
        {
            "profile_id": HOME_PROFILE,
            "command_id": "command-2",
            "action": "confirm",
        },
        admin,
    )
    send_call = next(item for item in service.calls if item[0] == "send")
    respond_calls = [item for item in service.calls if item[0] == "respond"]
    assert send_call[1]["actor_id"] == "7"
    assert ("status", HOME_PROFILE, "7", True) in service.calls
    assert ("status", HOME_PROFILE, "7", False) in service.calls
    assert respond_calls[0][1]["is_superuser"] is False
    assert respond_calls[1][1]["is_superuser"] is True

    assert controller.endpoint_conversation(HOME_PROFILE, another_user)["status"]["profile_id"] == HOME_PROFILE


def test_pending_endpoints_allow_profiles_and_hide_actor_from_response():
    """待确认读写允许配置画像并只向服务传递审计身份。"""

    class FakePendingCenter:
        """记录统一待确认服务调用。"""

        def __init__(self):
            self.calls = []

        def list_pending(self, profile_id, **kwargs):
            """返回安全空列表。"""
            self.calls.append(("list", profile_id, kwargs))
            return {"profile_id": profile_id, "items": [], "total": 0}

        def respond(self, **kwargs):
            """返回不含内部身份的响应。"""
            self.calls.append(("respond", kwargs))
            return {
                "action": kwargs["action"],
                "changed": True,
                "item": {"item_type": kwargs["item_type"], "status": "rejected"},
            }

    plugin = FakePlugin()
    service = FakePendingCenter()
    plugin._pending_center = service
    controller = AgentRankApiController(plugin)
    owner = TokenPayload(sub=7, username="Alice", super_user=False)
    another_user = TokenPayload(sub=8, username="Alice", super_user=False)

    listed = controller.endpoint_pending_center(HOME_PROFILE, owner)
    responded = controller.endpoint_respond_pending(
        {
            "profile_id": HOME_PROFILE,
            "item_type": "question",
            "item_id": "question-1",
            "action": "reject",
        },
        owner,
    )

    assert listed["total"] == 0
    assert responded["item"]["status"] == "rejected"
    assert service.calls[0][2]["actor_id"] == "7"
    assert service.calls[1][1]["actor_id"] == "7"
    assert "actor_id" not in str(responded)

    assert controller.endpoint_pending_center(HOME_PROFILE, another_user)["profile_id"] == HOME_PROFILE


def test_start_pending_interview_persists_event_and_enqueues_agent_job():
    """启动接口只创建验收事件并入队，首题仍由反馈 Agent 异步生成。"""
    plugin = FakePlugin()
    _seed(plugin)
    plugin._repository.save_playback_snapshot(
        PlaybackSnapshot(
            HOME_PROFILE,
            source="playback_reporting",
            status="ready",
            samples=[
                PlaybackSample(
                    "sample-1",
                    "命运石之门",
                    "tv",
                    genres=["科幻"],
                    completed_episode_count=24,
                )
            ],
        )
    )
    controller = AgentRankApiController(plugin)
    owner = TokenPayload(sub=7, username="Alice", super_user=False)

    result = controller.endpoint_start_pending_interview(
        {
            "profile_id": HOME_PROFILE,
            "idempotency_key": "pending-interview-api-start",
            "total": 10,
        },
        owner,
    )
    events = plugin._repository.load_feedback_events(HOME_PROFILE)

    assert result["created"] is True
    assert result["total"] == 10
    assert result["queue_status"] == "queued"
    assert result["memory_delta"] == {}
    assert events[-1].analysis_id.startswith("pending-interview:")
    assert events[-1].analysis_id.endswith(":10")
    assert plugin._repository.load_pending_questions(HOME_PROFILE) == []


def test_lazy_pending_center_receives_configured_persona_prompt():
    """API 懒创建待办中心时保留独立人设配置。"""
    plugin = FakePlugin()
    plugin._config["persona_prompt"] = "克里斯蒂娜式未来道具研究所语气"
    plugin._conversation = object()
    controller = AgentRankApiController(plugin)

    service = controller._pending_center_service()

    assert service._persona_prompt == plugin._config["persona_prompt"]


def test_pending_center_rebinds_telegram_resolution_handler():
    """API 重新取得待办中心时补绑定跨端 Telegram 收束回调。"""
    plugin = FakePlugin()
    plugin._conversation = object()

    def resolver(item):
        return item

    plugin._runtime.interaction_service = SimpleNamespace(
        resolve_pending_item=resolver
    )
    controller = AgentRankApiController(plugin)

    service = controller._pending_center_service()

    assert service._resolution_handler is resolver


def test_data_export_allows_logged_in_users_and_reset_token_stays_actor_bound():
    """数据读取允许已登录用户，彻底重置令牌仍绑定签发时的 MP 用户。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    owner = TokenPayload(sub=7, username="Alice", super_user=False)
    other = TokenPayload(sub=8, username="Bob", super_user=False)
    another_user = TokenPayload(sub=9, username="Mallory", super_user=False)

    exported = controller.endpoint_data_export(HOME_PROFILE, owner)
    assert exported["profile"]["summary"] == "画像"
    assert "retention_policy" in exported

    assert controller.endpoint_data_export(HOME_PROFILE, another_user)["profile_id"] == HOME_PROFILE

    with pytest.raises(fastapi_module.HTTPException) as caught:
        controller.endpoint_reset_learning(
            {"profile_id": HOME_PROFILE, "confirm": False}, owner
        )
    assert caught.value.status_code == 409
    assert caught.value.detail == "重置交互学习需要明确确认"
    assert caught.value.headers["X-AgentRank-Error-Code"] == "confirmation_required"

    prepared = controller.endpoint_prepare_full_reset(
        {"profile_id": HOME_PROFILE}, owner
    )
    confirmation_token = prepared["confirmation_token"]
    confirmation_key = plugin._repository._confirmation_key(HOME_PROFILE)
    assert confirmation_token not in str(plugin.data[confirmation_key])

    with pytest.raises(fastapi_module.HTTPException) as caught:
        controller.endpoint_reset_full(
            {
                "profile_id": HOME_PROFILE,
                "confirmation_token": confirmation_token,
            },
            other,
        )
    assert caught.value.status_code == 403
    assert caught.value.detail == "确认令牌不属于当前用户"
    assert caught.value.headers["X-AgentRank-Error-Code"] == "confirmation_forbidden"

    reset = controller.endpoint_reset_full(
        {"profile_id": HOME_PROFILE, "confirmation_token": confirmation_token}, owner
    )
    assert reset["mode"] == "full"
    assert plugin._repository.load_profile(HOME_PROFILE) is None


def test_unified_feedback_endpoint_returns_event_state_and_board_revision():
    """统一反馈 API 返回创建/重复状态和最新榜单 revision。"""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)
    token = TokenPayload(sub=7, username="Alice", super_user=False)
    payload = {
        "profile_id": HOME_PROFILE,
        "candidate_id": "tmdb:1",
        "kind": "like",
        "idempotency_key": "like-request-1",
        "run_id": "run-old",
        "board_revision": 1,
    }

    created = controller.endpoint_feedback(payload, token)
    duplicate = controller.endpoint_feedback(payload, token)

    assert created["event_status"] == "created"
    assert created["board_revision"] == 1
    assert created["memory_delta"] == {}
    assert duplicate["event_status"] == "duplicate"
    assert duplicate["event"]["event_id"] == created["event"]["event_id"]

    projected_like = controller.overview(HOME_PROFILE)["data"]["board"][
        "recommendations"
    ][0]
    assert projected_like["feedback_kind"] == "like"

    disliked = controller.endpoint_feedback(
        {
            **payload,
            "kind": "dislike",
            "idempotency_key": "dislike-request-1",
        },
        token,
    )
    assert disliked["event"]["supersedes"] == created["event"][
        "event_id"
    ]
    assert disliked["board_changed"] is False
    assert disliked["current_count"] == 1
    assert disliked["queue_status"] == "retry_wait"
    assert controller.board(HOME_PROFILE)["data"]["recommendations"][0][
        "feedback_kind"
    ] == "dislike"

    cancelled = controller.endpoint_feedback(
        {
            **payload,
            "kind": "neutral",
            "idempotency_key": "neutral-request-1",
        },
        token,
    )
    assert cancelled["event"]["supersedes"] == disliked["event"][
        "event_id"
    ]
    assert cancelled["queue_status"] == "cancelled"
    assert controller.board(HOME_PROFILE)["data"]["recommendations"][0][
        "feedback_kind"
    ] == ""


def test_feedback_api_returns_queued_without_waiting_for_blocked_handler():
    """理解处理器阻塞时，反馈 API 仍立即返回已入队状态。"""
    plugin = FakePlugin()
    plugin._config["feedback_debounce_seconds"] = 0
    _seed(plugin)
    started = threading.Event()
    release = threading.Event()

    def blocking_handler(_job):
        """模拟长时间等待供应商响应的反馈理解处理器。"""
        started.set()
        release.wait(timeout=2)

    queue = FeedbackQueueService(
        plugin._repository,
        handler=blocking_handler,
        profile_ids=[HOME_PROFILE],
        poll_seconds=0.01,
    )
    plugin._feedback_queue = queue
    queue.start()
    try:
        controller = AgentRankApiController(plugin)
        token = TokenPayload(sub=7, username="Alice", super_user=False)
        begin = time.perf_counter()
        response = controller.endpoint_feedback(
            {
                "profile_id": HOME_PROFILE,
                "candidate_id": "tmdb:1",
                "kind": "like",
                "idempotency_key": "nonblocking-feedback-1",
                "run_id": "run-old",
                "board_revision": 1,
            },
            token,
        )
        elapsed = time.perf_counter() - begin

        assert response["queue_status"] == "queued"
        assert elapsed < 0.25
        assert started.wait(timeout=1)
    finally:
        release.set()
        queue.stop()


def test_feedback_api_queue_persists_understanding_without_changing_memory():
    """反馈 API 经后台队列落理解记录，但未确认前长期记忆保持不变。"""
    plugin = FakePlugin()
    plugin._config["feedback_debounce_seconds"] = 0
    _seed(plugin)
    repository = plugin._repository
    before = repository.load_preference_memory(HOME_PROFILE)
    understanding = FeedbackUnderstandingService(repository, FakeFeedbackAgent())
    queue = FeedbackQueueService(
        repository,
        handler=understanding.handle_job,
        profile_ids=[HOME_PROFILE],
        poll_seconds=0.01,
    )
    plugin._feedback_queue = queue
    queue.start()
    try:
        controller = AgentRankApiController(plugin)
        token = TokenPayload(sub=7, username="Alice", super_user=False)
        response = controller.endpoint_feedback(
            {
                "profile_id": HOME_PROFILE,
                "candidate_id": "tmdb:1",
                "kind": "like",
                "idempotency_key": "understanding-e2e-1",
                "run_id": "run-old",
                "board_revision": 1,
            },
            token,
        )
        event_id = response["event"]["event_id"]

        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            jobs = repository.load_feedback_queue(HOME_PROFILE)
            record = repository.load_feedback_understanding(HOME_PROFILE, event_id)
            if jobs and jobs[0].status == "completed" and record is not None:
                break
            time.sleep(0.005)
        else:
            pytest.fail("反馈理解队列未在限定时间内完成")
    finally:
        queue.stop()

    assert response["queue_status"] == "queued"
    assert record.outcome == "ambiguous"
    assert repository.load_preference_memory(HOME_PROFILE) == before


def test_analysis_comment_api_is_bearer_scoped_idempotent_and_nonblocking():
    """逐条评论 API 复用 profile 鉴权并只返回异步修订任务。"""
    plugin = FakePlugin()
    _seed(plugin)
    board = plugin._repository.load_board(HOME_PROFILE)
    board.recommendations[0].selection_source = "agent"
    board.recommendations[0].analysis_id = "analysis-api-1"
    board.recommendations[0].summary = "围绕旧案展开追查。"
    board.recommendations[0].reason = "你偏好快节奏，本作同样紧凑。"
    plugin._repository.save_board_with_recommendation_analyses(
        board,
        [
            RecommendationAnalysis(
                analysis_id="analysis-api-1",
                profile_id=HOME_PROFILE,
                candidate_id="tmdb:1",
                run_id="run-old",
                selection_source="agent",
                summary=board.recommendations[0].summary,
                reason=board.recommendations[0].reason,
                positive_evidence=[],
                counter_evidence=[],
                uncertainties=[],
                data_sources=["frozen_candidate"],
                support_percentage=60,
                policy_version="policy-v1",
                memory_revision=0,
                persona_version="1.0.0",
                skills_version="1.0.0",
                prompt_fingerprint="a" * 64,
                created_at="2026-07-28T00:00:00+00:00",
            )
        ],
    )
    controller = AgentRankApiController(plugin)
    allowed = TokenPayload(sub=7, username="Alice", super_user=False)
    another_user = TokenPayload(sub=8, username="Mallory", super_user=False)
    payload = {
        "profile_id": HOME_PROFILE,
        "candidate_id": "tmdb:1",
        "analysis_id": "analysis-api-1",
        "comment": "这部作品节奏并不紧凑",
        "idempotency_key": "analysis-comment-api-1",
        "run_id": "run-old",
        "board_revision": 1,
    }

    created = controller.endpoint_analysis_comment(payload, allowed)
    duplicate = controller.endpoint_analysis_comment(payload, allowed)

    assert created["queue_status"] == "queued"
    assert created["event"]["kind"] == "analysis_comment"
    assert "comment" not in created["event"]
    assert duplicate["event_status"] == "duplicate"
    assert duplicate["event"]["event_id"] == created["event"]["event_id"]
    other_created = controller.endpoint_analysis_comment(
        {**payload, "idempotency_key": "analysis-comment-api-2"}, another_user
    )
    assert other_created["event_status"] == "created"


def test_regular_user_status_and_config_options_include_all_profiles():
    """普通用户可读取全部已配置画像的状态与配置选项。"""
    plugin = FakePlugin()
    plugin._migration_status["status"] = "partial_failed"
    plugin._migration_status["failure_count"] = 1
    plugin._migration_status["profiles"][1]["status"] = "failed"
    plugin._migration_status["profiles"][1]["error"] = "ValueError"
    controller = AgentRankApiController(plugin)
    regular_user = TokenPayload(sub=8, username="Alice", super_user=False)

    status = controller.endpoint_status(regular_user)
    assert status["profiles"] == [
        {"profile_id": HOME_PROFILE, "username": "Alice"},
        {"profile_id": REMOTE_PROFILE, "username": "Alice"},
    ]
    assert status["default_profile_id"] == HOME_PROFILE
    assert [
        item["profile_id"] for item in status["migration"]["profiles"]
    ] == [HOME_PROFILE, REMOTE_PROFILE]
    assert status["migration"]["status"] == "partial_failed"
    assert status["migration"]["failure_count"] == 1

    options = controller.endpoint_config_options(regular_user)
    assert options["default_profile_id"] == HOME_PROFILE
    assert [
        item["profile_id"] for item in options["emby_identities"]
    ] == [HOME_PROFILE, REMOTE_PROFILE]
    assert "profile_access_map" not in options["config"]


@pytest.mark.parametrize("profile_id", ["", None])
def test_profile_endpoints_reject_missing_id_without_default_fallback(profile_id):
    """敏感读取不得用 default_profile_id 替换缺失的显式身份。"""
    controller = AgentRankApiController(FakePlugin())
    with pytest.raises(ApiContractError) as caught:
        controller.board(profile_id)
    assert caught.value.status_code == 422
    assert caught.value.code == "profile_id_required"


def test_unknown_profile_returns_stable_404_error():
    """未配置的 profile_id 不能读取其他 Emby 身份数据。"""
    controller = AgentRankApiController(FakePlugin())
    with pytest.raises(ApiContractError) as caught:
        controller.profile("emby:other:user-9")
    assert caught.value.status_code == 404
    assert caught.value.code == "unknown_profile"


def test_legacy_username_payload_is_not_accepted_as_profile_identity():
    """旧 username 请求字段不得回退或猜测为 profile_id。"""
    controller = AgentRankApiController(FakePlugin())
    with pytest.raises(ApiContractError) as caught:
        asyncio.run(controller.refresh({"username": "alice"}))
    assert caught.value.code == "profile_id_required"


def test_options_overview_board_profile_and_history_have_stable_data_shape():
    """Read APIs always return success plus a data object with explicit empties."""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)

    options = controller.config_options()
    overview = controller.overview(HOME_PROFILE)
    board = controller.board(HOME_PROFILE)
    profile = controller.profile(HOME_PROFILE)
    history = controller.run_history(HOME_PROFILE)
    board_history = controller.board_history(HOME_PROFILE)

    for response in (options, overview, board, profile, history, board_history):
        assert set(response) == {"success", "message", "data"}
        assert response["message"] == ""
    assert options["success"] is True
    assert options["data"]["emby_identities"] == [HOME_IDENTITY, REMOTE_IDENTITY]
    assert options["data"]["default_profile_id"] == HOME_PROFILE
    assert options["data"]["enablement"]["status"] == "ready"
    assert "users" not in options["data"]
    assert "default_user" not in options["data"]
    assert overview["data"]["profile_id"] == HOME_PROFILE
    assert overview["data"]["username"] == "Alice"
    assert overview["data"]["board"]["run_id"] == "run-old"
    assert overview["data"]["profile"]["summary"] == "画像"
    assert overview["data"]["history"][0]["run_id"] == "run-old"
    assert overview["data"]["history_total"] == 1
    assert board["data"]["recommendations"][0]["candidate_id"] == "tmdb:1"
    assert profile["data"]["summary"] == "画像"
    assert history["data"]["items"][0]["run_id"] == "run-old"
    assert board_history["data"]["items"][0]["board"]["run_id"] == "run-old"
    assert board_history["data"]["items"][0]["new_count"] == 1
    assert board_history["data"]["items"][0]["overlap_count"] == 0


@pytest.mark.parametrize("seeded", [False, True])
def test_overview_shares_reads_without_saving_health(monkeypatch, seeded):
    """总览含空列表时仍只读一次共享数据，且不再写入健康摘要。"""
    from collections import Counter
    from copy import deepcopy

    plugin = FakePlugin()
    if seeded:
        _seed(plugin)
    repository = plugin._repository
    plugin._attribution_service = SimpleNamespace(
        list_records=repository.load_outcome_attributions
    )
    expected_health = repository.build_learning_health(HOME_PROFILE).to_dict()
    before = deepcopy(plugin.data)
    reads = Counter()
    original_get = plugin.get_data

    def counted_get(key=None):
        """记录真实存储键的读取次数。"""
        reads[key] += 1
        return original_get(key)

    monkeypatch.setattr(plugin, "get_data", counted_get)
    result = AgentRankApiController(plugin).overview(HOME_PROFILE)["data"]
    for prefix in ("preference_memory", "pending_questions", "board_consumption", "attribution"):
        assert reads[repository._profile_key(prefix, HOME_PROFILE)] == 1
    assert result["learning_health"] == expected_health
    assert plugin.data == before
    assert bool(result["board"]) is seeded


def test_health_calculation_and_persistence_are_separate():
    """只计算不覆盖已有摘要，原业务接口仍保存计算结果。"""
    plugin = FakePlugin()
    repository = plugin._repository
    key = repository._learning_key("learning_health", HOME_PROFILE)
    plugin.data[key] = {"previous": True}
    computed = repository.calculate_learning_health(HOME_PROFILE)
    assert plugin.data[key] == {"previous": True}
    saved = repository.build_learning_health(HOME_PROFILE)
    assert saved == computed
    assert plugin.data[key] == computed.to_dict()


def test_config_options_merges_online_emby_identities_with_selected_offline_values():
    """配置选择器可显示在线用户，同时保留离线但已选的稳定身份。"""
    plugin = FakePlugin()

    class EmbyAccess:
        def enumerate_identities(self):
            return [EmbyIdentity("home", "user-2", "Bob")]

        def enumerate_libraries(self, identity):
            return [{"id": "movies", "name": "电影", "collection_type": "movies"}]

    plugin._emby_access = EmbyAccess()
    data = AgentRankApiController(plugin).config_options()["data"]
    profile_ids = {item["profile_id"] for item in data["emby_identities"]}
    assert profile_ids == {HOME_PROFILE, REMOTE_PROFILE, "emby:home:user-2"}
    assert data["config"]["emby_identities"] == [HOME_IDENTITY, REMOTE_IDENTITY]
    assert data["emby_libraries"][HOME_PROFILE][0]["name"] == "电影"


def test_status_and_overview_expose_gate_reason_and_preserve_old_board():
    """依赖阻断原因可见，且只读总览仍能查看旧画像和榜单。"""
    plugin = FakePlugin()
    _seed(plugin)
    plugin._enabled = False
    plugin._enablement = {
        "requested": True,
        "allowed": False,
        "status": "not_installed",
        "message": "未安装 Playback Reporting，插件无法启用",
        "capabilities": {
            HOME_PROFILE: {
                "profile_id": HOME_PROFILE,
                "status": "not_installed",
                "message": "未安装 Playback Reporting",
                "source": "playback_reporting",
            }
        },
    }
    controller = AgentRankApiController(plugin)

    status = controller.status()
    overview = controller.overview(HOME_PROFILE)

    assert status["data"]["enabled"] is False
    assert status["data"]["state"] == "blocked"
    assert status["data"]["enablement"]["status"] == "not_installed"
    assert overview["data"]["enablement"]["message"] == plugin._enablement["message"]
    assert overview["data"]["board"]["run_id"] == "run-old"
    assert overview["data"]["profile"]["run_id"] == "run-old"

    with pytest.raises(ApiContractError) as caught:
        asyncio.run(controller.refresh({"profile_id": HOME_PROFILE}))
    assert caught.value.status_code == 409
    assert caught.value.code == "plugin_blocked"


def test_refresh_maps_running_and_downstream_failure_to_stable_contracts():
    """Refresh exposes concurrency state and maps unexpected runtime errors."""
    plugin = FakePlugin()
    controller = AgentRankApiController(plugin)
    plugin.refresh_result = SimpleNamespace(
        status="running", message="busy", run_id="", final_count=0
    )

    running = asyncio.run(controller.refresh({"profile_id": HOME_PROFILE}))
    assert running["data"]["status"] == "running"

    plugin.refresh_result = RuntimeError("boom")
    with pytest.raises(ApiContractError) as caught:
        asyncio.run(controller.refresh({"profile_id": HOME_PROFILE}))
    assert caught.value.status_code == 502
    assert caught.value.code == "refresh_failed"


def test_refresh_can_immediately_accept_background_run_and_expose_progress():
    """后台刷新立即返回受理快照，进度端点读取同一运行状态。"""
    plugin = FakePlugin()
    calls = []
    progress = {
        "profile_id": HOME_PROFILE,
        "username": "Alice",
        "status": "queued",
        "message": "正在准备生成榜单",
        "active": True,
    }
    plugin._runtime = SimpleNamespace(
        start_refresh=lambda profile_id: calls.append(profile_id) or progress,
        run_progress=lambda profile_id: {**progress, "profile_id": profile_id},
    )
    controller = AgentRankApiController(plugin)

    accepted = asyncio.run(controller.refresh({"profile_id": HOME_PROFILE}))
    current = controller.run_progress(HOME_PROFILE)

    assert calls == [HOME_PROFILE]
    assert accepted["data"]["status"] == "queued"
    assert accepted["data"]["active"] is True
    assert current["data"] == progress


def test_playback_sync_uses_profile_scope_and_returns_status():
    """手动同步只读取受控 profile_id，并返回统一播放快照契约。"""
    plugin = FakePlugin()
    calls = []

    class PlaybackService:
        def collect(self, profile_id, config):
            calls.append((profile_id, config["default_profile_id"]))
            return PlaybackSnapshot(
                profile_id, "emby_native", "medium", "ready", username="Alice"
            )

        def status(self, profile_id):
            return PlaybackSnapshot(
                profile_id, "unavailable", "low", "idle", username="Alice"
            )

    plugin._playback_service = PlaybackService()
    result = asyncio.run(
        AgentRankApiController(plugin).playback_sync({"profile_id": HOME_PROFILE})
    )
    assert result["data"]["source"] == "emby_native"
    assert calls == [(HOME_PROFILE, HOME_PROFILE)]


def test_archive_restore_delete_and_clear_are_idempotent():
    """Repeated mutation requests return changed=false instead of duplicating effects."""
    plugin = FakePlugin()
    _seed(plugin)
    controller = AgentRankApiController(plugin)

    first_archive = controller.archive({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    second_archive = controller.archive({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    first_restore = controller.restore({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    second_restore = controller.restore({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    controller.archive({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    first_delete = controller.delete_archive(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"}
    )
    second_delete = controller.delete_archive(
        {"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"}
    )
    first_clear = controller.clear_profile({"profile_id": HOME_PROFILE, "confirm": True})
    second_clear = controller.clear_profile({"profile_id": HOME_PROFILE, "confirm": True})

    assert first_archive["data"]["changed"] is True
    assert second_archive["data"]["changed"] is False
    assert first_restore["data"]["changed"] is True
    assert second_restore["data"]["changed"] is False
    assert first_delete["data"]["changed"] is True
    assert second_delete["data"]["changed"] is False
    assert first_clear["data"]["changed"] is True
    assert second_clear["data"]["changed"] is False


def test_clear_profile_requires_explicit_confirmation():
    """Destructive profile cleanup has a hard confirmation parameter gate."""
    controller = AgentRankApiController(FakePlugin())
    with pytest.raises(ApiContractError) as caught:
        controller.clear_profile({"profile_id": HOME_PROFILE, "confirm": False})
    assert caught.value.status_code == 409
    assert caught.value.code == "confirmation_required"


def test_profile_tags_are_merged_archived_and_restored_without_cross_pollution():
    """删除标签进入归档，恢复原类别且正负标签切换不污染归档。"""
    plugin = FakePlugin()
    plugin._repository.save_profile(
        UserProfile(
            profile_id=HOME_PROFILE,
            username="Alice",
            summary="画像",
            tags=["悬疑", "科幻"],
            negative_tags=["拖沓"],
        )
    )
    controller = AgentRankApiController(plugin)

    added = controller.update_profile_tag(
        {"profile_id": HOME_PROFILE, "kind": "positive", "action": "add", "tag": "冷门佳作"}
    )
    removed = controller.update_profile_tag(
        {"profile_id": HOME_PROFILE, "kind": "positive", "action": "remove", "tag": "悬疑"}
    )
    negative = controller.update_profile_tag(
        {"profile_id": HOME_PROFILE, "kind": "negative", "action": "add", "tag": "过度煽情"}
    )

    assert added["data"]["changed"] is True
    assert removed["data"]["profile"]["tags"] == ["科幻", "冷门佳作"]
    assert removed["data"]["profile"]["archived_profile_tags"] == [
        {"kind": "positive", "tag": "悬疑"}
    ]
    assert negative["data"]["profile"]["negative_tags"] == ["拖沓", "过度煽情"]
    preferences = plugin._repository.load_profile_preferences(HOME_PROFILE)
    assert preferences.custom_tags == ["冷门佳作"]
    assert preferences.archived_tags == ["悬疑"]
    assert preferences.archived_negative_tags == []

    restored = controller.update_profile_tag(
        {"profile_id": HOME_PROFILE, "kind": "positive", "action": "restore", "tag": "悬疑"}
    )

    assert restored["data"]["profile"]["tags"] == ["悬疑", "科幻", "冷门佳作"]
    assert restored["data"]["profile"]["archived_profile_tags"] == []


def test_legacy_suppressed_tags_migrate_without_opposite_category_shadows():
    """旧屏蔽字段迁移时排除由正负类别切换产生的内部影子。"""
    preferences = ProfilePreferences.from_dict(
        {
            "profile_id": HOME_PROFILE,
            "custom_tags": ["冷门佳作"],
            "custom_negative_tags": ["过度煽情"],
            "suppressed_tags": ["悬疑", "过度煽情"],
            "suppressed_negative_tags": ["冷门佳作", "拖沓"],
            "schema_version": 2,
        }
    )

    assert preferences.archived_tags == ["悬疑"]
    assert preferences.archived_negative_tags == ["拖沓"]
    assert preferences.schema_version == 3


def test_profile_tag_rejects_invalid_kind_action_and_multiline_text():
    """人工标签 API 拒绝未知类别、动作和带换行的文本。"""
    controller = AgentRankApiController(FakePlugin())
    for payload in (
        {"profile_id": HOME_PROFILE, "kind": "other", "action": "add", "tag": "科幻"},
        {"profile_id": HOME_PROFILE, "kind": "positive", "action": "move", "tag": "科幻"},
        {"profile_id": HOME_PROFILE, "kind": "positive", "action": "add", "tag": "科幻\n悬疑"},
    ):
        with pytest.raises(ApiContractError) as caught:
            controller.update_profile_tag(payload)
        assert caught.value.code == "invalid_profile_tag"


def test_subscribe_route_is_stable_but_deferred_to_safety_task():
    """The route exists now and returns a stable unavailable error until Task 4.3."""
    controller = AgentRankApiController(FakePlugin())
    with pytest.raises(ApiContractError) as caught:
        controller.subscribe({"profile_id": HOME_PROFILE, "candidate_id": "tmdb:1"})
    assert caught.value.status_code == 409
    assert caught.value.code == "subscription_not_ready"
