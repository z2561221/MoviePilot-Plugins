import hashlib
import json
import time
from typing import Optional, Tuple

from app.sdk.logging import logger

from .adapter.moviepilot import request_get_res, request_post_res


class IyuuHelper(object):
    """
    适配新版本IYUU开发版
    """
    _version = "8.2.0"
    _api_base = "https://2025.iyuu.cn"
    _sites = None
    _token = None
    _sid_sha1 = None

    def __init__(self, token: str):
        """初始化当前实例的认证来源和站点缓存。"""
        self._token = token
        self._sites = {}
        self._sid_sha1 = None
        self.retry_after = 0
        self._cooldown_until = 0
        if self._token:
            self.init_config()

    def init_config(self):
        """保留 IYUU 初始化扩展点，当前版本无需额外加载配置。"""

    def ensure_ready(self) -> Tuple[bool, str]:
        """
        确认 IYUU Token、站点列表和站点绑定摘要可用于辅种查询。
        """
        if not self._token:
            return False, "未配置 IYUU Token"
        if not self._sites:
            self._sites = self.__get_sites()
        if not self._sites:
            return False, "未获取到 IYUU 支持站点列表"
        if not self._sid_sha1:
            self._sid_sha1 = self.__report_existing()
        if not self._sid_sha1:
            return False, "IYUU 站点汇报失败或未绑定推荐站点"
        return True, ""

    def __request_iyuu(self, url: str, method: str = "get", params: dict = None) -> Tuple[Optional[dict], str]:
        """
        向IYUUApi发送请求
        """
        if self._cooldown_until > time.time():
            self.retry_after = max(1, int(self._cooldown_until - time.time()))
            return None, "IYUU 请求限流，等待冷却"
        if method == "post":
            ret = request_post_res(
                f'{self._api_base + url}',
                json=params,
                accept_type="application/json",
                headers={'token': self._token}
            )
        else:
            ret = request_get_res(
                f'{self._api_base + url}',
                params=params,
                accept_type="application/json",
                headers={'token': self._token}
            )
        if ret is not None and ret.status_code == 429:
            from .utils.http import retry_after_seconds

            self.retry_after = retry_after_seconds(ret.headers)
            self._cooldown_until = time.time() + self.retry_after
            return None, "IYUU 请求限流，等待冷却"
        if ret is not None and ret.status_code >= 400:
            return None, f"请求IYUU失败，HTTP {ret.status_code}"
        if ret is not None:
            try:
                result = ret.json()
            except ValueError:
                return None, "IYUU 响应格式无效"
            if not isinstance(result, dict):
                return None, "IYUU 响应格式无效"
            if result.get('code') == 0:
                data = result.get('data')
                if not isinstance(data, dict):
                    return None, "IYUU 响应 data 格式无效"
                return data, ""
            else:
                return None, f'请求IYUU失败，状态码：{result.get("code")}，返回信息：{result.get("msg")}'
        else:
            return None, "请求IYUU失败，未获取到返回信息"

    def get_torrent_url(self, sid: str) -> Tuple[Optional[str], Optional[str]]:
        """根据 IYUU 站点 id 返回站点基础地址和下载页规则。"""
        site = self.get_site_info(sid)
        return site.get('base_url'), site.get('download_page')

    def get_site_info(self, sid) -> dict:
        """Read one site from the same catalog snapshot as the query."""
        if not sid:
            return {}
        if not self._sites:
            self._sites = self.__get_sites()
        return self._sites.get(str(sid)) or self._sites.get(sid) or {}

    def refresh_sites(self) -> None:
        """Refresh once per run and retain the last working catalog on failure."""
        current = self.__get_sites()
        if current and current != self._sites:
            self._sites = current
            self._sid_sha1 = None

    def __get_sites(self) -> dict:
        """
        返回支持辅种的全部站点
        :return: 站点列表、错误信息
        """
        result, _ = self.__request_iyuu(url='/reseed/sites/index')
        sites = result.get("sites") if isinstance(result, dict) else None
        if isinstance(sites, list) and sites and all(isinstance(site, dict) and site.get("id") for site in sites):
            return {str(site["id"]): site for site in sites}
        logger.warning("IYUU 获取站点目录失败，保留上次成功目录")
        return {}

    def __report_existing(self) -> Optional[str]:
        """
        汇报辅种的站点
        :return:
        """
        if not self._sites:
            self._sites = self.__get_sites()
        sid_list = [site.get("id", sid) for sid, site in self._sites.items()]
        if not sid_list:
            logger.warning("IYUU汇报站点失败：站点列表为空，跳过 sid_list 为空的请求")
            return None
        result, msg = self.__request_iyuu(url='/reseed/sites/reportExisting',
                                          method='post',
                                          params={'sid_list': sid_list})
        if result:
            return result.get('sid_sha1')
        logger.warning(f"IYUU汇报站点失败：{msg}")
        return None

    def __reseed_index(self, json_data: str, sha1: str) -> Tuple[Optional[dict], str]:
        """向 IYUU 查询指定 info_hash 列表的可辅种信息。"""
        result, message = self.__request_iyuu(url='/reseed/index/index', method='post', params={
            'hash': json_data,
            'sha1': sha1,
            'sid_sha1': self._sid_sha1,
            'timestamp': int(time.time()),
            'version': self._version
        })
        if isinstance(result, dict) and any(not isinstance(value, dict) for value in result.values()):
            return None, "IYUU 响应来源格式无效"
        return result, message

    def get_seed_info(self, info_hashs: list) -> Tuple[Optional[dict], str]:
        """
        返回info_hash对应的站点id、种子id
        :param info_hashs:
        :return:
        """
        if not info_hashs:
            return {}, ""
        ready, msg = self.ensure_ready()
        if not ready:
            return None, msg
        info_hashs.sort()
        json_data = json.dumps(info_hashs, separators=(',', ':'), ensure_ascii=False)
        sha1 = self.get_sha1(json_data)
        result, msg = self.__reseed_index(json_data, sha1)
        if msg and "站点哈希值 require" in msg:
            self._sid_sha1 = self.__report_existing()
            if not self._sid_sha1:
                return None, "IYUU 站点哈希刷新失败"
            result, msg = self.__reseed_index(json_data, sha1)
        return result, msg

    @staticmethod
    def get_sha1(json_str: str) -> str:
        """计算 IYUU 请求签名需要的 SHA1 摘要。"""
        return hashlib.sha1(json_str.encode('utf-8')).hexdigest()
