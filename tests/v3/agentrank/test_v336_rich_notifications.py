"""结构化通知的纯数据、宿主兼容、同步待办与原消息编辑回归。"""

import ast
import copy
import importlib
import importlib.util
import json
import socket
import sys
from dataclasses import FrozenInstanceError, dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from app.plugins.agentrank import AgentRank
from app.plugins.agentrank.adapter import notification as adapter
from app.plugins.agentrank.model import notification as fmt
from app.plugins.agentrank.model.board import RecommendationBoard, RecommendationItem
from app.plugins.agentrank.model.notification_types import build_notification_types
from app.plugins.agentrank.model.pending_center import PendingCenterItem, PendingNotice
from app.plugins.agentrank.model.telegram_retry import TelegramRetrySession
from app.plugins.agentrank.service.notification import NotificationService, _safe_notice_text, failure_notice_text
from app.plugins.agentrank.service.telegram_interaction import TelegramSelectionService
from app.plugins.agentrank.service.telegram_retry import TelegramRunRetryService
from app.plugins.agentrank.storage.repository import AgentRankRepository
from app.schemas.types import MessageType, NotificationChannel


@dataclass
class NotificationField:
    """模拟宿主结构化字段。"""

    label: str
    value: str
    full_width: bool = False


@dataclass
class NotificationBlock:
    """模拟宿主可折叠内容块。"""

    title: str = None
    text: str = None
    collapsed: bool = False


@dataclass
class NotificationLink:
    """模拟宿主链接。"""

    label: str
    url: str


@dataclass
class NotificationContent:
    """模拟宿主内容对象及其纯文本投影。"""

    title: str = None
    fields: list = field(default_factory=list)
    blocks: list = field(default_factory=list)
    links: list = field(default_factory=list)
    footer: str = None

    def plain_text(self):
        """按宿主示例合同渲染正文。"""
        return "\n".join([
            *[f"{item.label}：{item.value}" for item in self.fields],
            *[f"{item.title}\n{item.text}" for item in self.blocks],
            *[f"{item.label}：{item.url}" for item in self.links],
            *([self.footer] if self.footer else []),
        ])


@dataclass
class PluginNotificationSample:
    """模拟宿主通知样本。"""

    title: str
    text: str = None
    content: NotificationContent = None
    variables: dict = field(default_factory=dict)


@dataclass
class PluginNotificationType:
    """模拟宿主通知类型声明。"""

    type: str
    name: str
    description: str = None
    sample: PluginNotificationSample = None


SDK_EXPORTS = (
    "ContentType", "NotificationField", "NotificationBlock", "NotificationLink",
    "NotificationContent", "PluginNotificationSample", "PluginNotificationType",
)
RICH_KEYS = {"rich_content", "notice_type", "template_vars"}
NOW = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)


@pytest.fixture
def sdk_host(monkeypatch):
    """临时注入 SDK 并隔离探测模块，teardown 自动恢复全部 sys.modules 与原导出。"""
    def install(mode="rich"):
        """通过真实模块导入验证缺 SDK、缺 PluginMessage 与新宿主三种情况。"""
        sdk = ModuleType("app.sdk.notification")
        sdk.ContentType = SimpleNamespace() if mode == "no_plugin_message" else SimpleNamespace(PluginMessage="pluginMessage")
        for name in SDK_EXPORTS[1:]:
            setattr(sdk, name, globals()[name])
        monkeypatch.setitem(sys.modules, sdk.__name__, None if mode == "missing" else sdk)
        monkeypatch.setattr(importlib.import_module("app.sdk"), "notification",
                            None if mode == "missing" else sdk, raising=False)
        name = f"app.plugins.agentrank.model.agentrank_notification_probe_{mode}"
        spec = importlib.util.spec_from_file_location(name, fmt.__file__)
        assert spec is not None and spec.loader is not None
        probe = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, probe)
        spec.loader.exec_module(probe)
        for export in SDK_EXPORTS:
            monkeypatch.setattr(fmt, export, getattr(probe, export))
        return probe

    return install


@pytest.fixture
def rich(sdk_host):
    """为单个用例启用结构化宿主，不重新加载生产模块或污染其他测试命名空间。"""
    probe = sdk_host()
    assert probe.supports_rich_plugin_notice()
    return probe


class FakeChain:
    """分别记录同步直发、补按钮、模块编辑和链编辑，禁止接触网络。"""

    def __init__(self):
        """默认允许直发并返回原消息身份。"""
        self.direct = []
        self.posts = []
        self.edits = []
        self.chain_edits = []
        self.deletes = []
        self.direct_result = SimpleNamespace(success=True, message_id=42, chat_id=-100001, source="persisted-source")
        self.post_result = True
        self.edit_result = True
        self.post_error = False
        self.edit_error = False

    def send_direct_message(self, message):
        """返回同步消息身份。"""
        self.direct.append(message)
        return self.direct_result

    def post_message(self, message, **kwargs):
        """记录仅用于补挂按钮的同步投递。"""
        self.posts.append((message, kwargs))
        if self.post_error:
            raise RuntimeError("模拟补挂失败")
        return self.post_result

    def run_module(self, method, **kwargs):
        """只允许原地编辑，不接受隐式新消息。"""
        assert method == "edit_message"
        self.edits.append(kwargs)
        if self.edit_error:
            raise RuntimeError("模拟编辑失败")
        return self.edit_result

    def edit_message(self, **kwargs):
        """模拟旧链编辑入口。"""
        self.chain_edits.append(kwargs)
        return self.edit_result

    def delete_message(self, **kwargs):
        """返回删除失败以检查终态编辑回退。"""
        self.deletes.append(kwargs)
        return False


class FakePlugin:
    """独立内存插件，保留仓库的真实序列化和作用域行为。"""

    def __init__(self):
        """创建最小配置、消息记录与同步链。"""
        self._config = {"agent_display_name": "实验助手", "notification_type": "Plugin"}
        self.messages = []
        self.data = {}
        self.chain = FakeChain()

    def get_data(self, key=None):
        """读取深复制数据，兼容仓库枚举。"""
        if key is None:
            return [{"key": name, "value": copy.deepcopy(value)} for name, value in self.data.items()]
        return copy.deepcopy(self.data.get(key))

    def save_data(self, key, value):
        """保存数据副本，避免对象别名掩盖漏持久化。"""
        self.data[key] = copy.deepcopy(value)

    def del_data(self, key):
        """删除本测试实例的数据。"""
        self.data.pop(key, None)

    def post_message(self, **kwargs):
        """记录插件通知出口。"""
        self.messages.append(kwargs)


