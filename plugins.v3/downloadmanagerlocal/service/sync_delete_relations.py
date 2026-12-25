"""同步删除的关系快照与文件身份核验。"""

from copy import deepcopy

from ..model.sync_delete import MAX_TARGETS, DeleteRejected, text


def relation_records(plugin) -> dict:
    """快照当前实例数据，丢弃无关 key；不读取其它插件的命名空间。"""
    raw = plugin.get_data() or []
    if isinstance(raw, dict):
        values = raw.items()
    else:
        values = [(getattr(row, "key", ""), getattr(row, "value", None)) for row in raw]
    result = {}
    for key, value in values:
        if not isinstance(key, str):
            continue
        if isinstance(value, dict) and value.get("to_download"):
            if value.get("auto_delete_retired"):
                continue
            result[key] = {field: value.get(field) for field in
                           ("to_download", "to_download_id", "delete_source", "delete_duplicate", "transfer_state")
                           if field in value}
        elif key.startswith("iyuu_source_") and isinstance(value, str):
            result[key] = value
        elif key.startswith("iyuu_") and isinstance(value, list) and all(
                isinstance(row, dict) and row.get("downloader") and "torrents" in row for row in value):
            result[key] = [{"downloader": row["downloader"], "torrents": deepcopy(row["torrents"])} for row in value]
    return result


def related_nodes(records: dict, initial: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """转种双向连接，辅种按已有母种记录展开；环与重复节点只处理一次。"""
    edges = {}
    for key, record in records.items():
        if not isinstance(record, dict) or not record.get("to_download") or "-" not in key:
            continue
        source_name, source_hash = key.rsplit("-", 1)
        left = (source_name, source_hash)
        right = (text(record["to_download"]), text(record.get("to_download_id")))
        if not all(left + right):
            continue
        edges.setdefault(left, set()).add(right)
        edges.setdefault(right, set()).add(left)
    components = {}
    for root in edges:
        if root in components:
            continue
        frontier = [root]
        while frontier:
            candidate = frontier.pop()
            if candidate in components:
                continue
            components[candidate] = root
            frontier.extend(edges[candidate])
    pending, seen = list(initial), set()
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        if len(seen) >= MAX_TARGETS:
            raise DeleteRejected("关联种子超过上限")
        seen.add(node)
        pending.extend(edges.get(node, ()))
        parent_hash = records.get("iyuu_source_" + node[1])
        if isinstance(parent_hash, str) and parent_hash:
            parents = {candidate for candidate in set(edges) | initial if candidate[1] == parent_hash}
            if len({components.get(parent, parent) for parent in parents}) > 1:
                raise DeleteRejected("辅种母种存在多个下载器归属，不能猜测")
            pending.extend(parents)
        history = records.get("iyuu_" + node[1]) or []
        if not isinstance(history, list):
            raise DeleteRejected("辅种历史格式异常")
        for row in history:
            if not isinstance(row, dict) or not row.get("downloader"):
                raise DeleteRejected("辅种历史缺少下载器")
            hashes = row.get("torrents") or []
            if isinstance(hashes, str):
                hashes = [hashes]
            pending.extend((text(row["downloader"]), text(value)) for value in hashes if text(value))
    return seen


def snapshot_file(adapter, storage, path, root):
    """保存精确文件身份或已核验不存在状态。"""
    item = adapter.lookup(storage, path, root)
    if item is None:
        return {"storage": storage, "path": path, "root": root, "identity": None,
                "type": "file", "status": "absent"}
    if item["type"] != "file":
        raise DeleteRejected("文件记录实际指向目录，不能按文件处理")
    return dict(item, root=root, status="pending")
