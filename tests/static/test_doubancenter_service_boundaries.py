"""通过真实源码与最小违规片段守护豆瓣中心的单向分层边界。"""

import ast
import json
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins.v3" / "doubancenter"
PACKAGE = "app.plugins.doubancenter"
COOKIE_MODULE = "app.adapters.external.cookiecloud"
COOKIE_SYMBOL = "CookieCloudHelper"
FORBIDDEN_LAYERS = {
    "model": ("service", "adapter", "controller", "storage"),
    "adapter": ("service", "controller"),
    "controller": ("adapter", "storage"),
    "service": ("controller",),
}
SERVICE_CLIENTS = (
    "requests", "httpx", "urllib.request", "redis",
    "app.chain", "app.db", "app.sdk.services", "app.modules",
    "app.adapters", "app.core", "app.helper", "app.utils", "app.log",
)
IO_METHODS = {
    "read_text", "write_text", "read_bytes", "write_bytes", "open", "stat",
    "resolve", "is_file", "is_dir", "is_symlink", "mkdir", "unlink",
    "exists", "glob", "rglob", "iterdir", "rename",
    "touch", "rmdir",
}


def _matches(module: str, prefix: str) -> bool:
    """只匹配完整模块或子模块，防止相似前缀误判。"""
    return module == prefix or module.startswith(prefix + ".")


