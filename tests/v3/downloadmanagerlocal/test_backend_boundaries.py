"""后端模块依赖和共享限流协议的回归。"""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

from app.plugins.downloadmanagerlocal.utils.http import retry_after_seconds

PLUGIN = Path(__file__).resolve().parents[3] / "plugins.v3/downloadmanagerlocal"
PREFIX = "app.plugins.downloadmanagerlocal"


def _module_name(path):
    parts = list(path.relative_to(PLUGIN).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join([PREFIX, *parts])


def _dependencies():
    modules = {_module_name(path): path for path in PLUGIN.rglob("*.py")}
    graph = {}
    for name, path in modules.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        targets = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                imported = resolve_name("." * node.level + (node.module or ""), package) if node.level else node.module
                targets.add(imported)
                targets.update(f"{imported}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Import):
                targets.update(alias.name for alias in node.names)
        graph[name] = (targets & modules.keys()) - {name}
    return graph


def test_backend_imports_have_no_cycles_including_delayed_imports():
    """延迟导入也参与检查，防止拆文件后仍由业务模块相互初始化。"""
    graph = _dependencies()
    finished = set()

    def visit(name, trail):
        assert name not in trail, " -> ".join([*trail, name])
        if name in finished:
            return
        for dependency in graph[name]:
            visit(dependency, [*trail, name])
        finished.add(name)

    for name in graph:
        visit(name, [])


def test_models_utilities_and_adapters_do_not_import_orchestrators():
    """底层协议不能为复用一个小函数而反向加载业务编排或控制器。"""
    violations = [
        (name, dependency)
        for name, dependencies in _dependencies().items()
        if any(name.startswith(f"{PREFIX}.{layer}.") for layer in ("adapter", "model", "utils"))
        for dependency in dependencies
        if any(dependency.startswith(f"{PREFIX}.{layer}.") for layer in ("service", "controller"))
    ]
    assert violations == []


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Retry-After": "23"}, 23),
        ({"Retry-After": "0"}, 1),
        ({"Retry-After": "invalid"}, 300),
        ({"Retry-After": "-3"}, 300),
        ({"X-RateLimit-Reset": "invalid"}, 300),
        ({}, 300),
    ],
)
def test_shared_rate_limit_parser_retains_safe_fallback(headers, expected):
    """查询和下载共用相同协议；损坏响应头不能绕过站点冷却。"""
    assert retry_after_seconds(headers) == expected


def test_shared_rate_limit_parser_respects_reset_timestamp(monkeypatch):
    from app.plugins.downloadmanagerlocal.utils import http

    monkeypatch.setattr(http.time, "time", lambda: 1000)
    assert retry_after_seconds({"X-RateLimit-Reset": "1012"}) == 12
    assert retry_after_seconds({"X-RateLimit-Reset": "999"}, default=60) == 60
