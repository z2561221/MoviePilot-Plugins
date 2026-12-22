"""配置清洗工具"""

from copy import deepcopy
from decimal import Decimal, InvalidOperation

from ..model.auto_delete import Settings as AutoDeleteSettings
from ..model.auto_delete import config_values as auto_delete_values
from ..model.sync_delete import DEFAULTS as SYNC_DELETE_CONFIG_DEFAULTS
from ..model.upload_limit import MAX_UPLOAD_LIMIT_KIB
from .official_tag import DEFAULT_OFFICIAL_MAPPINGS


def normalize_bool(value, default: bool = False) -> bool:
    """解析配置布尔值，避免非空字符串 false/0/no 被 Python 当作 True。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"true", "1", "yes", "y", "on"}:
            return True
        if normalized in {"false", "0", "no", "n", "off", ""}:
            return False
    return default


SPEED_MONITOR_CONFIG_DEFAULTS = {
    "speed_monitor_enabled": False,
    "speed_monitor_downloaders": [],
    "speed_monitor_exclude_categories": "",
    "speed_monitor_mode": "auto",
    "speed_monitor_tolerance": 1.5,
    "speed_monitor_min_samples": 5,
    "speed_monitor_interval_seconds": 30,
    "speed_monitor_grace_minutes": 10,
    "speed_monitor_consecutive_abnormal_samples": 2,
    "speed_monitor_manual_speed_bps": {},
    "speed_monitor_floor_speed_bps": {},
    "speed_monitor_notify": True,
}

UPLOAD_LIMIT_CONFIG_DEFAULTS = {
    "upload_limit_enabled": False,
    "upload_limit_downloaders": [],
    "upload_limit_downloader_limits_kib": {},
    "upload_limit_site_rules": {},
    "upload_limit_grace_minutes": 30,
}

PLUGIN_CONFIG_DEFAULTS = {
    "enabled": False,
    "transfer_enabled": True,
    "notify": False,
    "onlyonce": False,
    "delay_minutes": 25,
    "transfer_fallback_enabled": True,
    "transfer_fallback_interval_minutes": 60,
    "nolabels": "",
    "includelabels": "",
    "includecategory": "",
    "frompath": "",
    "topath": "",
    "fromdownloader": "",
    "todownloader": "",
    "deletesource": False,
    "deleteduplicate": False,
    "fromtorrentpath": "",
    "nopaths": "",
    "transferemptylabel": False,
    "add_torrent_tags": "⏩转种",
    "remainoldcat": False,
    "remainoldtag": False,
    "rename_enabled": True,
    "rename_movie_format": "[ {{ title }}{% if year %} ({{ year }}){% endif %} ] - {{original_name}}",
    "rename_tv_format": "[ {{ title }}{% if year %} ({{ year }}){% endif %}{% if season_episode %} - {{season_episode}}{% endif %} ] - {{original_name}}",
    "rename_exclude_dirs": "",
    "tag_enabled": True,
    "tag_siteprefix": "🏠",
    "tag_official_enabled": False,
    "tag_official_prefix": "🏅",
    "tag_official_mappings": DEFAULT_OFFICIAL_MAPPINGS,
    "tag_tracker_mappings_str": "",
    "iyuu_enabled": False,
    "iyuu_notify": True,
    "iyuu_cron": "",
    "iyuu_onlyonce": False,
    "iyuu_token": "",
    "pieces_site_keys": "",
    "pieces_torrent_paths": "",
    "reseed_max_additions": 20,
    "iyuu_downloaders": [],
    "iyuu_auto_downloader": "",
    "iyuu_sites": [],
    "iyuu_nolabels": "",
    "iyuu_nopaths": "",
    "iyuu_size": 0,
    "iyuu_auto_category": False,
    "iyuu_labelsafterseed": "已整理,🌱铺种",
    "iyuu_categoryafterseed": "",
    "seed_autostart": True,
    "seed_skipverify": False,
    "seed_check_interval": 60,
    "seed_max_wait_minutes": 120,
    "iyuu_retry_failed": True,
    "iyuu_retry_hours": 24,
    "iyuu_second_retry_days": 3,
    "iyuu_permanent_retry_days": 7,
    "iyuu_fourth_retry_days": 30,
    "iyuu_clear_failures": False,
    "iyuu_clearcache": False,
    **SPEED_MONITOR_CONFIG_DEFAULTS,
    **UPLOAD_LIMIT_CONFIG_DEFAULTS,
    **SYNC_DELETE_CONFIG_DEFAULTS,
    **auto_delete_values(AutoDeleteSettings()),
}

SPEED_MONITOR_DELETE_FILE = True
SPEED_MONITOR_DELETE_WARNING = "删除种子及全部数据后不可恢复。"
SPEED_MONITOR_EXTERNAL_LINK_WARNING = "换种需要订阅助手增强版监听 MoviePilot 删除事件。"


def build_plugin_config_defaults() -> dict:
    """返回插件配置页使用的独立默认配置副本。"""
    return deepcopy(PLUGIN_CONFIG_DEFAULTS)


def safe_int(value, default, min_value=None, max_value=None):
    """安全整数转换，带范围限制"""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    if min_value is not None and v < min_value:
        return min_value
    if max_value is not None and v > max_value:
        return max_value
    return v


def safe_float(value, default, min_exclusive=None):
    """安全转换浮点数，并在不满足下界时回退默认值。"""
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return default
    if min_exclusive is not None and converted <= min_exclusive:
        return default
    return converted


def _positive_speed_mapping(value) -> dict[str, float]:
    """清洗按下载器保存的正数速度映射。"""
    if not isinstance(value, dict):
        return {}
    result = {}
    for downloader, speed in value.items():
        if not isinstance(downloader, str) or not downloader.strip():
            continue
        try:
            normalized_speed = float(speed)
        except (TypeError, ValueError):
            continue
        if normalized_speed > 0:
            result[downloader.strip()] = normalized_speed
    return result


def _positive_integer_mapping(value) -> dict[str, int]:
    """清洗按下载器保存的正整数 KiB/s 映射。"""
    if not isinstance(value, dict):
        return {}
    result = {}
    for downloader, speed in value.items():
        if not isinstance(downloader, str) or not downloader.strip():
            continue
        normalized_speed = _bounded_positive_integer(speed)
        if normalized_speed <= 0:
            continue
        result[downloader.strip()] = normalized_speed
    return result


def _bounded_positive_integer(value) -> int:
    """把速度额度限制在有限整数范围，避免浮点溢出被解释成不限速。"""
    try:
        if isinstance(value, bool):
            integer = int(value)
        elif isinstance(value, int):
            integer = value
        else:
            decimal = Decimal(str(value).strip())
            if decimal.is_nan() or decimal <= 0:
                return 0
            if decimal.is_infinite() or decimal >= MAX_UPLOAD_LIMIT_KIB:
                return MAX_UPLOAD_LIMIT_KIB
            integer = int(decimal)
    except (InvalidOperation, TypeError, ValueError):
        return 0
    return min(max(0, integer), MAX_UPLOAD_LIMIT_KIB)


def _category_keywords(value) -> list[str]:
    """清洗速度监控分类排除关键词，兼容中英文逗号和列表输入。"""
    raw_values = value if isinstance(value, (list, tuple, set)) else [value]
    result = []
    seen = set()
    for raw_value in raw_values:
        for part in str(raw_value or "").replace("，", ",").split(","):
            keyword = part.strip()
            folded = keyword.casefold()
            if keyword and folded not in seen:
                seen.add(folded)
                result.append(keyword)
    return result


def _normalize_upload_site_rules(value) -> dict[str, dict]:
    """清洗站点合计上传上限，零值表示不设置站点限速。"""
    if not isinstance(value, dict):
        return {}
    result = {}
    for site_name, raw_rule in value.items():
        clean_name = str(site_name or "").strip()
        if not clean_name or not isinstance(raw_rule, dict):
            continue
        limit_kib = _bounded_positive_integer(raw_rule.get("limit_kib") or 0)
        result[clean_name] = {
            "limit_kib": limit_kib,
        }
    return result


def normalize_pieces_site_keys(value) -> str:
    """保留以站点名称和 Passkey 行确定参与站点的配置文本。"""
    return value if isinstance(value, str) else ""


def normalize_speed_monitor_config(config: dict | None) -> dict:
    """按速度监控契约清洗配置并补齐默认值。"""
    source = config if isinstance(config, dict) else {}
    downloaders = []
    for downloader in source.get("speed_monitor_downloaders") or []:
        if (
            isinstance(downloader, str)
            and downloader.strip()
            and downloader.strip() not in downloaders
        ):
            downloaders.append(downloader.strip())

    mode = source.get("speed_monitor_mode")
    if mode not in {"auto", "manual"}:
        mode = SPEED_MONITOR_CONFIG_DEFAULTS["speed_monitor_mode"]

    notify = normalize_bool(source.get("speed_monitor_notify"), SPEED_MONITOR_CONFIG_DEFAULTS["speed_monitor_notify"])

    return {
        "speed_monitor_enabled": normalize_bool(source.get("speed_monitor_enabled"), False),
        "speed_monitor_downloaders": downloaders,
        "speed_monitor_exclude_categories": ",".join(
            _category_keywords(source.get("speed_monitor_exclude_categories"))
        ),
        "speed_monitor_mode": mode,
        "speed_monitor_tolerance": safe_float(
            source.get("speed_monitor_tolerance"), 1.5, min_exclusive=1.0
        ),
        "speed_monitor_min_samples": safe_int(
            source.get("speed_monitor_min_samples"), 5, 1, 20
        ),
        "speed_monitor_interval_seconds": safe_int(
            source.get("speed_monitor_interval_seconds"), 30, 10, 300
        ),
        "speed_monitor_grace_minutes": safe_int(
            source.get("speed_monitor_grace_minutes"), 10, 0, 1440
        ),
        "speed_monitor_consecutive_abnormal_samples": safe_int(
            source.get("speed_monitor_consecutive_abnormal_samples"), 2, 1, 10
        ),
        "speed_monitor_manual_speed_bps": _positive_speed_mapping(
            source.get("speed_monitor_manual_speed_bps")
        ),
        "speed_monitor_floor_speed_bps": _positive_speed_mapping(
            source.get("speed_monitor_floor_speed_bps")
        ),
        "speed_monitor_notify": notify,
    }


def normalize_upload_limit_config(config: dict | None) -> dict:
    """按上传限速契约清洗配置并补齐默认值。"""
    source = config if isinstance(config, dict) else {}
    downloaders = []
    for downloader in source.get("upload_limit_downloaders") or []:
        if (
            isinstance(downloader, str)
            and downloader.strip()
            and downloader.strip() not in downloaders
        ):
            downloaders.append(downloader.strip())
    return {
        "upload_limit_enabled": normalize_bool(source.get("upload_limit_enabled"), False),
        "upload_limit_downloaders": downloaders,
        "upload_limit_downloader_limits_kib": _positive_integer_mapping(
            source.get("upload_limit_downloader_limits_kib")
        ),
        "upload_limit_site_rules": _normalize_upload_site_rules(
            source.get("upload_limit_site_rules")
        ),
        "upload_limit_grace_minutes": safe_int(
            source.get("upload_limit_grace_minutes"), 30, 0, 1440
        ),
    }


def is_transfer_active(plugin) -> bool:
    """判断转移做种能力是否处于可运行状态。"""
    return bool(
        getattr(plugin, "_enabled", False)
        and getattr(plugin, "_transfer_enabled", False)
        and getattr(plugin, "_fromdownloader", "")
        and getattr(plugin, "_todownloader", "")
        and getattr(plugin, "_fromtorrentpath", "")
    )


def is_iyuu_active(plugin) -> bool:
    """IYUU 开关、Token 和下载器共同控制主流程及 Pieces 补查。"""
    return bool(getattr(plugin, "_enabled", False)
                and getattr(plugin, "_iyuu_enabled", False)
                and getattr(plugin, "_iyuu_token", "")
                and getattr(plugin, "_iyuu_downloaders", []))


def is_speed_monitor_active(plugin) -> bool:
    """判断下载速度异常监控是否具备稳定运行门禁。"""
    selected = getattr(plugin, "_speed_monitor_downloaders", [])
    selected_names = [
        name.strip()
        for name in selected
        if isinstance(name, str) and name.strip()
    ] if isinstance(selected, (list, tuple, set)) else []
    if getattr(plugin, "_speed_monitor_mode", "auto") == "manual":
        manual_speeds = getattr(plugin, "_speed_monitor_manual_speed_bps", {})
        if not isinstance(manual_speeds, dict) or any(
            safe_float(manual_speeds.get(name), 0.0, min_exclusive=0.0) <= 0
            for name in selected_names
        ):
            return False
    return bool(
        getattr(plugin, "_enabled", False)
        and getattr(plugin, "_speed_monitor_enabled", False)
        and selected_names
    )


def is_speed_monitor_category_excluded(plugin, category) -> bool:
    """判断下载器分类是否命中速度监控排除关键词。"""
    category_text = str(category or "").casefold()
    if not category_text:
        return False
    keywords = _category_keywords(
        getattr(plugin, "_speed_monitor_exclude_categories", "")
    )
    return any(keyword.casefold() in category_text for keyword in keywords)


def is_upload_limit_active(plugin) -> bool:
    """判断上传限速是否具备运行所需的完整下载器额度。"""
    selected = getattr(plugin, "_upload_limit_downloaders", [])
    selected_names = [
        name.strip()
        for name in selected
        if isinstance(name, str) and name.strip()
    ] if isinstance(selected, (list, tuple, set)) else []
    limits = getattr(plugin, "_upload_limit_downloader_limits_kib", {})
    if not isinstance(limits, dict):
        return False
    return bool(
        getattr(plugin, "_enabled", False)
        and getattr(plugin, "_upload_limit_enabled", False)
        and selected_names
        and all(safe_int(limits.get(name), 0, 0) > 0 for name in selected_names)
    )


def is_plugin_active(plugin) -> bool:
    """判断插件是否至少有一个主要能力处于可运行状态。"""
    return (
        is_transfer_active(plugin)
        or is_iyuu_active(plugin)
        or is_speed_monitor_active(plugin)
        or is_upload_limit_active(plugin)
        or (getattr(plugin, "_enabled", False) and getattr(plugin, "_sync_delete_enabled", False))
        or (getattr(plugin, "_enabled", False) and getattr(plugin, "_auto_delete_enabled", False)
            and any(rule.enabled for rule in getattr(getattr(plugin, "_auto_delete_runtime", None), "settings", AutoDeleteSettings()).rules))
    )