@pytest.fixture
def setup_services(monkeypatch):
    """替换三个延迟宿主入口，保留生产适配器和真实领域模型。"""
    monkeypatch.setattr(importlib.import_module("app.schemas.message"), "Message", SimpleNamespace)
    monkeypatch.setattr(importlib.import_module("app.sdk.config"), "settings", SimpleNamespace(
        MP_DOMAIN=lambda path: "https://mp.example/" + path,
    ))
    configs = [SimpleNamespace(name="configured-source", type="telegram", enabled=True, switchs=[MessageType.Plugin.value])]
    monkeypatch.setattr(importlib.import_module("app.sdk.services"), "ServiceConfigHelper",
                        SimpleNamespace(get_notification_configs=lambda: configs))
    plugin = FakePlugin()
    repository = AgentRankRepository(plugin)
    selection = TelegramSelectionService(
        plugin, repository, SimpleNamespace(), plugin._config,
        target_adapter=SimpleNamespace(resolve_userid=lambda _username: "1001"),
        token_factory=lambda: "sampletoken", now_factory=lambda: NOW,
    )
    return plugin, repository, selection, configs


def board():
    """创建五条含 HTML 特殊字符的图片选片榜单。"""
    return RecommendationBoard(
        profile_id="sample-profile", username="sample-user", run_id="sample-run", status="success",
        recommendations=[RecommendationItem(
            candidate_id=f"tmdb:{index}", rank=index, title=f"作品<{index}>&😀",
            reason="理由<推荐>&", summary="简介<故事>&", media_type="movie",
            backdrop_path="https://image.example/backdrop.jpg", source_ids={"tmdb": str(index)},
        ) for index in range(1, 6)],
    )


def pending_notice():
    """创建含敏感测试标记的问询，内部身份不得进入通知正文。"""
    return PendingNotice(item=PendingCenterItem(
        item_type="question", item_id="sample-question", profile_id="sample-profile",
        title="需要补充", summary="内容<确认>& emby:sample:private token=fixture-secret https://private.example/internal",
        created_at=NOW.isoformat(), status="pending",
        options=({"option_id": "one", "label": "选项一"},), allow_custom_answer=True,
    ), actor_id="private-actor")


def assert_rich(payload, kind):
    """核对正文、结构化对象和模板变量来自一致快照。"""
    assert payload["notice_type"] == kind
    if kind in {"board_selection", "board_summary"}:
        assert payload["rich_content"] is None
        assert payload["rich_message_format"] == "html"
        assert payload["rich_message"].startswith(f'<h3>{payload["title"]}</h3>')
    else:
        assert isinstance(payload["rich_content"], NotificationContent)
        assert payload["title"] == payload["rich_content"].title
        assert payload["text"] == payload["rich_content"].plain_text()
    assert payload["template_vars"] == fmt.sanitize_template_vars(payload["template_vars"])
    json.dumps(payload["template_vars"], allow_nan=False)


@pytest.mark.parametrize("mode", ["missing", "no_plugin_message"])
def test_legacy_probe_declarations_and_all_send_paths(sdk_host, setup_services, mode):
    """旧宿主三类普通通知、同步待办和重试编辑均不接收富文本新增键。"""
    probe = sdk_host(mode)
    assert not probe.supports_rich_plugin_notice()
    assert AgentRank.get_notification_types() == []
    plugin, repository, selection, configs = setup_services
    configs.clear()
    service = NotificationService(plugin)
    service.send_confirmation("sample-user", board())
    service.send_failure("sample-user", "failed", "sample-run", "原样原因", True)
    service.send_pending("sample-user", pending_notice())
    assert len(plugin.messages) == 3
    for payload in plugin.messages:
        assert not RICH_KEYS.intersection(payload)
        assert payload["parse_mode"] == "plain"
    assert plugin.messages[1]["text"] == failure_notice_text("failed", "sample-run", "原样原因", True)
    configs.append(SimpleNamespace(name="Telegram", type="telegram", enabled=True, switchs=[MessageType.Plugin.name]))
    assert selection.start_pending(username="sample-user", notice=pending_notice())
    assert not RICH_KEYS.intersection(vars(plugin.chain.direct[0]))
    assert set(vars(plugin.chain.direct[0])) == {
        "channel", "source", "mtype", "title", "text", "username", "userid", "targets",
        "buttons", "parse_mode", "disable_web_page_preview", "save_history",
    }
    assert plugin.chain.posts == []
    assert selection.start("sample-profile", "sample-user", board())
    selection_payload = plugin.messages[-1]
    assert not RICH_KEYS.intersection(selection_payload)
    assert selection_payload["parse_mode"] == "HTML"
    assert len(selection_payload["buttons"][0]) == 5
    assert selection_payload["text"].count("<code>") == 5
    session = repository.load_telegram_pending_session("sampletoken")
    assert selection._edit_session_terminal(session, "已处理")
    assert plugin.chain.chain_edits[-1] == {
        "channel": NotificationChannel.Telegram, "source": "persisted-source", "message_id": "42",
        "chat_id": "-100001", "title": "实验助手 · 已处理", "text": "已处理", "buttons": None,
    }
    retry = TelegramRunRetryService(plugin, repository, plugin._config, lambda _profile: {}, target_adapter=object())
    retry_session = retry_notice_session("submitted", "状态：重试中 <测试>&")
    assert retry._edit_card(retry_session)
    assert plugin.chain.edits[-1] == {
        "channel": NotificationChannel.Telegram, "source": "Telegram", "message_id": "42", "chat_id": "1001",
        "title": "实验助手 · 榜单运行", "text": "状态：重试中 &lt;测试&gt;&amp;",
        "buttons": [], "parse_mode": "HTML",
    }


@pytest.mark.parametrize("missing", ["ContentType", "NotificationContent", "PluginNotificationType", "PluginNotificationSample"])
def test_missing_sdk_exports_disable_static_types(rich, monkeypatch, missing):
    """声明所需导出缺失时返回空列表，能力探测依照正文支持合同。"""
    monkeypatch.setattr(fmt, missing, None)
    assert AgentRank.get_notification_types() == []
    if missing in {"ContentType", "NotificationContent"}:
        assert not fmt.supports_rich_plugin_notice()


