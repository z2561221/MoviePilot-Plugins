import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN_DIR = REPO / "plugins.v3" / "downloadmanagerlocal"
COMPONENTS = PLUGIN_DIR / "frontend" / "src" / "components"
PAGE = COMPONENTS / "Page.vue"
ROUTES = PLUGIN_DIR / "controller" / "api.py"

def _source():
    return "\n".join((COMPONENTS / name).read_text(encoding="utf-8") for name in FILES)

FILES = ["Config.vue", "UploadLimitPane.vue", "Page.vue", "ui-standard-2.css", "form-layout.css"]

def test_upload_limit_configuration_exposes_confirmed_fields_and_units():
    source = _source()
    for field in ["enabled", "downloaders", "downloader_limits_kib", "site_rules", "grace_minutes"]:
        assert "upload_limit_" + field in source
    for token in ["上传限速", "qBittorrent", "Transmission", 'label="新种宽限" suffix="分钟"', "默认 30", 'suffix="KiB/s"']:
        assert token in source

def test_upload_limit_only_renders_selected_downloaders_and_requires_caps():
    source = _source()
    assert "filter(item => selected.has(item.value))" in source
    assert 'v-for="item in uploadSelectedDownloaders"' in source
    for token in ["uploadMissingLimits", "请至少选择一个 qBittorrent 或 Transmission 下载器", "尚未设置正整数总上限", "保存后上传限速不会启动"]:
        assert token in source

def test_upload_limit_site_priority_and_default_group_wording_is_explicit():
    source = _source()
    assert "所有任务仍受下载器全局上限约束" in source
    assert "所有任务仅受下载器全局上限约束" in source
    assert "0 或留空不设独立上限" in source
    assert "form.tag_siteprefix || '🏠'" in source
    assert "limit_kib" in source
    assert "priority" not in (COMPONENTS / "UploadLimitPane.vue").read_text(encoding="utf-8")

def test_upload_limit_site_scan_is_opt_in_and_rule_operations_persist_immediately():
    source = _source()
    for token in ["async function clearUploadSiteRules()", "await queueUploadSiteRulesSave({})", "form.value.upload_limit_site_rules = {}", "策略已立即生效", "scheduleUploadSiteRulesSave(rules)", "await flushUploadSiteRulesSave()", "await uploadSiteScanTail", 'prepend-icon="mdi-delete-sweep-outline"', 'v-model="uploadClearDialog"', 'color="error" variant="flat"']:
        assert token in source
    start = source.index("async function reallocateUploadLimits")
    assert source.index("await flushUploadSiteRulesSave()", start) < source.index("postJsonApi('upload_limit_reallocate'", start)
    assert "450" in source and '@blur="flushFromInput"' in source
    assert '@keydown.enter.prevent="flushFromInput"' in source
    assert 'aria-label="站点限速生效方式"' in source

def test_upload_limit_status_actions_use_saved_backend_state_and_restore_notice():
    source = _source()
    for endpoint in ["upload_limit_status", "upload_limit_reallocate", "upload_limit_site_tags", "upload_limit_site_rules_update", "upload_limit_disable_restore"]:
        assert endpoint in source
    for token in ["!uploadLimit.enabled", "!uploadLimit.active && !uploadLimit.enabled", "当前值仍等于插件最后写入值时才会恢复", "若你后来手工修改过，则保留手工值"]:
        assert token in source
    assert "uploadActionRunning === 'restore'" in source

def test_upload_limit_status_auto_refresh_only_runs_on_visible_status_page():
    source = _source()
    for token in ["UPLOAD_STATUS_REFRESH_INTERVAL_MS = 30_000", "activeMain.value === 'upload'", "activeSub.value === 'upload_status'", "document.visibilityState === 'visible'", "refreshUploadLimitStatus({ silent: true })", "window.setInterval(refreshVisibleUploadLimitStatus, UPLOAD_STATUS_REFRESH_INTERVAL_MS)", "document.addEventListener('visibilitychange', syncUploadStatusAutoRefresh)", "document.removeEventListener('visibilitychange', syncUploadStatusAutoRefresh)"]:
        assert token in source
    assert "stopUploadStatusAutoRefresh()" in source

def test_upload_limit_status_uses_live_counts_without_a_manual_probe_setting():
    source = _source()
    assert "upload_limit_probe_count" not in source
    assert "managed_torrents" in source and "grace_torrents" in source
    assert "allocated_kib" in source and "total_limit_kib" in source

def test_upload_limit_navigation_follows_runtime_order_and_rate_wording_is_clear():
    source = (COMPONENTS / "Config.vue").read_text(encoding="utf-8")
    assert source.index("{ key: 'seed', title: '做种校验'") < source.index("{ key: 'upload', title: '上传限速'")
    page = PAGE.read_text(encoding="utf-8")
    assert "总上传速率" in page
    assert "实际上传流量，不代表分配额度" in page
    assert "formatUploadRate(uploadLimit.value.upload_rate_bps)" in page

def test_upload_limit_layout_has_desktop_tablet_and_mobile_guards():
    source = _source()
    for selector in ["dm-upload-config-row", "dm-upload-site-row", "dm-upload-status-grid", "dm-upload-site-status-row"]:
        assert "." + selector in source
    assert "@container dm-ui (max-width: 760px)" in source
    assert "@media (max-width: 760px)" in source
    assert "@media (min-width: 761px) and (max-width: 960px)" in source
    assert "grid-template-columns: minmax(0, 1fr)" in source

def test_runtime_overview_details_move_to_page_while_config_keeps_flow_only():
    source = (COMPONENTS / "Config.vue").read_text(encoding="utf-8")
    block = source[source.index("activeSub === 'overview'"):source.index("<!-- ═══ 转移做种")]
    assert "运行链路" in block
    assert "最近处置" not in block and "下载器基准" not in block
    page = PAGE.read_text(encoding="utf-8")
    for token in ["const activeTab = ref('overview')", "OVERVIEW_REFRESH_INTERVAL_MS = 30_000", "activeTab.value === 'overview'", "document.visibilityState === 'visible'", "window.setInterval(refreshVisibleOverview, OVERVIEW_REFRESH_INTERVAL_MS)", "document.addEventListener('visibilitychange', handleVisibilityChange)", "document.removeEventListener('visibilitychange', handleVisibilityChange)", "onBeforeUnmount"]:
        assert token in page
    assert "overviewResp?.upload_limit" in page

def test_upload_runtime_status_is_complete_on_page_and_retained_in_config():
    source = _source()
    assert "{ key: 'upload_status', title: '运行状态', icon: 'mdi-pulse' }" in source
    assert "activeSub === 'upload_status'" in source
    page = PAGE.read_text(encoding="utf-8")
    assert 'data-runtime-section="upload-limit"' in page
    for field in ["upload_rate_bps", "managed_torrents", "grace_torrents", "allocated_kib", "limit_kib", "total_limit_kib"]:
        assert field in page
    for title in ["上传限速", "下载器状态", "受限站点"]:
        assert title in page

def test_upload_limit_routes_are_bearer_protected():
    source = ROUTES.read_text(encoding="utf-8")
    for path, method in [("upload_limit_status", "GET"), ("upload_limit_reallocate", "POST"), ("upload_limit_site_tags", "POST"), ("upload_limit_site_rules_update", "POST"), ("upload_limit_disable_restore", "POST")]:
        route = re.search(r'"path": "/' + path + r'"(.*?})', source, re.DOTALL).group(1)
        assert '"auth": "bear"' in route
        assert '"methods": ["' + method + '"]' in route
