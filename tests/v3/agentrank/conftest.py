"""AgentRank V3 测试使用宿主运行时一致的插件模块命名空间。"""

import importlib.util
import sys
from pathlib import Path

import pytest

from tests._bootstrap import prepare_v3_backend


prepare_v3_backend()

PLUGIN_DIR = Path(__file__).resolve().parents[3] / "plugins.v3" / "agentrank"
MODULE_NAME = "app.plugins.agentrank"

if MODULE_NAME not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        MODULE_NAME,
        PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)],
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("无法创建 AgentRank V3 生产命名空间模块")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    spec.loader.exec_module(module)


notification = importlib.import_module(f"{MODULE_NAME}.model.notification")


@pytest.fixture(params=("legacy", "rich") if notification.supports_rich_plugin_notice() else ("legacy",))
def rich_notifications(request, monkeypatch):
    """有原生富文本 SDK 时同时验收两条路径，旧宿主另有独立的 SDK 替身测试。"""
    if request.param == "legacy":
        monkeypatch.setattr(notification, "ContentType", None)
    return request.param == "rich"