def test_static_types_have_no_io_sensitive_data_or_shared_mutability(rich, monkeypatch):
    """六类声明无需实例，禁止配置、数据、磁盘和网络，并核对独立对象。"""
    def no_io(*_args, **_kwargs):
        """静态声明触碰外部边界就让实验失败。"""
        pytest.fail("静态通知声明不得读取外部状态")

    monkeypatch.setattr(importlib.import_module("app.sdk.services").ServiceConfigHelper, "get_notification_configs", no_io)
    for name in ("get_config", "get_data"):
        monkeypatch.setattr(AgentRank, name, no_io)
    monkeypatch.setattr("builtins.open", no_io)
    monkeypatch.setattr(Path, "open", no_io)
    monkeypatch.setattr(socket, "socket", no_io)
    kinds = AgentRank.get_notification_types()
    assert len(kinds) == 6
    assert {item.type: item.name for item in kinds} == {
        "board_selection": "今日策展", "board_summary": "榜单摘要", "run_failure": "运行异常",
        "run_retry": "运行重试", "pending_notice": "待办事项", "subscription_receipt": "订阅回执",
    }
    selection = next(item.sample for item in kinds if item.type == "board_selection")
    assert selection.title == selection.content.title == "榜单中心·今日策展"
    assert [field.value for field in selection.content.fields] == ["5 部", "2 部"]
    assert [block.collapsed for block in selection.content.blocks] == [False] * 5
    assert len({id(item.sample) for item in kinds}) == 6
    assert len({id(item.sample.variables) for item in kinds}) == 6
    assert len({id(item.sample.content.fields) for item in kinds}) == 6
    for item in kinds:
        assert isinstance(item, PluginNotificationType)
        assert item.name and item.description
        assert item.sample.title == item.sample.content.title == "榜单中心·" + item.name
        assert len(item.name) == 4 and len(item.sample.title) == 9
        assert all(len(f.label) == 4 and not f.full_width for f in item.sample.content.fields)
        assert item.sample.text == item.sample.content.plain_text()
        assert item.sample.variables == fmt.sanitize_template_vars(item.sample.variables)
        text = repr(item)
        for link in item.sample.content.links:
            prefix = "https://www.themoviedb.org/movie/"
            assert link.url.startswith(prefix)
            identity = link.url.removeprefix(prefix)
            assert identity.isascii() and identity.isdigit() and 0 < int(identity) and len(identity) <= 20
            text = text.replace(link.url, "[公开TMDB链接]")
        for forbidden in ("http://", "https://", "emby:", "token=", "password=", "userid", "profile_id", "username"):
            assert forbidden not in text.lower()
    kinds[0].sample.variables["total"] = "污染"
    kinds[0].sample.content.fields[0].value = "污染"
    kinds[0].sample.content.blocks.append(NotificationBlock(text="污染"))
    fresh = build_notification_types()
    assert fresh[0].sample.variables["total"] == "5"
    assert fresh[0].sample.content.fields[0].value == "5 部"
    assert len(fresh[0].sample.content.blocks) == 5


def test_template_vars_validate_exact_json_types_depth_and_detach_mutable_values():
    """保留名、私有名、关键字、循环、过深值和非有限浮点均被剔除。"""
    class FakeInt(int):
        """非原生整数不得进入 JSON 模板变量。"""

    cycle = []
    cycle.append(cycle)
    good = {"none": None, "boolean": True, "number": 2, "finite": 0.5,
            "text": "<&>", "nested": [{"level": [None, {"value": 2}]}]}
    bad = {**dict.fromkeys(fmt.RESERVED_TEMPLATE_NAMES, "reserved"), "_private": 1, "for": 1,
           "a-b": 1, "1bad": 1, "nan": float("nan"), "inf": float("inf"), "neg": -float("inf"),
           "subclass": FakeInt(2), "cycle": cycle, "deep": [[[[[]]]]], "object": object(),
           "tuple": (1,), "set": {1}, "key_type": {1: "bad"}, 123: "bad"}
    assert fmt.sanitize_template_vars({**good, **bad}) == good
    assert fmt.sanitize_template_vars([]) == {}
    sanitized = fmt.sanitize_template_vars(good)
    sanitized["nested"][0]["level"].append(4)
    assert sanitized != good


@pytest.mark.parametrize("limit", [0, 1, 2, 3, 4, 5, 120])
def test_utf16_field_does_not_split_emoji_or_explicit_surrogate_pairs(limit):
    """emoji 和显式 UTF-16 代理对都不产生半个字符，换行全部压平。"""
    for raw in (" 😀\n" * 200, " \ud83d\ude00\n" * 200):
        text = fmt.field(raw, limit)
        assert fmt.utf16_length(text) <= limit
        assert "\ufffd" not in text and "\n" not in text
        text.encode("utf-16-le").decode("utf-16-le")
    assert fmt.utf16_length("😀") == 2
    assert fmt.field("\ud83d\ude00", 2) == "😀"


class CardParser(HTMLParser):
    """核对渲染截断后没有残缺标签或危险链接。"""

    def __init__(self):
        """创建标签栈。"""
        super().__init__(convert_charrefs=True)
        self.tags = []

    def handle_starttag(self, tag, attrs):
        """只允许固定格式标签和 HTTP 链接。"""
        assert tag in {"b", "a"}
        if tag == "a":
            assert dict(attrs)["href"].startswith(("http://", "https://"))
        self.tags.append(tag)

    def handle_endtag(self, tag):
        """每个标签都必须完整闭合。"""
        assert self.tags.pop() == tag


