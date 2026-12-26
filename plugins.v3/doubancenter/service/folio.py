"""
DoubanCenter - 豆瓣档案模块
"""
import re
import sys
import time
from collections.abc import Mapping
from typing import Any, Optional
from urllib.parse import urlparse

from app.schemas.types import MediaSource, MediaType
from app.sdk.logging import logger
from app.sdk.media import MetaInfo

from .. import utils
from ..adapter import folio_library, folio_media
from ..adapter import host_media as _host_media
from ..adapter.host_media import MediaServerHelper, MediaServerIdentityHelper
from ..model import folio_record
from ..model.identity import (
    convert_identity,
    identity_from_media,
    legacy_identity,
    recognize_media,
)
from ..storage import records as storage
from . import folio_account as _folio_account_compat
from . import (
    folio_playback,
    folio_retry,
    folio_subject,
    folio_sync,
    folio_watch,
    lifecycle,
)
from . import wish_sync as _wish_sync_compat

MediaChain = _host_media.MediaChain
MediaServerChain = _host_media.MediaServerChain

# 显式保留拆分前的公开导出及历史依赖替换点。
__all__ = [
    'FOLIO_SERIES_CACHE_KEY', 'FOLIO_SERIES_CACHE_LIMIT', 'FOLIO_SERIES_CACHE_SECONDS', 'FOLIO_SERIES_MISS_CACHE_SECONDS', 'Any', 'Mapping',
    'MediaChain', 'MediaServerChain', 'MediaServerHelper', 'MediaServerIdentityHelper', 'MediaSource', 'MediaType',
    'MetaInfo', 'Optional', 'check_cookie_periodically', 'convert_identity', 'folio_library', 'folio_media',
    'folio_record', 'folio_retry', 'folio_watch', 'identity_from_media', 'legacy_identity', 'lifecycle',
    'logger', 'process_wish_queue', 're', 'recognize_media', 'repair_folio_history', 'run_wish_scheduled',
    'run_wish_sync', 'storage', 'sync_log_handler', 'time', 'urlparse', 'utils',
]

# 旧符号是领域实现的直接别名，不承载额外流程。
_create_douban_api = _folio_account_compat._create_douban_api
_send_failure_notification = _folio_account_compat._send_failure_notification
_send_folio_notification = _folio_account_compat._send_folio_notification
_send_wish_notification = _folio_account_compat._send_wish_notification
check_cookie_periodically = _folio_account_compat.check_cookie_periodically
process_wish_queue = _wish_sync_compat.process_wish_queue
run_wish_scheduled = _wish_sync_compat.run_wish_scheduled
run_wish_sync = _wish_sync_compat.run_wish_sync


# 旧业务入口保持可调用；生产想看调度直接使用wish_sync。

FOLIO_SERIES_CACHE_KEY = "_folio_series_cache"
FOLIO_SERIES_CACHE_LIMIT = 256
FOLIO_SERIES_CACHE_SECONDS = 300
FOLIO_SERIES_MISS_CACHE_SECONDS = 60

_PROVIDER_KEYS = {
    MediaSource.TMDB: ("Tmdb", "TMDB", "tmdb", "tmdb_id"),
    MediaSource.Douban: ("Douban", "douban", "douban_id"),
    MediaSource.Bangumi: ("Bangumi", "bangumi", "bangumi_id"),
    MediaSource.IMDb: ("Imdb", "IMDb", "imdb", "imdb_id"),
    MediaSource.TVDB: ("Tvdb", "TVDB", "tvdb", "tvdb_id"),
}

# 这三条历史记录的豆瓣 ID 已由人工核对到 TMDB，作为跨源转换暂时不可用时的
# 精确兜底。按豆瓣 ID 命中，不按裸标题猜测，避免「凡人修仙传」误命中真人版。
_FOLIO_TMDB_POSTER_FALLBACKS = {
    "30513783": {
        "tmdb_id": "94664",
        "poster_path": "https://image.tmdb.org/t/p/original/u7LWdKmEdEr6Ui3GZMsFGlKZQBd.jpg",
    },
    "37441858": {
        "tmdb_id": "296286",
        "poster_path": "https://image.tmdb.org/t/p/original/1ZkivwzRnJOTMyZvyE88EvjK4ML.jpg",
    },
    "34925294": {
        "tmdb_id": "106449",
        "poster_path": "https://image.tmdb.org/t/p/original/u1VRjvvCIVwb1MUhoxSAUimhoKZ.jpg",
    },
}


