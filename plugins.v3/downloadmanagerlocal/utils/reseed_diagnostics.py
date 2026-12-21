"""辅种诊断只输出受控码和固定文案，响应正文永不离开分类器。"""

import json
import re

from bencode import BTFailure, bdecode

CAUSES = ("success", "configuration", "transient", "compatibility", "not_applicable",
          "already_present", "deferred", "unknown")
ACTIONABLE = {"configuration", "transient", "compatibility", "unknown"}
HINTS = {"success": "无需处理", "configuration": "请更新本站 Cookie 或 API Key",
         "transient": "等待站点恢复后重试", "compatibility": "检查适配器/宿主兼容",
         "not_applicable": "无需处理", "already_present": "无需处理",
         "deferred": "等待下轮处理", "unknown": "查看站点记录或稍后重试"}
_SUBMIT_STAGES = {"submit", "postprocess", "verify", "recheck"}
_SUBMIT_CODES = {"pending_submission", "submission_unknown", "submission_rejected",
                 "submission_absent", "target_unavailable", "unknown", "legacy_unknown"}
_WAF_MARKERS = ("just a moment", "cf-turnstile", "cdn-cgi/challenge-platform",
                "cf-browser-verification", "attention required! | cloudflare",
                "checking your browser", "cloudflare challenge", "验证码", "人机验证")
_AUTH = {"401", "403", "unauthorized", "forbidden", "permission_denied", "invalid_token",
         "token_expired", "not_logged_in", "unauthenticated", "invalid_api_key"}
_DELETED = {"torrent_not_found", "torrent_deleted"}
_RATE = {"429", "rate_limit", "too_many_requests"}
_KNOWN = _AUTH | _DELETED | _RATE | {"0", "200", "success", "error", "failed"}


def business_code(payload):
    """只保留已知枚举和短数字，任意字符串可能是凭据。"""
    if not isinstance(payload, dict):
        return ""
    for key in ("code", "ret", "status"):
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            continue
        value = str(value).strip().lower()
        if value in {"0", "200", "success"}:
            continue
        if value in _KNOWN or re.fullmatch(r"-?[0-9]{1,6}", value):
            return value[:64]
    return ""


def inferred_cause(row):
    """旧记录仅依据确定原因投影，不从含糊的取种失败猜凭据。"""
    if row.get("cause_category") in CAUSES:
        return row["cause_category"]
    state, code = row.get("state"), row.get("reason_code", "")
    if state in {"added", "checking", "verified", "seeding"}:
        return "success"
    if code in {"already_exists", "duplicate"} or row.get("message") == "目标任务已存在":
        return "already_present"
    if code in {"limit", "site_wait", "site_excluded", "protected", "stopped", "source_changed", "preview"}:
        return "deferred"
    if code in {"site_unconfigured", "site_ambiguous", "site_credentials", "source_directory_unconfigured"}:
        return "configuration"
    if code in {"site_rate_limited", "site_unavailable", "query_unavailable"}:
        return "transient"
    if code in {"adapter_incompatible", "torrent_hash_mismatch", "query_format_invalid"}:
        return "compatibility"
    if code == "torrent_decode_error":
        return "compatibility"
    if code in {"layout_mismatch", "v2_unsupported", "torrent_deleted"} or any(
        text in str(row.get("message", "")) for text in ("目标分片、大小或文件布局与来源不一致", "暂不支持纯 v2 种子")
    ):
        return "not_applicable"
    return "unknown"


def _default_hint(cause, row=None):
    """取种与提交阶段分开提示，避免尚未添加时误导用户核对下载器。"""
    if (cause == "unknown" and isinstance(row, dict)
            and (row.get("state") == "pending" or row.get("stage") in _SUBMIT_STAGES
                 or row.get("reason_code") in _SUBMIT_CODES)):
        return "核对目标下载器任务"
    return HINTS[cause]


def fields(row):
    """统一可落盘的诊断字段默认值。"""
    cause = inferred_cause(row)
    return {"cause_category": cause, "action_hint": row.get("action_hint") or _default_hint(cause, row),
            "http_status": row.get("http_status"), "response_kind": row.get("response_kind", ""),
            "business_code": business_code({"code": row.get("business_code", "")}),
            "retry_at": row.get("retry_at"), "related_result_id": row.get("related_result_id", "")}