def test_card_snapshot_html_escape_links_complete_lines_and_budget(rich):
    """卡片冻结，内容独立，动态文本只在 HTML 出口转义且所有行计入预算。"""
    card = fmt.Card(
        "<标题>&😀", "pending_notice", fields=(("<标签>", "<动态>&", True),),
        blocks=(("<块>", "<正文>&", False),),
        links=(("<详情>", 'https://mp.example/?a=1&b="two"'), ("危险", "javascript:alert(1)")),
        variables={"nested": [{"x": 1}]}, footer="<页脚>&",
    )
    with pytest.raises(FrozenInstanceError):
        card.title = "修改"
    first = card.rich_payload()
    first["rich_content"].fields[0].value = "污染"
    first["template_vars"]["nested"][0]["x"] = 9
    second = card.rich_payload()
    assert second["rich_content"].fields[0].value == "<动态>&"
    assert second["template_vars"]["nested"][0]["x"] == 1
    rendered = card.render(html_mode=True)
    for escaped in ("&lt;标题&gt;&amp;😀", "&lt;标签&gt;", "&lt;动态&gt;&amp;", "&lt;正文&gt;&amp;", "&lt;页脚&gt;&amp;", "a=1&amp;b=&quot;two&quot;"):
        assert escaped in rendered
    assert "javascript:" not in rendered and "&amp;lt;" not in rendered
    assert "<动态>&" in card.render()
    huge = fmt.Card("<&\"'" * 200, "pending_notice",
                    fields=(("<&" * 1000, "<&" * 1000, True),),
                    blocks=(("说明", "<&>😀\n" * 1000, False),), footer="<&\"'" * 200)
    for html_mode in (False, True):
        text = huge.render(html_mode=html_mode)
        assert fmt.utf16_length(text) <= 3500
        assert "其余内容请查看插件详情" in text
        if html_mode:
            parser = CardParser()
            parser.feed(text)
            parser.close()
            assert parser.tags == []


def test_safe_notice_text_preserves_legacy_redaction_rules():
    """公共脱敏入口与原兼容符号一致，覆盖每种地址、身份和凭据键。"""
    raw = ("前缀 emby:fixture:private http://private.example/path 192.0.2.12:8096 "
           "api-key=fixture-secret token=fixture-secret password=fixture-secret authorization=fixture-secret "
           "user_id=fixture-secret userid=fixture-secret host=private.example address=private.example base_url=private.example 后缀")
    text = fmt.safe_notice_text(raw)
    assert text == _safe_notice_text(raw)
    for secret in ("emby:fixture:private", "private.example", "192.0.2.12", "fixture-secret"):
        assert secret not in text
    assert text.startswith("前缀") and text.endswith("后缀")
    assert "[地址已隐藏]" in text and "[Emby身份已隐藏]" in text and "[敏感信息已隐藏]" in text


def test_summary_fallback_is_one_rich_message_without_reading_routes(rich, setup_services, monkeypatch):
    """新宿主摘要由宿主原生分发，不再遍历通知源或另外写 Web 历史。"""
    plugin, _, _, _ = setup_services

    def forbidden():
        """新宿主摘要不得走旧通知源分流。"""
        pytest.fail("富文本摘要不应读取路由")

    monkeypatch.setattr(adapter, "notification_configs", forbidden)
    interaction = SimpleNamespace(start=lambda *_args: False)
    assert NotificationService(plugin, interaction).send_confirmation("sample-user", board())
    assert len(plugin.messages) == 1
    payload = plugin.messages[0]
    assert_rich(payload, "board_summary")
    assert set(payload) == RICH_KEYS | {
        "mtype", "username", "disable_web_page_preview", "title", "text", "rich_message", "rich_message_format",
    }
    assert payload["mtype"] is MessageType.Plugin and payload["username"] == "sample-user"
    assert payload["disable_web_page_preview"] is True
    source = payload["rich_message"]
    assert '<blockquote>推荐：理由&lt;推荐&gt;&amp;<br>简介：简介&lt;故事&gt;&amp;</blockquote>' in source
    assert source.count('<blockquote>') == 5 and '<blockquote expandable>' not in source
    assert '/FakePlugin/main">查看榜单</a>' in source
    assert '<footer>请前往榜单中心手动订阅。</footer>' in source
    assert "运行 ID" not in payload["text"]


def test_failure_keeps_retry_buttons_and_pending_fallback_keeps_deep_link(rich, setup_services):
    """异常保留重试按钮，普通待办回退保留深链并清除摘要中的敏感信息。"""
    plugin, _, _, _ = setup_services
    buttons = [[{"text": "重试", "callback_data": "fixture-retry"}]]
    retry = SimpleNamespace(create_buttons=lambda *_args: buttons)
    service = NotificationService(plugin, retry_service=retry)
    service.send_failure("sample-user", "failed", "sample-run",
                         "故障<原因>& token=fixture-secret emby:fixture:private", True, profile_id="sample-profile")
    failure = plugin.messages[0]
    assert_rich(failure, "run_failure")
    assert failure["buttons"] == buttons and failure["username"] == "sample-user"
    assert failure["mtype"] is MessageType.Plugin
    assert "原有榜单：已保留" in failure["text"] and "故障<原因>&" in failure["text"]
    assert service.send_pending("sample-user", pending_notice()) is False
    pending = plugin.messages[1]
    assert_rich(pending, "pending_notice")
    assert pending["rich_content"].links[0].url == "https://mp.example/#/plugin-app/FakePlugin/main?panel=pending"
    assert "link" not in pending
    assert "补充问询" in pending["text"] and "待回答" in pending["text"] and "自定义回答" in pending["text"]
    assert "后续处理：可重试" in failure["text"]
    for forbidden in ("fixture-secret", "private-actor", "emby:fixture:private", "private.example", "sample-profile"):
        assert forbidden not in repr(plugin.messages)


def retry_notice_session(status, message):
    """构造已绑定原消息的重试会话，不触发后台任务。"""
    return TelegramRetrySession(
        token="sampletoken", profile_id="sample-profile", username="sample-user", telegram_userid="1001",
        run_id="sample-run", message=message, created_at=NOW.isoformat(), expires_at=NOW.isoformat(),
        status=status, source="Telegram", message_id="42", chat_id="1001",
    )


