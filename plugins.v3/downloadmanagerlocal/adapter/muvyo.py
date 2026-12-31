"""Muvyo 4.4.24 的同步删除接口。只向已配置的服务器发送认证头。"""

import hashlib
import json
from datetime import datetime
from pathlib import PurePosixPath
from time import time
from urllib.parse import urlsplit

from app.schemas.types import SystemConfigKey
from app.sdk.network import RequestUtils

from ..model.sync_delete import DeleteRejected, DeleteRetryable, path_text, text, within
from ..utils.sensitive import sanitize_error

READ_TIMEOUT = 8
FILE_INFO_TIMEOUT = 20
WRITE_TIMEOUT = 60


class MuvyoWriteUncertain(DeleteRetryable):
    """写入结果未知时保留已执行检查点，禁止自动重放写入。"""


def connection(plugin, config):
    """按字段复用 MP 媒体服务器，多个候选须由地址唯一定位。"""
    host = text(config.get("sync_delete_mv_host")).rstrip("/")
    key = text(config.get("sync_delete_mv_api_key"))
    if not host or not key:
        servers = plugin.systemconfig.get(SystemConfigKey.MediaServers) or []
        candidates = [row.get("config") or row for row in servers
                      if isinstance(row, dict) and row.get("type") == "mediavault"]
        if len(candidates) > 1 and host:
            candidates = [row for row in candidates if text(row.get("host")).rstrip("/") == host]
        if len(candidates) != 1:
            raise DeleteRejected("无法唯一确定 MV 媒体服务器，请填写地址与密钥")
        host = host or text(candidates[0].get("host")).rstrip("/")
        key = key or text(candidates[0].get("apikey"))
    try:
        url = urlsplit(host)
        if (url.scheme in {"https", "http"} and url.hostname and url.username is None
                and not url.query and not url.fragment and key and not any(c.isspace() for c in host + key)):
            return host, key
    except ValueError:
        pass
    raise DeleteRejected("MV 地址或密钥配置无效")


def _identity(host, key):
    """任务只保存连接摘要，自动复用的服务器改变后拒绝旧任务。"""
    return hashlib.sha256(json.dumps([host, key]).encode()).hexdigest()


def _record_id(value):
    """只接受 MV 返回的正整数主键。"""
    if type(value) is not int or value <= 0:
        raise DeleteRejected("MV 记录 ID 无效")
    return value


def _object(value):
    """MV 的目标和原事件可能是内嵌 JSON 字符串。"""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise DeleteRetryable("MV 删除回执格式无效") from None
    if not isinstance(value, dict):
        raise DeleteRetryable("MV 删除回执目标无效")
    return value


def _receipt(row):
    """只保留必要身份，不传递原始报文、取件码和播放地址。"""
    target = _object(row.get("delete_target") or {})
    folder = target.get("type") == "folder"
    item = {}
    if row["event_type"] == "deep.delete":
        item = _object(_object(row.get("raw_data") or {}).get("Item") or {})
    item_id = text(row.get("item_id"))
    if item.get("Id") and text(item["Id"]) != item_id:
        raise DeleteRejected("MV 原始条目与回执 ID 冲突")
    return {
        "event_type": row["event_type"], "status": row.get("delete_status"),
        "item_id": item_id, "series_id": text(item.get("SeriesId")), "season_id": text(item.get("SeasonId")),
        "kind": text(row.get("item_type") or item.get("Type")).lower(), "path": row["item_path"],
        "folder": folder, "cloud": target.get("cloud_file"),
        "strm": target.get("item_path" if folder else "strm_path"),
        "file_id": text(target.get("cloud_file_id" if folder else "file_id")),
        "storage": target.get("storage_slug"), "type": target.get("storage_type"),
    }


