"""从真实源码和最小正反例守护 AgentRank 单向分层；无需宿主或 conftest。"""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins.v3" / "agentrank"
PACKAGE = "app.plugins.agentrank"
FORBIDDEN_LAYERS = {
    "model": ("service", "adapter", "controller", "storage"),
    "adapter": ("service", "controller"),
    "controller": ("adapter", "storage"),
    "service": ("controller",),
    "storage": ("service", "controller", "adapter"),
}
SERVICE_CLIENTS = (
    "requests", "httpx", "aiohttp", "urllib.request", "redis", "sqlite3",
    "app.chain", "app.db", "app.sdk.services", "app.sdk.config",
    "app.schemas.message", "app.modules", "app.adapters", "app.core",
    "app.helper", "app.utils", "app.log",
)
MODEL_HOST_DATA = ("app.sdk.notification", "app.schemas.types")
DISK_CLIENTS = ("os", "shutil", "pathlib", "tempfile", "subprocess")
IO_METHODS = {
    "open", "read_text", "write_text", "read_bytes", "write_bytes",
    "stat", "lstat", "resolve", "is_file", "is_dir", "is_symlink",
    "mkdir", "unlink", "exists", "glob", "rglob", "iterdir", "rename",
    "touch", "rmdir", "readlink", "symlink_to", "hardlink_to", "chmod",
}
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def _matches(module: str, prefix: str) -> bool:
    """按模块段匹配，放行 urllib.parse 及相似但不同的模块名称。"""
    return module == prefix or module.startswith(prefix + ".")