@pytest.mark.parametrize("status,body,label,has_buttons", [
    ("submitted", "正在分析<候选>& token=fixture-secret", "进行中", False),
    ("completed", "状态：已完成\n作品<候选>&", "已完成", False),
    ("completed", "状态：已完成（推荐不足）\n作品<候选>&", "已完成（推荐不足）", False),
    ("open", "原因：失败<候选>& token=fixture-secret", "重试失败", True),
    ("open", "状态：已停止\n阶段<候选>&", "已停止", True),
    ("open", "状态：已有任务运行中\n阶段<候选>&", "已有任务运行中", True),
])
def test_retry_edits_only_original_message_with_structured_html_and_metadata(
    rich, setup_services, monkeypatch, status, body, label, has_buttons,
):
    """进行中和所有终态只编辑原消息，无按钮时显式等待宿主编辑间隔。"""
    plugin, repository, _, _ = setup_services
    monkeypatch.setattr(adapter, "plugin_app_link", lambda _plugin: "")
    retry = TelegramRunRetryService(plugin, repository, plugin._config, lambda _profile: {}, target_adapter=object())
    assert retry._edit_card(retry_notice_session(status, body))
    assert len(plugin.chain.edits) == 1 and not plugin.messages and not plugin.chain.posts
    edit = plugin.chain.edits[0]
    assert edit["message_id"] == "42" and edit["chat_id"] == "1001" and edit["source"] == "Telegram"
    assert edit["parse_mode"] == "HTML" and bool(edit["buttons"]) is has_buttons
    assert f"状态：{label}" in edit["text"]
    assert "&lt;候选&gt;&amp;" in edit["text"] and "<候选>" not in edit["text"]
    assert "fixture-secret" not in edit["text"]
    source = edit["metadata"]["telegram_rich_message"]
    assert source.startswith("### 榜单中心·运行重试")
    assert "| 运行状态 |" in source and "fixture-secret" not in source
    assert ("telegram_wait_for_edit_interval" in edit["metadata"]) is not has_buttons


@pytest.mark.parametrize("failure", ["false", "exception", "missing"])
def test_retry_edit_failure_has_no_send_or_chain_edit_fallback(rich, setup_services, failure):
    """重试编辑拒绝、异常或缺入口时保留原卡片，绝不另发或走链回退。"""
    plugin, repository, _, _ = setup_services
    plugin.chain.edit_result = False
    plugin.chain.edit_error = failure == "exception"
    if failure == "missing":
        plugin.chain.run_module = None
    retry = TelegramRunRetryService(plugin, repository, plugin._config, lambda _profile: {}, target_adapter=object())
    assert not retry._edit_card(retry_notice_session("submitted", "正在准备"))
    assert plugin.messages == plugin.chain.posts == plugin.chain.direct == plugin.chain.chain_edits == []


def test_completed_retry_retains_board_link_buttons(rich, setup_services):
    """重试完成后仍保留榜单详情入口，有按钮时不附加无按钮等待元数据。"""
    plugin, repository, _, _ = setup_services
    retry = TelegramRunRetryService(plugin, repository, plugin._config, lambda _profile: {}, target_adapter=object())
    assert retry._edit_card(retry_notice_session("completed", "状态：已完成"))
    edit = plugin.chain.edits[0]
    assert edit["buttons"] == [[{
        "text": "查看榜单", "url": "https://mp.example/#/plugin-app/FakePlugin/main",
    }]]
    assert "telegram_rich_message" in edit["metadata"]
    assert "telegram_wait_for_edit_interval" not in edit["metadata"]
    assert plugin.chain.posts == plugin.messages == []


def test_pending_direct_persists_identity_before_strict_rich_button_attach(rich, setup_services, monkeypatch):
    """同步直发带富文本，保存真实来源和身份后才以严格投递补挂原消息按钮。"""
    plugin, repository, selection, _ = setup_services
    original_post = plugin.chain.post_message

    def post_after_save(message, **kwargs):
        """在补挂发生的瞬间回读真实持久化会话。"""
        saved = repository.load_telegram_pending_session("sampletoken")
        assert (saved.message_id, saved.chat_id, saved.source) == ("42", "-100001", "persisted-source")
        return original_post(message, **kwargs)

    monkeypatch.setattr(plugin.chain, "post_message", post_after_save)
    link = "https://mp.example/#/plugin-app/FakePlugin/main?panel=pending"
    assert selection.start_pending(username="sample-user", notice=pending_notice(), detail_link=link) is True
    assert len(plugin.chain.direct) == len(plugin.chain.posts) == 1
    direct = vars(plugin.chain.direct[0])
    assert_rich(direct, "pending_notice")
    assert direct["source"] == "configured-source"
    assert direct["username"] == "sample-user" and direct["targets"] == {"telegram_userid": "1001"}
    message, options = plugin.chain.posts[0]
    attached = vars(message)
    assert_rich(attached, "pending_notice")
    assert attached["original_message_id"] == "42"
    assert attached["original_chat_id"] == "-100001"
    assert attached["source"] == "persisted-source" and attached["save_history"] is False
    assert options == {"_strict_delivery": True}
    assert attached["buttons"] == direct["buttons"]
    assert attached["rich_content"].links[0].url == link
    assert not plugin.chain.edits and not plugin.messages
    assert "fixture-secret" not in repr(direct) and "private-actor" not in repr(direct)


@pytest.mark.parametrize("post_failure", ["false", "exception", "missing"])
@pytest.mark.parametrize("module_available", [True, False])
def test_pending_attach_falls_back_to_original_html_edit(rich, setup_services, post_failure, module_available):
    """表格补挂不支持或失败时，只回退原消息 HTML 编辑，旧链入口同样兼容。"""
    plugin, _, selection, _ = setup_services
    plugin.chain.post_result = False
    plugin.chain.post_error = post_failure == "exception"
    if post_failure == "missing":
        plugin.chain.post_message = None
    if not module_available:
        plugin.chain.run_module = None
    assert selection.start_pending(username="sample-user", notice=pending_notice())
    edits = plugin.chain.edits if module_available else plugin.chain.chain_edits
    assert len(edits) == 1 and not plugin.messages
    edit = edits[0]
    assert edit["message_id"] == "42" and edit["chat_id"] == "-100001"
    assert edit["source"] == "persisted-source" and edit["buttons"]
    assert "&lt;确认&gt;&amp;" in edit["text"] and "fixture-secret" not in edit["text"]
    if module_available:
        assert edit["parse_mode"] == "HTML"


