"""重命名历史分页副本；原 rename_records 仍是兼容与恢复真源。"""

import hashlib
import json
from uuid import uuid4

from app.sdk.logging import logger
from sqlalchemy.exc import SQLAlchemyError

from ..model.state import RENAME_RECORDS_KEY, RENAME_RETRY_STATE_KEY

INDEX_KEY = "rename_history_page_index"
REVISION_KEY = "rename_history_page_revision"
PAGE_PREFIX = "rename_history_page_"
PAGE_SIZE = 100
RENAME_HISTORY_MAX_ITEMS = 1000


def _write(plugin, key, value):
    if plugin.save_data(key, value) is False:
        raise OSError("重命名历史分页写入未确认")


def _index(plugin):
    value = plugin.get_data(INDEX_KEY)
    if value is None:
        return None
    if (not isinstance(value, dict) or value.get("schema_version") != 1
            or not isinstance(value.get("items"), dict) or not isinstance(value.get("pages"), dict)):
        raise ValueError("重命名历史分页索引格式错误")
    if any(isinstance(entry, dict) for entry in value["items"].values()):
        value = dict(value)
        value["items"] = {key: [entry["time"], entry["page"]] if isinstance(entry, dict) else entry
                          for key, entry in value["items"].items()}
    return value


def _retain_latest_records(records):
    """按记录时间限制兼容真源和分页副本的共同保留集合。"""
    if len(records) <= RENAME_HISTORY_MAX_ITEMS:
        return records
    latest = sorted(
        records.items(),
        key=lambda item: str(item[1].get("time") or "") if isinstance(item[1], dict) else "",
        reverse=True,
    )[:RENAME_HISTORY_MAX_ITEMS]
    retained = {identity for identity, _ in latest}
    return {identity: record for identity, record in records.items() if identity in retained}