def sync_log_handler(self, event_info, played: bool = False):
    """处理播放事件并同步豆瓣时间线。"""
    play_start = {"playback.start", "media.play", "PlaybackStart"}
    processed = storage.read_folio_data(self)
    self._wait_process = storage.read_folio_wait(self)
    if (event_info.event in play_start and event_info.user_name in self._folio_user.split(',')) or played:
        if played:
            logger.info(f"标记播放完成 {event_info.item_name}")
        media_type = getattr(event_info, "media_type", "")
        if getattr(self, "_folio_exclude_live_tv", True) and utils.is_live_tv_media_type(media_type):
            logger.info(f"电视直播源 {event_info.item_name}（{media_type}）已排除，不同步豆瓣时间")
            return
        ret = utils.exclude_keyword(path=event_info.item_path, keywords=self._folio_exclude)
        if not ret.get("ret", False):
            logger.info(ret.get("message", ""))
            return
        if event_info.item_type == "TV":
            _process_tv_show(self, event_info, processed, played=played)
        elif event_info.item_type == "MOV":
            _process_movie(self, event_info, processed, played=played)


def _event_payload_item(event_info) -> Mapping:
    '读取播放事件中的原始媒体服务器 Item。'
    return folio_playback._event_payload_item(event_info, _api=sys.modules[__name__])


def _provider_identity(provider_ids: Any, source: MediaSource):
    '从原始 ProviderIds 中提取指定来源，绕开宿主单身份优先级。'
    return folio_playback._provider_identity(provider_ids, source, _api=sys.modules[__name__])


def _provider_id_from_item(item: Mapping, source: MediaSource):
    '兼容媒体服务器把父级来源 ID平铺在 Item 中的字段。'
    return folio_playback._provider_id_from_item(item, source, _api=sys.modules[__name__])


def _event_media_identity(event_info):
    '按原始 Douban、TMDB 和稳定来源顺序提取播放事件身份。'
    return folio_playback._event_media_identity(event_info, _api=sys.modules[__name__])


def _series_payload_item(event_info) -> Mapping:
    '读取 Webhook 中可能携带的父级 Series 对象。'
    return folio_playback._series_payload_item(event_info, _api=sys.modules[__name__])


def _server_names_for_event(event_info) -> list[str]:
    '返回查询父级 Series 时可尝试的媒体服务器名称。'
    return folio_playback._server_names_for_event(event_info, _api=sys.modules[__name__])


@lifecycle.scoped
def _series_context(plugin, event_info) -> dict:
    '取得父级 Series 的标题、首播年份和媒体身份。'
    return folio_playback._series_context(plugin, event_info, _api=sys.modules[__name__])


def _process_tv_show(self, event_info, processed: dict, played: bool = False):
    '按播放事件核验剧集季并推进观影状态。'
    return folio_playback._process_tv_show(self, event_info, processed, played, _api=sys.modules[__name__])


def _process_movie(self, event_info, processed: dict, played: bool = False):
    '识别电影播放身份并同步看过状态。'
    return folio_playback._process_movie(self, event_info, processed, played, _api=sys.modules[__name__])


def _playback_origin(mediainfo, media_type: str, season=None) -> dict:
    '保存播放器实际使用的媒体身份、季号和剧集组。'
    return folio_playback._playback_origin(mediainfo, media_type, season, _api=sys.modules[__name__])


def _recognize_media(
    meta,
    media_source=None,
    media_id=None,
    tmdb_id: Optional[int] = None,
):
    '通过 V3 媒体身份对识别豆瓣时间条目。'
    return folio_subject._recognize_media(meta, media_source, media_id, tmdb_id, _api=sys.modules[__name__])


def _recognized_media_matches_meta(mediainfo, meta) -> bool:
    '校验识别结果的类型、标题和父级年份。'
    return folio_subject._recognized_media_matches_meta(mediainfo, meta, _api=sys.modules[__name__])


def _recognize_title_media(meta):
    '按标题、年份和类型筛选媒体候选，歧义时拒绝盲选。'
    return folio_subject._recognize_title_media(meta, _api=sys.modules[__name__])


def _normalize_subject_title(value: str) -> str:
    '清理年份、季号和标点，生成豆瓣条目标题比较键。'
    return folio_subject._normalize_subject_title(value, _api=sys.modules[__name__])


def _subject_title_matches(query: str, candidate: str) -> bool:
    '判断豆瓣搜索候选是否与目标主标题精确对应。'
    return folio_subject._subject_title_matches(query, candidate, _api=sys.modules[__name__])


def _media_type_for_douban(media_type: str) -> MediaType:
    '把媒体服务器类型转换为 V3 豆瓣链媒体类型。'
    return folio_subject._media_type_for_douban(media_type, _api=sys.modules[__name__])


def _media_season(title: str, mediainfo=None) -> Optional[int]:
    '提取跨源转换需要的剧集季号。'
    return folio_subject._media_season(title, mediainfo, _api=sys.modules[__name__])


def _value_from_mapping(value, *keys):
    '从字典或对象读取第一个非空字段。'
    return folio_subject._value_from_mapping(value, *keys, _api=sys.modules[__name__])


def _poster_from_douban(value) -> str:
    '从豆瓣转换结果或媒体对象中提取海报地址。'
    return folio_subject._poster_from_douban(value, _api=sys.modules[__name__])