def _imports(tree: ast.AST, package: str):
    """展开所有作用域内的导入，正确解析相对层级和本地别名。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                binding = alias.name if alias.asname else local
                yield node, alias.name, local, binding
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, package)
            for alias in node.names:
                target = f"{base}.{alias.name}"
                yield node, target, alias.asname or alias.name, target


def _qualified(node: ast.AST, aliases: dict[str, str]) -> str:
    """还原调用来源，识别重命名的模块、函数和绑定磁盘方法。"""
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_qualified(node.value, aliases)}.{node.attr}"
    if isinstance(node, ast.Call):
        return _qualified(node.func, aliases) + "()"
    return ""


def _plugin_layer(target: str) -> str:
    """兼容生产命名空间和顶层包写法，返回导入目标所属分层。"""
    for prefix in (PACKAGE, "doubancenter"):
        if target.startswith(prefix + "."):
            return target[len(prefix) + 1:].split(".")[0]
    return ""


def violations(source: str, relative: str) -> list[str]:
    """审计全部导入和模型磁盘调用，返回可定位的违规原因。"""
    path = Path(relative)
    layer = path.parts[0]
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    else:
        parts = parts[:-1]
    package = ".".join([PACKAGE, *parts])
    tree = ast.parse(source, filename=relative)
    imports = list(_imports(tree, package))
    aliases = {local: binding for _, _, local, binding in imports}
    failures = []
    for node, target, _, _ in imports:
        if _plugin_layer(target) in FORBIDDEN_LAYERS.get(layer, ()):
            failures.append(f"{relative}:{node.lineno}: 反向或绕层导入: {target}")
        if layer == "service" and any(_matches(target, client) for client in SERVICE_CLIENTS):
            failures.append(f"{relative}:{node.lineno}: 服务直连宿主或外部客户端: {target}")
        if _matches(target, COOKIE_MODULE) and not (
            relative == "adapter/douban_account.py" and target == f"{COOKIE_MODULE}.{COOKIE_SYMBOL}"
        ):
            failures.append(f"{relative}:{node.lineno}: CookieCloud 超出精确审计例外: {target}")
        if layer == "model" and any(_matches(target, client) for client in ("os", "shutil")):
            failures.append(f"{relative}:{node.lineno}: 模型磁盘客户端: {target}")
    if layer == "model":
        # 绑定方法赋给局部变量后仍保留来源，避免别名绕过调用守护。
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                qualified = _qualified(node.value, aliases)
                if qualified:
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            aliases[target.id] = qualified
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            target = _qualified(node.func, aliases)
            path_mutation = target.endswith(".replace") and any(
                _matches(target.replace("()", ""), prefix)
                for prefix in ("pathlib.Path", "pathlib.PosixPath", "pathlib.WindowsPath")
            )
            if path_mutation or target.rsplit(".", 1)[-1] in IO_METHODS or any(
                _matches(target, client) for client in ("os", "shutil")
            ):
                failures.append(f"{relative}:{node.lineno}: 模型磁盘 I/O: {target}")
    return failures


def test_production_layers_are_one_way():
    """扫描全部生产 Python 文件，例外约束同时覆盖根目录和存储层。"""
    failures = []
    for path in sorted(PLUGIN.rglob("*.py")):
        failures.extend(violations(path.read_text(encoding="utf-8-sig"), path.relative_to(PLUGIN).as_posix()))
    assert failures == [], "\n".join(failures)


def test_cookiecloud_exception_remains_exactly_registered():
    """精确核验原登记与生产导入，不扩充审计例外。"""
    entries = json.loads((ROOT / ".github/plugin-quality-exceptions.json").read_text(encoding="utf-8-sig"))
    assert [(entry["module"], entry["symbol"]) for entry in entries["DoubanCenter"]["imports"]] == [
        (COOKIE_MODULE, COOKIE_SYMBOL),
    ]
    source = (PLUGIN / "adapter/douban_account.py").read_text(encoding="utf-8-sig")
    assert any(target == f"{COOKIE_MODULE}.{COOKIE_SYMBOL}"
               for _, target, _, _ in _imports(ast.parse(source), PACKAGE + ".adapter"))


@pytest.mark.parametrize("layer, forbidden", [
    (layer, forbidden) for layer, targets in FORBIDDEN_LAYERS.items() for forbidden in targets
])
@pytest.mark.parametrize("form", ("absolute", "relative", "function", "nested", "package"))
def test_each_cross_layer_import_is_rejected(layer, forbidden, form):
    """分别拦截模块、函数、多级相对导入和包初始化文件中的绕层。"""
    relative = f"{layer}/task.py"
    if form == "absolute":
        source = f"import {PACKAGE}.{forbidden}.task as dependency"
    elif form == "relative":
        source = f"from .. import {forbidden} as dependency"
    elif form == "function":
        source = f"def run():\n    from ..{forbidden}.task import execute"
    elif form == "nested":
        relative = f"{layer}/nested/task.py"
        source = f"def run():\n    from ...{forbidden} import task"
    else:
        relative = f"{layer}/__init__.py"
        source = f"from ..{forbidden} import task"
    failures = violations(source, relative)
    assert any("反向或绕层导入" in failure and f".{forbidden}" in failure for failure in failures)


@pytest.mark.parametrize("client", SERVICE_CLIENTS)
@pytest.mark.parametrize("form", ("module", "from", "function"))
def test_each_service_client_is_rejected(client, form):
    """逐一证明所有受限客户端及宿主命名空间都会被拦截。"""
    source = f"import {client} as dependency"
    if form == "from":
        parent, _, symbol = client.rpartition(".")
        source = f"from {parent or client} import {symbol or 'Client'}"
    elif form == "function":
        source = f"def run():\n    from {client} import Client as dependency"
    failures = violations(source, "service/task.py")
    assert any("服务直连宿主或外部客户端" in failure and client in failure for failure in failures)


@pytest.mark.parametrize("method", sorted(IO_METHODS))
@pytest.mark.parametrize("inside_function", (False, True))
def test_each_model_disk_method_is_rejected(method, inside_function):
    """逐个核验磁盘方法，包括目录创建删除和函数内调用。"""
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
    "from pathlib import Path as Location\nLocation('a').replace('b')",
    "from pathlib import Path\npath = Path('a')\npath.replace('b')",
])
def test_model_disk_aliases_are_rejected(source):
    """导入重命名和绑定方法均不能绕过磁盘调用检查。"""
    assert any("模型磁盘 I/O" in failure for failure in violations(source, "model/item.py"))


@pytest.mark.parametrize("relative, source", [
    ("model/item.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("service/task.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("controller/api.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("storage/records.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("__init__.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("adapter/other.py", f"def run():\n    from {COOKIE_MODULE} import {COOKIE_SYMBOL}"),
    ("adapter/douban_account.py", f"import {COOKIE_MODULE} as cloud"),
    ("adapter/douban_account.py", f"from {COOKIE_MODULE} import OtherHelper"),
    ("adapter/douban_account.py", f"from {COOKIE_MODULE} import *"),
])
def test_cookiecloud_exception_cannot_spread(relative, source):
    """路径和符号必须同时精确匹配，模块导入和通配符也不放行。"""
    assert any("CookieCloud 超出精确审计例外" in failure for failure in violations(source, relative))


@pytest.mark.parametrize("relative, source", [
    ("model/item.py", "from pathlib import Path\nfrom dataclasses import dataclass\nvalue = Path('data')"),
    ("service/task.py", "from app.schemas.types import MediaType\nfrom app.sdk.logging import logger\nfrom app.sdk.config import settings\nfrom app.sdk.media import MetaInfo"),
    ("service/task.py", "from ..adapter.host_media import MediaChain\nfrom ..storage import records"),
    ("adapter/host_media.py", "def run():\n    from app.chain.media import MediaChain"),
    ("adapter/task.py", "from ..model.runtime import publish_owner_cache"),
    ("controller/api.py", "from ..service import dashboard"),
    ("model/item.py", "import doubancenter.service_types"),
    ("model/item.py", "def parse(text: str):\n    return text.replace('a', 'b')"),
    ("service/task.py", "import app.sdk.services_types\nimport httpx_types"),
    ("adapter/douban_account.py", f"from {COOKIE_MODULE} import {COOKIE_SYMBOL} as helper"),
])
def test_allowed_imports_and_pure_path_data_pass(relative, source):
    """验证合法方向、公共 SDK、纯路径与相似模块名不会被误伤。"""
    assert violations(source, relative) == []