@pytest.mark.parametrize("module_available", [True, False])
def test_pending_terminal_only_edits_without_buttons_and_never_posts(rich, setup_services, module_available):
    """无按钮终态走模块编辑与等待元数据，缺模块时仅回退链编辑。"""
    plugin, repository, selection, _ = setup_services
    assert selection.start_pending(username="sample-user", notice=pending_notice())
    plugin.chain.posts.clear()
    if not module_available:
        plugin.chain.run_module = None
    session = repository.load_telegram_pending_session("sampletoken")
    assert selection._edit_session_terminal(session, "已完成<处理>& token=fixture-secret")
    edit = (plugin.chain.edits if module_available else plugin.chain.chain_edits)[-1]
    assert edit["buttons"] is None
    assert "已处理" in edit["text"] and "&lt;处理&gt;&amp;" in edit["text"]
    assert "fixture-secret" not in edit["text"]
    if module_available:
        assert edit["metadata"]["telegram_wait_for_edit_interval"] is True
        assert "榜单中心·待办事项" in edit["metadata"]["telegram_rich_message"]
        assert edit["parse_mode"] == "HTML"
    assert plugin.chain.posts == plugin.messages == []
    plugin.chain.edit_result = False
    assert not selection._post_pending_terminal(session, {}, "收束失败")
    assert plugin.chain.posts == plugin.messages == []


def test_selection_post_keeps_cover_html_caption_and_five_three_buttons(rich, setup_services):
    """交互榜单附结构化内容，同时保留 Telegram 图片说明和编号按钮。"""
    plugin, repository, selection, _ = setup_services
    assert selection.start("sample-profile", "sample-user", board())
    payload = plugin.messages[0]
    assert payload["image"] == "https://image.example/backdrop.jpg"
    assert payload["parse_mode"] == "HTML"
    assert [len(row) for row in payload["buttons"]] == [5, 3]
    assert payload["text"].count("<code>") == 5
    assert RICH_KEYS.issubset(payload)
    assert payload["notice_type"] == "board_selection"
    assert payload["rich_content"] is None
    source = payload["rich_message"]
    assert source.startswith('<img src="https://image.example/backdrop.jpg"><h3>榜单中心·今日策展</h3>')
    assert '<td>推荐数量</td><td><b>5 部</b></td><td>已选数量</td><td><b>0 部</b></td>' in source
    assert source.count('<a href="https://www.themoviedb.org/movie/') == 5
    assert '<p><b><a href="https://www.themoviedb.org/movie/1">01　作品&lt;1&gt;&amp;😀</a></b></p>' in source
    assert '<blockquote>推荐：理由&lt;推荐&gt;&amp;<br>简介：简介&lt;故事&gt;&amp;</blockquote>' in source
    assert source.count('<blockquote>') == 5 and '<blockquote expandable>' not in source
    assert payload["template_vars"] == {"selected_count": "0", "total": "5"}
    from app.plugins.agentrank.service.notification_format import caption_units

    assert caption_units(payload["title"], payload["text"], payload["link"]) < 1024
    session = repository.load_telegram_session("sampletoken")
    session.selected_ids = [session.candidate_ids[0]]
    selection._post(session, board(), notice="已选中一部")
    updated = plugin.messages[-1]
    assert updated["title"] == "榜单中心·今日策展"
    assert '<td>已选数量</td><td><b>1 部</b></td>' in updated["rich_message"]
    assert '01　作品&lt;1&gt;&amp;😀　✓</a></b></p>' in updated["rich_message"]
    assert '<h3>操作提示</h3><p>已选中一部</p>' in updated["rich_message"]


def test_confirmation_interaction_success_sends_board_selection_rich_content(rich, setup_services):
    """成功的 Telegram 交互分支发送独立片名 HTML，保留单次投递与按钮。"""
    plugin, _, selection, _ = setup_services
    service = NotificationService(plugin, interaction_service=selection)

    assert service.send_confirmation("sample-user", board())

    assert len(plugin.messages) == 1
    payload = plugin.messages[0]
    assert payload["notice_type"] == "board_selection"
    assert payload["rich_content"] is None
    assert payload["rich_message_format"] == "html"
    assert '<td>推荐数量</td><td><b>5 部</b></td>' in payload["rich_message"]
    assert payload["parse_mode"] == "HTML"
    assert [len(row) for row in payload["buttons"]] == [5, 3]


@pytest.mark.parametrize("edit_result", [True, False])
def test_selected_subscription_receipt_survives_repeat_and_expired_clicks(rich, setup_services, edit_result):
    """通过真实选择回调验证逐部回执、失败脱敏、重复点击和过期保护。"""
    plugin, repository, selection, _ = setup_services
    calls = []

    def subscribe(_profile, candidate, _threshold):
        """模拟新建、已有和失败三种结果。"""
        calls.append(candidate)
        if candidate == "tmdb:3":
            raise ValueError("无法识别 <媒体> token=private-sample")
        return SimpleNamespace(success=True, changed=candidate == "tmdb:1")

    selection._subscription_service.subscribe = subscribe
    plugin.chain.edit_result = edit_result
    repository.save_board(board())
    assert selection.start("sample-profile", "sample-user", board())
    event = {"channel": NotificationChannel.Telegram, "userid": "1001", "source": "Telegram",
             "original_message_id": 42, "original_chat_id": "1001"}
    for index in range(3):
        assert selection.handle_callback({**event, "text": f"ar:sampletoken:t:{index}"})
        updated = plugin.messages[-1]
        assert updated["original_message_id"] == 42 and updated["save_history"] is False
        assert f'{index + 1:02d}　作品&lt;{index + 1}&gt;&amp;😀　✓</a></b></p>' in updated["rich_message"]
        assert updated["rich_message"].count('<blockquote>') == 5
        assert updated["buttons"][1][1]["text"] == f"确认订阅（{index + 1}）"
    confirm = {**event, "text": "ar:sampletoken:c"}
    assert selection.handle_callback(confirm)
    edit_count = len(plugin.chain.edits)
    assert edit_count == (1 if edit_result else 2)
    if not edit_result:
        fallback = plugin.chain.edits[-1]
        assert fallback["message_id"] == 42 and fallback["buttons"] is None
        assert fallback["metadata"] == {"telegram_wait_for_edit_interval": True}
        assert fallback["parse_mode"] == "HTML" and "失败原因" in fallback["text"]
    assert selection.handle_callback(confirm)
    selection._now_factory = lambda: NOW.replace(day=22)
    assert selection.handle_callback(confirm)
    assert calls == ["tmdb:1", "tmdb:2", "tmdb:3"]
    assert len(plugin.messages) == 4 and not plugin.chain.posts and not plugin.chain.deletes
    assert len(plugin.chain.edits) == edit_count
    receipt = plugin.chain.edits[0]
    assert receipt["message_id"] == 42 and receipt["buttons"] is None
    assert receipt["title"] == "榜单中心·订阅回执" and receipt["title"] not in receipt["text"]
    assert receipt["metadata"]["telegram_wait_for_edit_interval"] is True
    source = receipt["metadata"]["telegram_rich_message"]
    assert "| 处理状态 | **部分完成** | 选择数量 | **3 部** |" in source
    assert "| 新增订阅 | **1 部** | 已有订阅 | **1 部** |" in source
    assert "订阅失败 | **1 部**" in source and "失败原因" in source
    assert "private-sample" not in repr(receipt) and "&lt;媒体&gt;" in source
    assert repository.load_telegram_session("sampletoken").status == "completed"