def _publish(plugin, records, changed, *, canonical):
    original_identities = set(records)
    records = _retain_latest_records(records)
    changed = set(changed) | (original_identities - set(records))
    previous = _index(plugin)
    reusable = bool(previous and previous.get("ready"))
    entries = {}
    page_counts = {}
    if reusable:
        for identity, entry in previous["items"].items():
            if isinstance(records.get(identity), dict):
                entries[identity] = list(entry)
                page_counts[entry[1]] = page_counts.get(entry[1], 0) + 1
    affected = {previous["items"][identity][1] for identity in changed
                if reusable and identity in previous["items"]}
    last_page = max(page_counts, default=0)
    for identity, record in records.items():
        if not isinstance(record, dict):
            continue
        if identity not in entries:
            if page_counts.get(last_page, 0) >= PAGE_SIZE:
                last_page += 1
            entries[identity] = [record.get("time", ""), last_page]
            page_counts[last_page] = page_counts.get(last_page, 0) + 1
            affected.add(last_page)
        elif identity in changed:
            entries[identity][0] = record.get("time", "")
    # Stable insertion order preserves equal-time ordering from the canonical dictionary.
    entries = {identity: entries[identity] for identity in records if identity in entries}
    canonical_fingerprint = hashlib.sha256(json.dumps(records, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    revision = uuid4().hex
    pages = dict(previous["pages"]) if reusable else {}
    _write(plugin, REVISION_KEY, {"revision": revision, "ready": False})
    _write(plugin, INDEX_KEY, {"schema_version": 1, "ready": False, "revision": revision, "canonical_fingerprint": canonical_fingerprint,
                               "items": entries, "pages": pages})
    if canonical:
        _write(plugin, RENAME_RECORDS_KEY, records)
    contents = {page: {} for page in affected}
    for identity, entry in entries.items():
        if entry[1] in contents:
            contents[entry[1]][identity] = records[identity]
    for page, items in contents.items():
        if not items:
            continue
        token = uuid4().hex
        _write(plugin, PAGE_PREFIX + str(page), {"revision": token, "items": items})
        pages[str(page)] = token
    referenced = {str(entry[1]) for entry in entries.values()}
    pages = {page: token for page, token in pages.items() if page in referenced}
    _write(plugin, INDEX_KEY, {"schema_version": 1, "ready": True, "revision": revision,
                               "canonical_fingerprint": canonical_fingerprint, "items": entries, "pages": pages})
    current_records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    current_fingerprint = hashlib.sha256(json.dumps(current_records, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if current_fingerprint != canonical_fingerprint:
        _write(plugin, REVISION_KEY, {"revision": revision, "ready": False})
        raise RuntimeError("重命名历史已由其他写入器更新，未发布旧分页")
    _write(plugin, REVISION_KEY, {"revision": revision, "ready": True})
    remove = getattr(plugin, "del_data", None)
    if callable(remove) and previous:
        for page in previous["pages"].keys() - referenced:
            try:
                remove(PAGE_PREFIX + page)
            except (OSError, ValueError, TypeError, RuntimeError, SQLAlchemyError) as error:
                logger.warning(f"历史分页旧副本清理未确认（{type(error).__name__}）")


def save_records(plugin, records, changed):
    """先撤销索引准入，再写真源和受影响页；中断后读者回退到真源。"""
    if not isinstance(records, dict):
        raise TypeError("重命名历史格式错误")
    _publish(plugin, records, set(changed), canonical=True)


def ensure_index(plugin):
    """启动时一次性构建老历史的分页副本，不修改原记录或总览缓存。"""
    current = _index(plugin)
    records = plugin.get_data(RENAME_RECORDS_KEY) or {}
    if not isinstance(records, dict):
        raise TypeError("重命名历史格式错误")
    fingerprint = hashlib.sha256(json.dumps(records, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if (len(records) <= RENAME_HISTORY_MAX_ITEMS and current and current.get("ready")
            and current.get("canonical_fingerprint") == fingerprint):
        stamp = plugin.get_data(REVISION_KEY)
        if not isinstance(stamp, dict) or not stamp.get("ready") or stamp.get("revision") != current["revision"]:
            _write(plugin, REVISION_KEY, {"revision": current["revision"], "ready": True})
        return
    retained = _retain_latest_records(records)
    _publish(plugin, retained, set(records), canonical=len(retained) != len(records))


def page(plugin, number, size, *, retry_state=None):
    """排序轻量索引，仅读当前页涉及的至多百条详情块。"""
    stamp = plugin.get_data(REVISION_KEY)
    index = _index(plugin)
    retry = (plugin.get_data(RENAME_RETRY_STATE_KEY) or {}) if retry_state is None else retry_state
    archived = {key for key, value in retry.items() if isinstance(value, dict) and value.get("archived")} if isinstance(retry, dict) else set()
    if (not index or not index.get("ready") or not isinstance(stamp, dict)
            or not stamp.get("ready") or stamp.get("revision") != index["revision"]):
        records = plugin.get_data(RENAME_RECORDS_KEY) or {}
        entries = {key: [value.get("time", ""), 0] for key, value in records.items()
                   if isinstance(value, dict) and key not in archived}
    else:
        records = None
        entries = {key: value for key, value in index["items"].items() if key not in archived}
    keys = sorted(entries, key=lambda key: entries[key][0], reverse=True)
    selected = keys[(number - 1) * size:number * size]
    loaded, items = {}, []
    for identity in selected:
        if records is not None:
            record = records[identity]
        else:
            page_id = str(entries[identity][1])
            if page_id not in loaded:
                payload = plugin.get_data(PAGE_PREFIX + page_id)
                if (not isinstance(payload, dict) or payload.get("revision") != index["pages"].get(page_id)
                        or not isinstance(payload.get("items"), dict)):
                    raise ValueError("重命名历史分页缺失或已变化，请刷新")
                loaded[page_id] = payload["items"]
            record = loaded[page_id].get(identity)
            if not isinstance(record, dict):
                raise ValueError("重命名历史记录缺失，请刷新")
        item = dict(record)
        item["hash"] = item.get("hash") or identity
        items.append(item)
    if records is None:
        current = plugin.get_data(REVISION_KEY)
        if not isinstance(current, dict) or not current.get("ready") or current.get("revision") != stamp["revision"]:
            raise ValueError("重命名历史已变化，请刷新")
    total = len(keys)
    return {"total": total, "page": number, "page_size": size,
            "total_pages": max(1, -(-total // size)), "items": items}