def _end(data, offset=0, depth=0):
    if depth > 64 or offset >= len(data):
        raise ValueError("invalid bencode")
    token = data[offset:offset + 1]
    if token == b"i":
        end = data.index(b"e", offset + 1)
        if not re.fullmatch(rb"-?(?:0|[1-9][0-9]*)", data[offset + 1:end]):
            raise ValueError("invalid integer")
        return end + 1
    if token == b"d":
        cursor = offset + 1
        while data[cursor:cursor + 1] != b"e":
            if not data[cursor:cursor + 1].isdigit():
                raise ValueError("invalid dictionary key")
            cursor = _end(data, cursor, depth + 1)
            if cursor >= len(data):
                raise ValueError("truncated dictionary value")
            cursor = _end(data, cursor, depth + 1)
        return cursor + 1
    if token == b"l":
        cursor = offset + 1
        while data[cursor:cursor + 1] != b"e":
            cursor = _end(data, cursor, depth + 1)
        return cursor + 1
    colon = data.index(b":", offset)
    value = data[offset:colon]
    if not value.isdigit() or len(value) > 8:
        raise ValueError("invalid string")
    end = colon + 1 + int(value)
    if end > len(data):
        raise ValueError("truncated string")
    return end


def classify_response(content, http_status=None):
    """最多检查 64 KiB 文本；有效 torrent 优先，绝不回传正文或未知业务字符串。"""
    data = bytes(content) if isinstance(content, (bytes, bytearray)) else b""
    kind, cause, code, reason = "invalid_torrent", "unknown", "", "torrent_fetch_failed"
    if data.startswith(b"d") and len(data) <= 16 * 1024 * 1024:
        try:
            if _end(data) == len(data) and isinstance(bdecode(data, decode=0).get(b"info"), dict):
                kind, cause, reason = "torrent", "success", ""
        except (BTFailure, MemoryError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            kind, cause, reason = "invalid_torrent", "compatibility", "torrent_decode_error"
    text = data[:65536].decode("utf-8", errors="replace").strip().lower()
    if kind != "torrent":
        if not data.strip():
            kind = "empty"
        elif text.startswith("{"):
            try:
                payload = json.loads(text) if len(data) <= 65536 else None
            except (ValueError, RecursionError):
                payload = None
            if isinstance(payload, dict):
                kind, code, reason = "json_error", business_code(payload), "site_business_error"
                if code in _AUTH:
                    cause, reason = "configuration", "site_credentials"
                elif code in _RATE:
                    cause, reason = "transient", "site_rate_limited"
                elif code in _DELETED or re.search(r"torrent (?:not found|deleted)|种子(?:不存在|已被删除|已删除)", text):
                    cause, reason = "not_applicable", "torrent_unavailable"
        elif text.startswith("<"):
            kind = "html_other"
            if re.search(r"torrent (?:not found|deleted)|种子(?:不存在|已被删除|已删除)", text):
                kind, cause, reason = "html_deleted", "not_applicable", "torrent_unavailable"
            elif http_status not in (404, 410) and any(x in text for x in _WAF_MARKERS):
                kind, cause, reason = "html_waf", "transient", "site_rate_limited"
            elif re.search(r'''type\s*=\s*['"]?password|<form[^>]*(?:login|signin)|\blogin\b|sign in|请登录|cookie.{0,12}(?:过期|失效)''', text):
                kind, cause, reason = "html_login", "configuration", "site_credentials"
    if http_status == 401:
        cause, reason = "configuration", "site_credentials"
    elif http_status == 429:
        cause, reason = "transient", "site_rate_limited"
    elif http_status == 408 or (http_status is not None and http_status >= 500):
        cause, reason = "transient", "site_unavailable"
    elif http_status in (404, 410):
        cause = "not_applicable" if cause == "not_applicable" else "unknown"
        reason = "torrent_unavailable"
    elif http_status == 403 and cause == "success":
        cause, reason = "unknown", "site_forbidden"
    labels = {"torrent": "取得有效种子", "empty": "站点返回空内容", "json_error": "站点返回业务错误",
              "html_login": "站点返回登录页", "html_waf": "站点返回人机验证页面",
              "html_deleted": "站点明确告知种子已删除或不存在", "html_other": "站点返回网页内容",
              "invalid_torrent": "站点未返回有效种子文件"}
    message = ("站点拒绝认证" if http_status == 401 else
               "站点取种限流，等待冷却" if http_status == 429 else labels[kind])
    message += f"（HTTP {http_status}）" if http_status is not None else ""
    return {"reason_code": reason, "cause_category": cause, "http_status": http_status,
            "response_kind": kind, "business_code": code, "action_hint": HINTS[cause], "message": message}