def test_receipt_caption_fallback_preserves_complete_html_lines(rich, setup_services):
    """旧图片卡的说明不能超 1024 个 UTF-16 单元或截断 HTML 标签。"""
    plugin, _, selection, _ = setup_services
    plugin.chain.edit_result = False
    card = fmt.build_subscription_receipt_card([("长片名😀" * 20, "failed", "<失败>" * 40)] * 5)
    event = {"source": "Telegram", "original_message_id": 42, "original_chat_id": "1001"}
    selection._edit_receipt(event, card)
    rich_edit, caption = plugin.chain.edits
    assert rich_edit["message_id"] == caption["message_id"] == 42
    assert caption["text"].endswith("其余内容请查看插件详情。")
    assert caption["text"].count("<b>") == caption["text"].count("</b>")
    assert fmt.utf16_length(f"<b>{caption['title']}</b>\n{caption['text']}") < 1024


def test_receipt_compact_success_and_all_failed(rich):
    """全部新增省略重复标签，全部失败时保留每部的具体原因。"""
    success = fmt.build_subscription_receipt_card([("甲", "created", ""), ("乙", "created", "")])
    assert success.fields == (("处理状态", "全部完成", False), ("新增订阅", "2 部", False))
    assert success.blocks[0][1] == "✅ 甲\n✅ 乙"
    failed = fmt.build_subscription_receipt_card([("甲", "failed", "无法识别"), ("乙", "failed", "服务超时")])
    assert failed.variables["failed"] == 2 and failed.variables["status"] == "全部失败"
    assert failed.blocks[-1] == ("失败原因", "甲 · 无法识别\n乙 · 服务超时", False)


def test_retry_stage_count_and_failure_do_not_infer_state_from_titles(rich, setup_services):
    """进度展示真实阶段，影片标题中的状态词不改变结果。"""
    plugin, repository, _, _ = setup_services
    retry = TelegramRunRetryService(plugin, repository, plugin._config, lambda _profile: {}, target_adapter=object())
    session = retry_notice_session("submitted", "状态：重试中\n当前阶段：候选筛选\n阶段：筛选作品")
    assert retry._edit_card(session)
    assert "当前阶段 | **候选筛选**" in plugin.chain.edits[-1]["metadata"]["telegram_rich_message"]
    session.status = "completed"
    session.message = "状态：已完成\n运行 ID：private-run\n推荐：1 条\n01　推荐不足"
    assert retry._edit_card(session)
    message, options = plugin.chain.posts[-1]
    assert options == {"_strict_delivery": True}
    assert message.original_message_id == "42" and message.original_chat_id == "1001"
    assert message.source == "Telegram" and message.save_history is False
    assert message.buttons[0][0]["text"] == "查看榜单"
    assert [f.value for f in message.rich_content.fields] == ["已完成", "1 部"]
    assert message.rich_content.blocks[0].collapsed and message.rich_content.blocks[0].title == "本轮榜单"
    assert "private-run" not in message.text and "已完成（推荐不足）" not in message.text
    session.status = "open"
    session.message = failure_notice_text("ranking_validation_failed", "r", "结果无效", True)
    assert retry._edit_card(session)
    edit = plugin.chain.edits[-1]
    assert edit["buttons"] and "异常阶段：智能排序" in edit["text"] and "异常原因" in edit["text"]


def test_retry_list_without_structured_edit_falls_back_to_same_message(rich, setup_services):
    """结构化更新失败只编辑同一条，不再次发送或重复执行任务。"""
    plugin, repository, _, _ = setup_services
    plugin.chain.post_result = False
    retry = TelegramRunRetryService(
        plugin, repository, plugin._config, lambda _profile: pytest.fail(), target_adapter=object(),
    )
    session = retry_notice_session("completed", "状态：已完成\n推荐：1 条\n01　星际穿越")
    assert retry._edit_card(session)
    assert len(plugin.chain.posts) == len(plugin.chain.edits) == 1 and not plugin.messages
    assert plugin.chain.edits[-1]["message_id"] == "42"
    assert "星际穿越" in plugin.chain.edits[-1]["metadata"]["telegram_rich_message"]
    assert retry._edit_card(session)
    assert len(plugin.chain.edits) == len(plugin.chain.posts) == 1


def test_config_error_and_admin_task_only_offer_valid_actions(rich, setup_services):
    """配置错误不发无效重试，管理员待办只开放详情入口。"""
    plugin, _, selection, _ = setup_services
    service = NotificationService(plugin, retry_service=SimpleNamespace(create_buttons=lambda *_: pytest.fail()))
    service.send_failure("sample-user", "permission_error", "run", "无权限", True, "profile")
    assert "按钮" not in plugin.messages[0]["text"] and "buttons" not in plugin.messages[0]
    assert "后续处理：检查配置" in plugin.messages[0]["text"]
    notice = PendingNotice(item=PendingCenterItem(
        item_type="command", item_id="example", profile_id="sample-profile", title="操作确认",
        summary="修改权重", created_at=NOW.isoformat(), status="pending_confirmation", requires_superuser=True,
    ), actor_id="sample-actor")
    assert selection.start_pending(username="sample-user", notice=notice, detail_link="https://mp.example/main")
    direct = plugin.chain.direct[-1]
    assert direct.buttons == [[{"text": "查看详情", "url": "https://mp.example/main"}]]
    assert "管理员" in direct.text and "操作内容" in direct.text