def _imports(tree: ast.AST, package: str):
    """展开各作用域的 import/from、相对导入与别名，包括包初始化。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                yield node, alias.name, local, alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, package)
            for alias in node.names:
                target = f"{base}.{alias.name}"
                yield node, target, alias.asname or alias.name, target


def _plugin_layer(target: str) -> str:
    """识别生产命名空间和顶层插件包，避免相似前缀误伤。"""
    for prefix in (PACKAGE, "agentrank"):
        if target.startswith(prefix + "."):
            return target[len(prefix) + 1:].split(".")[0]
    return ""


def _qualified(node: ast.AST, aliases: dict, seen=frozenset()) -> set[str]:
    """递归跟踪多跳局部别名、绑定方法和静态 getattr，并阻断循环赋值。"""
    if isinstance(node, ast.Name):
        if node.id in aliases and node.id not in seen:
            result = set()
            for value in aliases[node.id]:
                if isinstance(value, str):
                    result.add(value)
                else:
                    result.update(_qualified(value, aliases, seen | {node.id}))
            return result
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {f"{value}.{node.attr}" for value in _qualified(node.value, aliases, seen)}
    if isinstance(node, ast.NamedExpr):
        return _qualified(node.value, aliases, seen)
    if isinstance(node, ast.Call):
        functions = _qualified(node.func, aliases, seen)
        if (functions & {"getattr", "builtins.getattr"} and len(node.args) >= 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)):
            return {f"{value}.{node.args[1].value}"
                    for value in _qualified(node.args[0], aliases, seen)}
        return {function + "()" for function in functions}
    return set()


def _bindings(target: ast.AST, value: ast.AST):
    """同时处理普通、链式及元组/列表解包赋值。"""
    if isinstance(target, ast.Name):
        yield target.id, value
    elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
        if len(target.elts) == len(value.elts):
            for left, right in zip(target.elts, value.elts):
                yield from _bindings(left, right)


def _scope_nodes(scope: ast.AST):
    """收集本作用域节点，嵌套函数的局部别名不能污染其他函数。"""
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop(0)
        yield node
        if not isinstance(node, SCOPES):
            pending.extend(ast.iter_child_nodes(node))


def _disk_calls(scope: ast.AST, package: str, inherited=None):
    """在独立词法作用域内解析磁盘调用，支持闭包和局部绑定方法。"""
    nodes = list(_scope_nodes(scope))
    aliases = {name: list(values) for name, values in (inherited or {}).items()}
    arguments = getattr(scope, "args", None)
    if arguments is not None:
        for argument in ast.walk(arguments):
            if isinstance(argument, ast.arg):
                aliases[argument.arg] = [argument.arg]
    # 同一局部变量保留全部赋值来源，防止后续纯赋值掩掉前面的磁盘调用；
    # 当前作用域重绑定的名字先遮蔽外层同名变量，避免污染无关函数。
    local_names = set()
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            local_names.update(local for _, _, local, _ in _imports(node, package))
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                local_names.update(name for name, _ in _bindings(target, node.value))
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            local_names.update(name for name, _ in _bindings(node.target, node.value))
    for name in local_names:
        aliases.pop(name, None)
    for node in nodes:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for _, _, local, binding in _imports(node, package):
                aliases.setdefault(local, []).append(binding)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                for name, value in _bindings(target, node.value):
                    aliases.setdefault(name, []).append(value)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            for name, value in _bindings(node.target, node.value):
                aliases.setdefault(name, []).append(value)
    for node in nodes:
        if isinstance(node, SCOPES):
            yield from _disk_calls(node, package, aliases)
        elif isinstance(node, ast.Call):
            for target in sorted(_qualified(node.func, aliases)):
                path_replace = target.endswith(".replace") and _matches(
                    target.replace("()", ""), "pathlib"
                )
                if (target.rsplit(".", 1)[-1] in IO_METHODS or path_replace
                        or any(_matches(target, client) for client in DISK_CLIENTS)):
                    yield node, target


def violations(source: str, relative: str) -> list[str]:
    """返回带路径和行号的分层/宿主/磁盘违规，语法错误直接使门禁失败。"""
    path = Path(relative)
    layer = path.parts[0]
    package = ".".join([PACKAGE, *path.parent.parts])
    tree = ast.parse(source, filename=relative)
    failures = []
    for node, target, _, _ in _imports(tree, package):
        if _plugin_layer(target) in FORBIDDEN_LAYERS.get(layer, ()):
            failures.append(f"{relative}:{node.lineno}: 反向或绕层导入: {target}")
        if layer == "service" and any(_matches(target, client) for client in SERVICE_CLIENTS):
            failures.append(f"{relative}:{node.lineno}: 服务直连宿主或外部客户端: {target}")
        if layer == "model":
            if any(_matches(target, client) for client in (*DISK_CLIENTS, "io.open", "builtins.open")):
                failures.append(f"{relative}:{node.lineno}: 模型磁盘客户端: {target}")
            if (_matches(target, "app") and not _matches(target, PACKAGE)
                    and not any(_matches(target, allowed) for allowed in MODEL_HOST_DATA)):
                failures.append(f"{relative}:{node.lineno}: 模型宿主非纯数据导入: {target}")
    if layer == "model":
        for node, target in _disk_calls(tree, package):
            failures.append(f"{relative}:{node.lineno}: 模型磁盘 I/O: {target}")
    return failures


def test_production_layers_are_one_way():
    """扫描整个插件（含根入口与嵌套包），五层均无豁免文件。"""
    paths = sorted(PLUGIN.rglob("*.py"))
    assert paths, f"插件源码不存在: {PLUGIN}"
    assert set(FORBIDDEN_LAYERS) <= {path.relative_to(PLUGIN).parts[0] for path in paths}
    failures = []
    for path in paths:
        failures.extend(violations(
            path.read_text(encoding="utf-8-sig"), path.relative_to(PLUGIN).as_posix()
        ))
    assert failures == [], "\n".join(failures)


@pytest.mark.parametrize("layer, forbidden", [
    (layer, forbidden) for layer, targets in FORBIDDEN_LAYERS.items() for forbidden in targets
])
@pytest.mark.parametrize("form", ("absolute", "top_level", "relative", "function", "nested", "package", "star"))
def test_each_cross_layer_import_is_rejected(layer, forbidden, form):
    """逐一拦截所有禁止方向及绝对、相对、局部、星号和包初始化写法。"""
    relative = f"{layer}/task.py"
    if form == "absolute":
        source = f"import {PACKAGE}.{forbidden}.task as dependency"
    elif form == "top_level":
        source = f"from agentrank.{forbidden} import task"
    elif form == "relative":
        source = f"from .. import {forbidden} as dependency"
    elif form == "function":
        source = f"def run():\n    from ..{forbidden}.task import execute"
    elif form == "nested":
        relative = f"{layer}/nested/task.py"
        source = f"def run():\n    from ...{forbidden} import task"
    elif form == "package":
        relative = f"{layer}/__init__.py"
        source = f"from ..{forbidden} import task"
    else:
        source = f"from ..{forbidden}.task import *"
    assert any("反向或绕层导入" in failure and f".{forbidden}" in failure
               for failure in violations(source, relative))


@pytest.mark.parametrize("client", SERVICE_CLIENTS)
@pytest.mark.parametrize("form", ("module", "from", "function"))
def test_each_service_client_is_rejected(client, form):
    """每个受限客户端都覆盖模块别名、from 和函数内延迟导入。"""
    source = f"import {client} as dependency"
    if form == "from":
        parent, _, symbol = client.rpartition(".")
        source = f"from {parent or client} import {symbol or 'Client'}"
    elif form == "function":
        source = f"def run():\n    from {client} import Client as dependency"
    assert any("服务直连宿主或外部客户端" in failure and client in failure
               for failure in violations(source, "service/task.py"))


@pytest.mark.parametrize("client", DISK_CLIENTS)
@pytest.mark.parametrize("form", ("module", "from", "function"))
def test_model_disk_imports_are_rejected_even_without_calls(client, form):
    """磁盘客户端本身也不能进入纯 model，不能靠仅导入不调用放行。"""
    source = f"import {client} as disk"
    if form == "from":
        source = f"from {client} import helper as disk"
    elif form == "function":
        source = f"def parse():\n    import {client} as disk"
    assert any("模型磁盘客户端" in failure
               for failure in violations(source, "model/item.py"))


@pytest.mark.parametrize("client", [
    *(client for client in SERVICE_CLIENTS if client.startswith("app.")),
    "app.sdk.logging", "app.sdk.media", "app.sdk.queries",
    "app.schemas", "app.sdk.notification_extra", "app.schemas.types_extra",
])
@pytest.mark.parametrize("form", ("module", "from", "function"))
def test_model_host_non_data_imports_are_rejected(client, form):
    """模型宿主白名单仅开放通知值对象和 schema 类型，不连带放开父包。"""
    source = f"import {client} as host"
    if form == "from":
        parent, _, symbol = client.rpartition(".")
        source = f"from {parent} import {symbol} as host"
    elif form == "function":
        source = f"def parse():\n    from {client} import Value"
    assert any("模型宿主非纯数据导入" in failure
               for failure in violations(source, "model/item.py"))


@pytest.mark.parametrize("method", sorted(IO_METHODS))
@pytest.mark.parametrize("inside_function", (False, True))
def test_each_model_disk_method_is_rejected(method, inside_function):
    """逐个检查文件、目录及元数据方法，函数局部调用同样受限。"""
    source = f"path.{method}()"
    if inside_function:
        source = "def parse(path):\n    " + source
    assert any("模型磁盘 I/O" in failure and method in failure
               for failure in violations(source, "model/item.py"))


@pytest.mark.parametrize("source", [
    "open('data')",
    "from builtins import open as reader\nreader('data')",
    "import builtins as disk\ndisk.open('data')",
    "from io import open as reader\nreader('data')",
    "import os as disk\ndisk.stat('data')",
    "from os import stat as metadata\nmetadata('data')",
    "import os.path\nos.path.exists('data')",
    "from shutil import copy2 as copy\ncopy('a', 'b')",
    "import shutil as disk\ndisk.move('a', 'b')",
    "from pathlib import Path as Location\nLocation('.').read_text()",
    "from pathlib import Path as Location\nreader = Location.read_text\nreader(path)",
    "def parse(path):\n    reader = path.read_text\n    return reader()",
    "def parse(path):\n    reader: object = path.read_bytes\n    return reader()",
    "def parse(path):\n    first = path.write_text\n    second = first\n    third = second\n    third('data')",
    "def parse(path):\n    reader = backup = path.read_text\n    return backup()",
    "def parse(path):\n    reader, writer = path.read_text, path.write_text\n    return reader()",
    "def parse(path):\n    return (reader := path.read_text)()",
    "def parse(path):\n    reader = getattr(path, 'read_text')\n    return reader()",
    "def parse(path):\n    reader = path.read_text\n    def inner():\n        return reader()\n    return inner()",
    "from pathlib import Path\npath = Path('a')\npath.replace('b')",
    "from pathlib import Path as Location\nLocation('a').replace('b')",
    "def parse():\n    reader = open\n    return reader('data')",
    "def parse(path):\n    reader = path.read_text\n    reader()\n    reader = str",
    "def one(path):\n    reader = path.read_text\n    return reader()\ndef two(data):\n    reader = data.get\n    return reader('key')",
])
def test_model_disk_aliases_are_rejected(source):
    """磁盘调用不能借导入别名、局部变量、多跳/解包/海象或闭包绕过。"""
    assert any("模型磁盘 I/O" in failure
               for failure in violations(source, "model/item.py"))


@pytest.mark.parametrize("relative, source", [
    ("model/item.py", "from dataclasses import dataclass\nfrom typing import Any"),
    ("model/item.py", "from .prompt_defaults import DEFAULT_AGENT_PROMPT"),
    ("model/nested/__init__.py", "from ..identity import EmbyIdentity"),
    ("model/item.py", "from app.sdk.notification import NotificationContent"),
    ("model/item.py", "from app.schemas.types import MediaType"),
    ("model/item.py", "from app.schemas import types as schema_types"),
    ("model/item.py", "import agentrank.service_types"),
    ("model/item.py", "def parse(text):\n    return text.replace('a', 'b')"),
    ("model/item.py", "from datetime import datetime\nvalue = datetime.now().replace(year=2026)"),
    ("model/item.py", "from io import StringIO\nvalue = StringIO('data').read()"),
    ("model/item.py", "def one(item):\n    reader = item.get\n    return reader('a')\ndef two(other):\n    reader = other.pop\n    return reader('b')"),
    ("model/item.py", "reader = path.read_text\ndef parse(data):\n    reader = data.get\n    return reader('key')"),
    ("model/item.py", "reader = path.read_text\ndef parse(reader):\n    return reader('key')"),
    ("service/task.py", "from app.schemas.types import MediaType\nfrom app.sdk.logging import logger\nfrom app.sdk.media import MetaInfo"),
    ("service/task.py", "from ..adapter.subscription import default_subscribe_chain\nfrom ..storage import repository"),
    ("service/task.py", "import httpx_types\nimport app.sdk.services_types"),
    ("service/task.py", "from urllib.parse import quote"),
    ("adapter/task.py", "def run():\n    from app.chain.subscribe import SubscribeChain"),
    ("adapter/task.py", "from ..model.candidate import Candidate"),
    ("adapter/frontend_assets.py", "from pathlib import Path\ndata = Path('manifest').read_text()"),
    ("controller/api.py", "from ..service.conversation_factory import build_conversation_service"),
    ("storage/records.py", "from urllib.parse import quote, unquote"),
    ("storage/records.py", "from ..model.identity import EmbyIdentity"),
    ("storage/records.py", "from .data import PluginDataStore"),
    ("__init__.py", "from .controller.api import build_api_routes"),
])
def test_allowed_directions_data_imports_and_pure_operations_pass(relative, source):
    """合法方向、SDK 值对象、日志、纯 URL 编码及字符串操作不误杀。"""
    assert violations(source, relative) == []


@pytest.mark.parametrize("layer, target", [
    (layer, target) for layer, forbidden in FORBIDDEN_LAYERS.items()
    for target in FORBIDDEN_LAYERS if target not in forbidden
])
def test_each_allowed_layer_direction_passes(layer, target):
    """五层全部合法方向逐项放行，包含同层导入与包初始化。"""
    assert violations(f"from ..{target} import item", f"{layer}/__init__.py") == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--noconftest", "-q", "-p", "no:cacheprovider"]))
