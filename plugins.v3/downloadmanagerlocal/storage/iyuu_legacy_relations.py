"""旧辅种文件关系的批次反向索引；不跨批复用、不迁移原文件。"""

import json
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

from app.sdk.logging import logger

from ..model.state import IYUU_SOURCE_KEY_PREFIX

_BATCH = ContextVar("downloadmanager_legacy_relation_batch", default=None)


def legacy_scope(function):
    @wraps(function)
    def scoped(plugin, *args, **kwargs):
        previous = _BATCH.get()
        if previous is not None and previous[0] is plugin:
            return function(plugin, *args, **kwargs)
        token = _BATCH.set((plugin, {}))
        try:
            return function(plugin, *args, **kwargs)
        finally:
            _BATCH.reset(token)
    return scoped


def _read_index(plugin):
    get_path = getattr(plugin, "get_data_path", None)
    if not callable(get_path):
        return {}
    result, errors = {}, 0
    try:
        directory = Path(get_path())
        if not directory.is_dir():
            return result
        for path in directory.glob("iyuu_*"):
            if path.name.startswith(IYUU_SOURCE_KEY_PREFIX) or not path.is_file():
                continue
            source = path.stem.replace("iyuu_", "", 1)
            if not source or source == path.stem:
                source = path.name.replace("iyuu_", "", 1)
            if not source:
                continue
            try:
                history = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                errors += 1
                continue
            if not isinstance(history, list):
                errors += 1
                continue
            for item in history:
                if not isinstance(item, dict):
                    continue
                hashes = item.get("torrents")
                if hashes is None:
                    continue
                if isinstance(hashes, str):
                    identities = [hashes]
                elif isinstance(hashes, list):
                    identities = hashes
                else:
                    errors += 1
                    continue
                for identity in identities:
                    if isinstance(identity, str):
                        result.setdefault(identity, source)
    except (OSError, TypeError, ValueError):
        errors += 1
    if errors:
        logger.debug(f"辅种兼容关系：跳过 {errors} 份不可读记录，未猜测来源")
    return result


def legacy_source_hash(plugin, identity):
    batch = _BATCH.get()
    if batch is None or batch[0] is not plugin:
        return _read_index(plugin).get(identity, "")
    cached = batch[1]
    if "index" not in cached:
        cached["index"] = _read_index(plugin)
    return cached["index"].get(identity, "")