def test_telegram_sources_filter_switches_and_keep_monkeypatch_facade(setup_services, monkeypatch):
    """配置名称和值均可命中，禁用、异渠道、未分类来源被排除且名称去重。"""
    plugin, repository, selection, configs = setup_services
    configs[:] = [
        SimpleNamespace(name="value-source", type="telegram", enabled=True, switchs=[MessageType.Plugin.value]),
        SimpleNamespace(name="name-source", type=" Telegram ", enabled=True, switchs=[MessageType.Plugin.name]),
        SimpleNamespace(name="value-source", type="telegram", enabled=True, switchs=[MessageType.Plugin.name]),
        SimpleNamespace(name="off", type="telegram", enabled=False, switchs=[MessageType.Plugin.value]),
        SimpleNamespace(name="wechat", type="wechat", enabled=True, switchs=[MessageType.Plugin.value]),
        SimpleNamespace(name="empty", type="telegram", enabled=True, switchs=[]),
    ]
    assert adapter.telegram_notification_sources(MessageType.Plugin) == ["value-source", "name-source"]
    assert selection._notification_source(MessageType.Plugin) == "value-source"
    calls = []
    monkeypatch.setattr(TelegramSelectionService, "_notification_sources",
                        staticmethod(lambda mtype: calls.append(mtype) or ["patched"]))
    retry = TelegramRunRetryService(
        plugin, repository, plugin._config, lambda _profile: {},
        target_adapter=SimpleNamespace(resolve_userid=lambda _username: "1001"), now_factory=lambda: NOW,
    )
    assert retry.create_buttons("sample-profile", "sample-user", "sample-run", "故障")
    assert calls == [MessageType.Plugin]


@pytest.mark.parametrize("response", [
    SimpleNamespace(success=False), SimpleNamespace(success=True, message_id=None),
])
def test_pending_failed_direct_delivery_removes_unbound_session(rich, setup_services, response):
    """直发失败或缺少消息身份时，不补挂按钮并删除无法收束的临时会话。"""
    plugin, repository, selection, _ = setup_services
    plugin.chain.direct_result = response
    assert not selection.start_pending(username="sample-user", notice=pending_notice())
    assert repository.load_telegram_pending_session("sampletoken") is None
    assert plugin.chain.posts == plugin.chain.edits == plugin.messages == []


def test_pending_without_buttons_skips_all_attach_paths(rich, setup_services, monkeypatch):
    """无按钮卡片只同步直发一次，绝不把空按钮交给普通投递。"""
    plugin, _, selection, _ = setup_services
    monkeypatch.setattr(selection, "_pending_buttons", lambda *_args: [])
    assert selection.start_pending(username="sample-user", notice=pending_notice())
    assert len(plugin.chain.direct) == 1
    assert plugin.chain.posts == plugin.chain.edits == plugin.messages == []


def test_selection_terminal_uses_edit_and_never_posts_empty_buttons(rich, setup_services):
    """新宿主榜单终态删除失败也只编辑原卡片，不用空按钮投递冒充编辑。"""
    plugin, repository, selection, _ = setup_services
    assert selection.start("sample-profile", "sample-user", board())
    plugin.messages.clear()
    session = repository.load_telegram_session("sampletoken")
    event = {"source": "Telegram", "original_message_id": 42, "original_chat_id": "1001"}
    selection._post_terminal(session, event, "已处理", "结果&lt;完成&gt;")
    assert len(plugin.chain.edits) == 1
    assert plugin.chain.edits[0]["buttons"] is None
    assert plugin.chain.edits[0]["metadata"] == {"telegram_wait_for_edit_interval": True}
    assert plugin.chain.posts == plugin.messages == []


def test_builders_bound_and_redact_every_dynamic_text(rich):
    """四种构造器对每个动态文本先脱敏后限长，零推荐仍明确显示零。"""
    raw = "<动态>& token=fixture-secret emby:fixture:private " + "😀" * 1000
    cards = [
        fmt.build_board_summary_card(agent_name=raw, count=0, items=[
            {"rank": raw, "title": raw, "reason": raw, "summary": raw} for _index in range(20)
        ], run_id=raw),
        fmt.build_run_failure_card(agent_name=raw, status=raw, status_label=raw, run_id=raw, message=raw,
                                   old_board_preserved=False),
        fmt.build_run_retry_card(agent_name=raw, stage_status=raw, status_label=raw, run_id=raw,
                                 stage_message=raw, summary_lines=[raw] * 20, old_board_preserved=True),
        fmt.build_pending_notice_card(agent_name=raw, item_type=raw, type_label=raw, summary=raw,
                                      requires_superuser=True, allow_custom_answer=True),
    ]
    assert cards[0].variables["count"] == "0"
    assert len(cards[0].blocks) == 5
    assert len(cards[2].variables["summary_lines"]) == 8
    assert "管理员" in cards[3].content().plain_text() and "自定义回答" in cards[3].content().plain_text()
    for card in cards:
        assert "fixture-secret" not in repr(card.rich_payload())
        assert "emby:fixture:private" not in repr(card.rich_payload())
        assert fmt.utf16_length(card.render(html_mode=True)) <= 3500
        assert card.variables == fmt.sanitize_template_vars(card.variables)


def test_new_notification_modules_obey_pure_model_and_adapter_boundaries():
    """静态检查新模型无 I/O 或反向依赖，通知服务不再直导三种宿主入口。"""
    root = Path(fmt.__file__).parents[1]
    for relative in ("model/notification.py", "model/notification_types.py", "adapter/notification.py"):
        tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                assert ast.get_docstring(node)
            if isinstance(node, ast.ImportFrom):
                parts = (node.module or "").split(".")
                assert not {"service", "controller"}.intersection(parts)
                if relative.startswith("model/"):
                    assert not {"adapter", "storage"}.intersection(parts)
                    assert not (node.module or "").startswith("app.") or node.module == "app.sdk.notification"
            if relative.startswith("model/") and isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    assert node.func.id not in {"open", "get_config", "get_data", "save_data"}
                elif isinstance(node.func, ast.Attribute):
                    assert node.func.attr not in {"read_text", "write_text", "read_bytes", "write_bytes", "stat", "resolve"}
    for relative in ("service/notification.py", "service/telegram_interaction.py", "service/telegram_retry.py"):
        tree = ast.parse((root / relative).read_text(encoding="utf-8"))
        assert not any(isinstance(node, ast.ImportFrom) and node.module in {
            "app.sdk.services", "app.sdk.config", "app.schemas.message",
        } for node in ast.walk(tree))