def _is_douban_poster_url(value: str) -> bool:
    '识别旧档案中的豆瓣原图地址。'
    return folio_subject._is_douban_poster_url(value, _api=sys.modules[__name__])


def _poster_from_tmdb_media(value) -> str:
    '仅从明确拥有 TMDB 身份的媒体对象提取海报。'
    return folio_subject._poster_from_tmdb_media(value, _api=sys.modules[__name__])


def _canonical_douban_id_from_poster(poster: str, current_id: str = "") -> str:
    '只修复已核实的真人版错配，不从共用海报推断任意分季身份。'
    return folio_subject._canonical_douban_id_from_poster(poster, current_id, _api=sys.modules[__name__])


def _douban_match_from_identity(title: str, media_type: str, mediainfo=None):
    '用已确认的媒体身份转换豆瓣条目，不成功时不退化为标题搜索。'
    return folio_subject._douban_match_from_identity(title, media_type, mediainfo, _api=sys.modules[__name__])


def _load_douban_media(subject_id: str, title: str, media_type: str):
    '按豆瓣 subject ID 回读媒体详情，用于补齐正式名称和海报。'
    return folio_subject._load_douban_media(subject_id, title, media_type, _api=sys.modules[__name__])


def _load_tmdb_media(tmdb_id: str, title: str, media_type: str, year: str = ""):
    '按 TMDB ID 回读媒体详情，用于取得官方 TMDB 海报。'
    return folio_subject._load_tmdb_media(tmdb_id, title, media_type, year, _api=sys.modules[__name__])


def _tmdb_poster_for_record(self, title: str, record: Mapping, detail=None) -> str:
    '把豆瓣时间记录转换为 TMDB 海报，失败时使用已核对的精确兜底。'
    return folio_subject._tmdb_poster_for_record(self, title, record, detail, _api=sys.modules[__name__])


def _resolve_douban_subject(self, title: str, media_type: str, mediainfo=None, api=None):
    '按身份转换、失败记录和严格标题搜索顺序解析豆瓣 subject。'
    return folio_subject._resolve_douban_subject(self, title, media_type, mediainfo, api, _api=sys.modules[__name__])


def _validated_playback_subject(title, mediainfo, origin, previous, waiting):
    '已核验的季身份可复用，否则先执行严格分季匹配。'
    return folio_sync._validated_playback_subject(title, mediainfo, origin, previous, waiting, _api=sys.modules[__name__])


def _save_waiting_playback(self, key, title, status, media_type, origin, verified, poster=""):
    '按播放身份保留待重试项，不让后来的在看事件覆盖看过状态。'
    return folio_sync._save_waiting_playback(self, key, title, status, media_type, origin, verified, poster, _api=sys.modules[__name__])


def _sync_to_douban(
    self, title: str, status: str, mediaType: str, processed: dict, mediainfo=None, *, origin=None,
) -> bool:
    '按播放身份核验并同步，未确认的剧集季禁止写入豆瓣。'
    return folio_sync._sync_to_douban(self, title, status, mediaType, processed, mediainfo, origin=origin, _api=sys.modules[__name__])


def repair_folio_history(self) -> int:
    """修复豆瓣时间线中可确认的标题、身份和海报缺失。"""
    data = storage.read_folio_data(self)
    if not isinstance(data, dict):
        return 0
    changed = 0
    for title, record in data.items():
        if not isinstance(record, dict):
            continue
        media_type = str(record.get("type") or "TV")
        source, media_id = identity_from_media(record)
        if source != MediaSource.Douban or not media_id:
            continue

        subject_name = str(record.get("subject_name") or title)
        poster = str(record.get("poster_path") or "")
        detail = None
        if not poster or (_is_douban_poster_url(poster) and record.get("identity_status") != "verified"):
            poster = _tmdb_poster_for_record(self, title, record)
            if not poster:
                detail = _load_douban_media(str(media_id), subject_name, media_type)
                subject_name = _value_from_mapping(detail, "title", "name") or subject_name
                poster = _tmdb_poster_for_record(self, title, record, detail=detail)

        # 共用整剧海报不是分季身份凭据；只保留已核实的历史错配修正。
        canonical_douban_id = (
            _canonical_douban_id_from_poster(poster, str(media_id))
            if record.get("identity_status") != "verified" else ""
        )
        if canonical_douban_id:
            media_id = canonical_douban_id

        updates = {
            "subject_id": str(media_id),
            "subject_name": subject_name,
            "media_source": MediaSource.Douban.value,
            "media_id": str(media_id),
            "poster_path": poster,
        }
        record_changed = False
        for key, value in updates.items():
            if value and record.get(key) != value:
                record[key] = value
                record_changed = True
        if record_changed:
            changed += 1
    if changed:
        storage.save_folio_data(self, data)
        logger.info(f"豆瓣时间线历史数据修复完成，更新 {changed} 条记录")
    return changed
