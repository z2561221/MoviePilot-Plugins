"""用真实 AST 和违规片段守护备份中心的单向分层与宿主适配边界。"""

import ast
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins.v3" / "backupcenter"
PACKAGE = "backupcenter"
REFRESH_MODULE = "app.application.plugin.management"
REFRESH_SYMBOL = "refresh_plugin_registrations"
ALLOWED_SERVICE_HOST = (
    "app.sdk.config", "app.sdk.logging", "app.schemas", "app.types",
)
IO_METHODS = {
    "read_text", "write_text", "read_bytes", "write_bytes", "open", "stat",
    "resolve", "is_file", "is_dir", "is_symlink", "exists", "mkdir", "unlink",
    "rglob", "glob", "iterdir", "rename", "replace", "touch", "rmdir",
}


def _matches(module: str, prefix: str) -> bool:
    """匹配完整模块或其子模块，不按相似名称误放行。"""
    return module == prefix or module.startswith(prefix + ".")


def _imports(tree: ast.AST, module: str):
    """展开模块及函数内导入，解析别名与任意层级相对导入。"""
    package = module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node, alias.name, alias.asname or alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
            for alias in node.names:
                yield node, f"{base}.{alias.name}", alias.asname or alias.name


def _qualified(node: ast.AST, aliases: dict[str, str]) -> str:
    """还原调用表达式的导入来源，以识别重命名的磁盘客户端。"""
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_qualified(node.value, aliases)}.{node.attr}"
    return ""


def violations(source: str, relative: str) -> list[str]:
    """返回违规位置与原因；白名单只允许公共类型、日志和配置。"""
    path = Path(relative)
    layer = path.parts[0]
    module = PACKAGE + "." + ".".join(path.with_suffix("").parts)
    tree = ast.parse(source)
    imports = list(_imports(tree, module))
    aliases = {alias: target for _, target, alias in imports}
    failures = []
    forbidden_layers = {
        "model": ("service", "adapter", "controller", "storage"),
        "adapter": ("service", "controller"),
        "controller": ("adapter", "storage"),
    }.get(layer, ())
    for node, target, _ in imports:
        reason = ""
        if any(_matches(target, f"{PACKAGE}.{forbidden}") for forbidden in forbidden_layers):
            reason = "反向或绕层导入"
        if layer == "service" and (
            (_matches(target, "app") and not any(_matches(target, allowed) for allowed in ALLOWED_SERVICE_HOST))
            or any(_matches(target, external) for external in ("redis", "httpx", "requests", "urllib"))
            or target.rsplit(".", 1)[-1] in {"PluginManager", "SystemConfigOper"}
        ):
            reason = "服务直连宿主或外部客户端"
        if layer == "controller" and (
            target.rsplit(".", 1)[-1] == "PluginManager"
            or _matches(target, "app.sdk.plugin.manager")
            or _matches(target, "app.sdk.plugins")
        ):
            reason = "控制器直连插件管理器"
        if _matches(target, REFRESH_MODULE) and not (
            relative == "adapter/host.py" and target == f"{REFRESH_MODULE}.{REFRESH_SYMBOL}"
        ):
            reason = "注册刷新超出精确适配例外"
        if layer == "model" and any(_matches(target, client) for client in (
            "os", "shutil", "redis", "httpx", "requests", "urllib", "app.sdk.database",
        )):
            reason = "模型导入磁盘或外部客户端"
        if reason:
            failures.append(f"{relative}:{node.lineno}: {reason}: {target}")
    if layer == "model":
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            target = _qualified(node.func, aliases)
            if target in {"open", "builtins.open", "io.open"} or any(
                _matches(target, client) for client in ("os", "shutil")
            ) or (isinstance(node.func, ast.Attribute) and node.func.attr in IO_METHODS):
                failures.append(f"{relative}:{node.lineno}: 模型磁盘 I/O: {target}")
    return failures


def test_production_layers_are_one_way():
    """遍历全部生产分层文件，包括函数内导入，不让守护仅覆盖示例。"""
    failures = []
    for layer in ("model", "service", "adapter", "controller"):
        for path in sorted((PLUGIN / layer).rglob("*.py")):
            failures.extend(violations(path.read_text(encoding="utf-8"), path.relative_to(PLUGIN).as_posix()))
    assert failures == []


def test_registration_exception_remains_registered():
    """精确例外同时受原登记约束，不凭新增守护扩充宿主私有权限。"""
    entries = json.loads((ROOT / ".github/plugin-quality-exceptions.json").read_text(encoding="utf-8"))
    assert any(item["module"] == REFRESH_MODULE and item["symbol"] == REFRESH_SYMBOL
               for item in entries["BackupCenter"]["imports"])


@pytest.mark.parametrize("relative, source", [
    ("model/item.py", "from ..service import BackupService"),
    ("model/item.py", "def parse():\n    from ..adapter.host import HostAdapter"),
    ("model/item.py", "import backupcenter.controller.api as api"),
    ("model/item.py", "from pathlib import Path as Location\nLocation('.').read_text()"),
    ("model/item.py", "def parse(path):\n    return path.stat()"),
    ("model/item.py", "open('data')"),
    ("model/item.py", "from builtins import open as reader\nreader('data')"),
    ("model/item.py", "import os as disk\ndisk.replace('a', 'b')"),
    ("model/item.py", "from shutil import copy2 as copy\ncopy('a', 'b')"),
    ("service/task.py", "from app.sdk.plugin.manager import PluginManager"),
    ("service/task.py", "def run():\n    from app.sdk.database import create_backup"),
    ("service/task.py", "from app.db.systemconfig_oper import SystemConfigOper"),
    ("service/task.py", "import app.application.plugin.management"),
    ("service/task.py", "import requests as client"),
    ("service/task.py", "from urllib.request import urlopen"),
    ("service/task.py", "import app.sdk.configuration_typo"),
    ("adapter/host.py", "from ..service.backup_service import BackupService"),
    ("adapter/nested/client.py", "def run():\n    from ...controller.api import build_api_routes"),
    ("controller/api.py", "from ..adapter.host import HostAdapter"),
    ("controller/api.py", "from .. import storage"),
    ("controller/api.py", "from app.sdk.plugin.manager import PluginManager"),
    ("controller/api.py", "import app.sdk.plugin.manager as manager"),
    ("controller/api.py", "from app.sdk.plugin import manager"),
    ("adapter/other.py", f"from {REFRESH_MODULE} import {REFRESH_SYMBOL}"),
    ("adapter/host.py", f"from {REFRESH_MODULE} import remove_plugin"),
])
def test_minimal_violations_are_rejected(relative, source):
    """每个最小违规片段必须触发守护，防止全绿来自无效扫描。"""
    assert violations(source, relative)


@pytest.mark.parametrize("relative, source", [
    ("model/item.py", "from pathlib import Path\nfrom dataclasses import dataclass\nvalue = Path('data')"),
    ("service/task.py", "from app.sdk.logging import logger\nfrom app.sdk.config import settings\nfrom app.schemas.types import SystemConfigKey"),
    ("controller/api.py", "from ..service.application_service import BackupApplicationService"),
    ("adapter/host.py", f"from {REFRESH_MODULE} import {REFRESH_SYMBOL}"),
])
def test_exact_allowed_imports_and_pure_paths_pass(relative, source):
    """精准放行公共类型和适配例外，纯路径数据不被误当磁盘访问。"""
    assert violations(source, relative) == []