class Muvyo:
    """不缓存账号配置、播放地址、原始报文或错误正文。"""

    def __init__(self, plugin, config, deadline):
        """为一次快照或核验轮次绑定连接和剩余时间。"""
        self.plugin = plugin
        self.config = config
        self.deadline = deadline
        self.host, key = connection(plugin, config)
        self.identity = _identity(self.host, key)
        self.http = RequestUtils(headers={"X-API-Key": key, "Authorization": f"Bearer {key}"}, verify=True)

    def check(self):
        """在写入前复验当前连接，避免跨账号重放。"""
        if self.identity != _identity(*connection(self.plugin, self.config)):
            raise DeleteRejected("MV 连接已变化，请人工核对")

    def _request(self, method, endpoint, **kwargs):
        """只返回成功的结构化结果，异常仅保留类型，禁止重定向转发认证头。"""
        remaining = self.deadline - time()
        if remaining <= 0:
            raise DeleteRejected("MV 等待超时，请人工核对")
        write = method == "DELETE" or endpoint == "files/115/delete"
        read_timeout = FILE_INFO_TIMEOUT if endpoint == "files/115/info" else READ_TIMEOUT
        try:
            response = self.http.request(method, f"{self.host}/api/v1/{endpoint}",
                                         timeout=min(WRITE_TIMEOUT if write else read_timeout, remaining),
                                         allow_redirects=False,
                                         raise_exception=True, **kwargs)
            if response is None or response.status_code != 200:
                raise DeleteRetryable("MV 接口请求未成功")
            result = response.json()
        except DeleteRetryable:
            raise
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            # RequestUtils 的 ReadTimeout、连接中断和原生 TimeoutError 都属于 OSError。
            if write and isinstance(error, OSError):
                raise MuvyoWriteUncertain("MV 删除请求网络异常，结果待确认") from None
            raise DeleteRetryable(f"MV 请求异常：{sanitize_error(type(error).__name__)}") from None
        if not isinstance(result, dict) or result.get("success") is not True:
            raise DeleteRetryable("MV 未确认请求成功")
        if write:
            # 写入只接受明确成功，最终结果还须独立回读。
            return {}
        data = result.get("data")
        if not isinstance(data, dict):
            raise DeleteRetryable("MV 返回数据不完整")
        return data

    def health(self):
        """仅查询健康状态。"""
        return self._request("GET", "system/health").get("status")

    def _rows(self, endpoint, **params):
        """拒绝截断、重复和总数漂移，空结果须有完整分页证据。"""
        seen = set()
        total = None
        for page in range(1, 51):
            data = self._request("GET", endpoint, params=dict(params, page=page, page_size=100))
            rows = data.get("items")
            if total is None:
                total = data.get("total")
            if (not isinstance(rows, list) or type(total) is not int or data.get("total") != total
                    or data.get("page") != page or len(seen) + len(rows) > total):
                raise DeleteRetryable("MV 记录分页异常")
            for row in rows:
                if not isinstance(row, dict) or _record_id(row.get("id")) in seen:
                    raise DeleteRetryable("MV 记录分页不稳定")
                seen.add(row["id"])
                yield row
            if len(seen) == total:
                return
            if not rows:
                break
        raise DeleteRetryable("MV 记录未读取完整")

    def matching(self, cloud, strm, *, monitor=False, directory=False):
        """两条路径分别检索后取并集，不能漏掉只复用其中一个路径的新版。"""
        endpoint = "monitor/events" if monitor else "strm/records"
        field = "dest_path" if monitor else "source_path"
        found = {}
        for path in (cloud, strm):
            for row in self._rows(endpoint, keyword=path):
                pair = (row.get(field), row.get("strm_path"))
                descendant = directory and any(value and within(value, root)
                                               for value, root in zip(pair, (cloud, strm)))
                if not descendant and cloud not in pair and strm not in pair:
                    continue
                if row["id"] in found and row != found[row["id"]]:
                    raise DeleteRetryable("MV 记录在核验期间发生变化")
                found[row["id"]] = row
        return list(found.values())

    def cloud_status(self, path):
        """按完整路径检查实际 STRM 文件及其归属记录。"""
        data = self._request("POST", "strm/records/cloud-status", json={"paths": [path]})
        rows = data.get("strm_details")
        if (not isinstance(rows, list) or len(rows) != 1 or rows[0].get("strm_path") != path
                or not isinstance(rows[0].get("records"), list)):
            raise DeleteRetryable("MV 未返回准确的 STRM 状态")
        return rows[0]

    def _info(self, storage, path):
        """只有明确的 info=null 能证明路径消失。"""
        data = self._request("GET", "files/115/info", params={"storage": storage, "path": path})
        if "info" not in data:
            raise DeleteRetryable("MV 未返回 115 文件状态")
        return data["info"]

    def file(self, storage, path):
        """按路径取 info，文件 ID 与取件码由上层绑定。"""
        info = self._info(storage, path)
        if info is None:
            return None
        if (not isinstance(info, dict) or info.get("path") != path or not storage
                or info.get("storage_slug") != storage or info.get("storage_type") != "115"
                or info.get("is_dir") is not False or not text(info.get("file_id")).isdecimal()
                or not int(info["file_id"]) or not info.get("pick_code")):
            raise DeleteRejected("MV 115 文件身份不明确")
        return info

    def directory(self, storage, path):
        """按完整路径确认目录仍在或已消失，不把目录误当作文件。"""
        info = self._info(storage, path)
        if info is None:
            return None
        if (not isinstance(info, dict) or info.get("path") != path
                or info.get("storage_slug") != storage or info.get("storage_type") != "115"
                or info.get("is_dir") is not True):
            raise DeleteRejected("MV 目录身份不明确")
        return info

    def verify_id_absent(self, old):
        """按原目录逐页核对回执 ID，避免把改名当删除。空目录被清理时核对上级目录。"""
        storage = old["storage"]
        missing = PurePosixPath(old["cloud"])
        for parent in missing.parents:
            if str(parent) == "/":
                break
            if self.directory(storage, str(parent)) is not None:
                break
            missing = parent
        old_ids = {old["file_id"], *old.get("child_ids", ())}
        seen = set()
        total = None
        for _ in range(50):
            params = {"storage": storage, "path": str(parent), "limit": 100, "offset": len(seen), "auto_save": "false"}
            page = self._request("GET", "files/cloud/browse", params=params)
            if total is None:
                total = page.get("total")
            rows = page.get("data")
            if (page.get("current_path") != str(parent) or page.get("storage") != storage
                    or page.get("storage_type") != "115" or page.get("offset") != len(seen)
                    or type(total) is not int or total != page.get("total") or not isinstance(rows, list)):
                raise DeleteRetryable("MV 目录分页异常")
            for row in rows:
                file_id = text(row.get("file_id"))
                if (not file_id.isdecimal() or not int(file_id) or file_id in seen
                        or row.get("storage_slug") != storage or row.get("storage_type") != "115"
                        or PurePosixPath(path_text(row.get("path"))).parent != parent):
                    raise DeleteRetryable("MV 目录文件身份不稳定")
                if file_id in old_ids or row["path"] == str(missing):
                    raise DeleteRejected("MV 目录仍有旧 115 文件 ID 或同路径资源")
                seen.add(file_id)
            if len(seen) == total:
                return
            if not rows or len(seen) > total:
                break
        raise DeleteRetryable("MV 目录分页未读取完整")

    def receipts(self, paths, since):
        """目录内未关联的回执也交由上层检查。"""
        folders = [path for path in paths if not path.lower().endswith(".strm")]
        result = []
        for kind in ("deep.delete", "media_del"):
            for row in self._rows("webhook/events", event_type=kind):
                path = row.get("item_path")
                if row.get("event_type") != kind or not path:
                    continue
                if path not in paths and not any(within(path, root, strict=True) for root in folders):
                    continue
                try:
                    stamp = datetime.fromisoformat(row["created_at"]).timestamp()
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise DeleteRetryable("MV 删除回执时间无效") from None
                if since <= stamp <= time() + 5:
                    result.append(_receipt(row))
        return result

    @staticmethod
    def _items(old):
        """预览与删除严格复用同一个文件和同一个账号。"""
        return {"storage": old["storage"], "items": [{"id": old["file_id"], "path": old["cloud"]}]}

    def preview(self, old):
        """匹配记录 ID、双路径与账号，拒绝未验证的附带项。"""
        data = self._request("POST", "files/115/delete/strm-preview", json=self._items(old))
        affected = data.get("affected")
        if (data.get("strm_count") != 1 or data.get("unverified_count") != 0
                or data.get("unresolved_count") != 0 or not isinstance(affected, list) or len(affected) != 1
                or affected[0].get("id") != old["record_id"] or affected[0].get("storage_slug") != old["storage"]
                or affected[0].get("source_path") != old["cloud"] or affected[0].get("strm_path") != old["strm"]):
            raise DeleteRejected("MV 预览未唯一命中原 STRM，需人工核对")

    def delete(self, old, new):
        """最后一层保护独立判断同路径，禁止对共享路径执行任何实体删除。"""
        shared = any(path_text(old[k]) == path_text(new[k]) for k in ("cloud", "strm"))
        event_id = old.get("event_id")
        if not shared and old["file_id"] == new["file_id"]:
            raise DeleteRejected("禁止清理新版 115 文件")
        if event_id:
            if event_id == new.get("event_id"):
                raise DeleteRejected("不能删除新版监控事件")
            self._request("DELETE", f"monitor/events/{_record_id(event_id)}",
                          params={"cascade": "false" if shared else "true"})
        elif not shared:
            body = dict(self._items(old), file_ids=[old["file_id"]], delete_strm=True)
            self._request("POST", "files/115/delete", json=body)
        else:
            raise DeleteRejected("禁止清理共享文件或路径")
