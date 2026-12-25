import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN_DIR = REPO / "plugins.v3" / "downloadmanagerlocal"
COMPONENTS = PLUGIN_DIR / "frontend" / "src" / "components"
PAGE = COMPONENTS / "Page.vue"
ROUTES = PLUGIN_DIR / "controller" / "api.py"

def _source():
    return "\n".join((COMPONENTS / name).read_text(encoding="utf-8") for name in FILES)

FILES = ["Config.vue", "SpeedMonitorPane.vue", "Page.vue", "ui-standard-2.css", "form-layout.css"]

def test_speed_monitor_configuration_fields_and_ranges_are_visible():
    source = _source()
    for field in ["enabled", "downloaders", "mode", "tolerance", "min_samples", "interval_seconds", "grace_minutes", "consecutive_abnormal_samples", "manual_speed_bps", "floor_speed_bps", "notify"]:
        assert "speed_monitor_" + field in source
    for token in ['suffix="MiB/s"', 'min="0.01" max="102400"', 'min="10" max="300"', "自动稳健基准", "手动最低速度", "样本建议", "当前值", "建议值", "采用建议", "应用全部可用建议"]:
        assert token in source
    assert "speed_monitor_interval_minutes" not in source
    assert "applySpeedThresholdSuggestion" in source
    assert "applyAllSpeedThresholdSuggestions" in source

def test_speed_monitor_notification_switch_follows_enable_in_same_top_group():
    pane = (COMPONENTS / "SpeedMonitorPane.vue").read_text(encoding="utf-8")
    basic = pane.split("activeSub === 'monitor_basic'", 1)[1].split(
        "activeSub === 'monitor_filter'", 1
    )[0]
    group = basic.split('class="dm-switch-group">', 1)[1].split("<VRow", 1)[0]
    assert re.findall(r'>([^<>]+)</span><VSwitch', group) == [
        "启用速度监控", "发送结果通知",
    ]
    assert re.findall(r'v-model="form\.([^"]+)"', group) == [
        "speed_monitor_enabled", "speed_monitor_notify",
    ]
    assert "通知分类" not in basic
    assert ">结果通知</div>" not in basic

def test_speed_threshold_suggestion_order_matches_threshold_form_order():
    source = _source()
    block = re.search(r"const speedThresholdSuggestionRows = computed\(\(\) => \{(.*?)\n\}\)", source, re.DOTALL).group(1)
    labels = ["可信样本门槛", "启动宽限", "时长倍数", "连续异常次数", "扫描间隔"]
    positions = [block.index("label: '" + label + "'") for label in labels]
    assert positions == sorted(positions)

def test_speed_monitor_script_updates_the_parent_draft_not_the_ref_wrapper():
    source = (COMPONENTS / "SpeedMonitorPane.vue").read_text(encoding="utf-8")
    script = source.split("</script>", 1)[0]
    assert "form.value[row.key] = row.suggestedValue" in script
    assert "form.value[field] = mapping" in script
    assert not re.search(r"\bform\[", script)

def test_runtime_flow_is_internal_and_external_link_is_explanatory_only():
    source = (COMPONENTS / "Config.vue").read_text(encoding="utf-8")
    block = source[source.index("const runtimeSteps ="):source.index("const syncDeletePending")]
    steps = ["速度监控", "转移做种", "命名 / 标签 / 校验", "IYUU 辅种"]
    positions = [block.index(step) for step in steps]
    assert positions == sorted(positions)
    assert "SubscribeAssistantEnhanced" not in block

def test_monitor_status_matches_overview_contract_and_warns_before_deletion():
    source = _source()
    for field in ["active_sessions", "pending_alerts", "selected_downloaders", "reference_speed_bps", "relative_only", "last_disposition"]:
        assert field in source
    for token in ["删除种子及全部数据，且不可恢复", "关闭告警不会删除任务", "reset_speed_monitor_baseline", "重置自动基准", "空闲", "监控中"]:
        assert token in source

def test_monitor_runtime_status_is_complete_on_page_and_retained_in_config():
    source = _source()
    assert "{ key: 'monitor_status', title: '运行状态', icon: 'mdi-pulse' }" in source
    assert "activeSub === 'monitor_status'" in source
    page = PAGE.read_text(encoding="utf-8")
    assert 'data-runtime-section="speed-monitor"' in page
    for field in ["selected_downloaders", "active_sessions", "pending_alerts", "state_error", "reference_speed_bps", "trusted_speed_bps", "provisional_speed_bps", "relative_only", "last_disposition"]:
        assert field in page
    assert "下载器基准" in page and "最近处置" in page
    assert '<span>服务</span>' not in page

def test_monitor_layout_has_mobile_and_tablet_overflow_guards():
    source = _source()
    assert re.search(r"\.dm-config\s*\{[^}]*max-width:\s*100%", source, re.DOTALL)
    assert re.search(r"\.dm-content\s*\{[^}]*min-width:\s*0", source, re.DOTALL)
    assert "@container dm-form (max-width: 480px)" in source
    assert "@container dm-ui (max-width: 760px)" in source
    assert "overflow-wrap: anywhere" in source
    assert "dm-monitor-basic-grid" not in source
    pane = (COMPONENTS / "SpeedMonitorPane.vue").read_text(encoding="utf-8")
    assert 'class="dm-form-grid" data-monitor-basic-grid' in pane

def test_speed_baseline_reset_route_is_bearer_protected():
    source = ROUTES.read_text(encoding="utf-8")
    route = re.search(r'"path": "/reset_speed_monitor_baseline"(.*?)}', source, re.DOTALL).group(1)
    assert '"auth": "bear"' in route
    assert '"methods": ["POST"]' in route
