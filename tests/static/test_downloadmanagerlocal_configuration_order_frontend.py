import re
from pathlib import Path

COMPONENTS = (
    Path(__file__).resolve().parents[2]
    / "plugins.v3/downloadmanagerlocal/frontend/src/components"
)


def pane(name, key):
    source = (COMPONENTS / name).read_text(encoding="utf-8")
    template = source.split("<template>", 1)[1]
    start = template.index(f"activeSub === '{key}'")
    following = template.find("activeSub === '", start + len("activeSub === '"))
    return template[start:following] if following != -1 else template[start:]


def assert_order(source, fields):
    positions = [source.index(field) for field in fields.split()]
    assert positions == sorted(positions)


def test_transfer_and_iyuu_follow_the_complete_filling_order():
    assert_order(
        pane("Config.vue", "filter"),
        "form.transferemptylabel form.includelabels form.nolabels "
        "form.includecategory form.nopaths",
    )
    assert_order(
        pane("Config.vue", "advanced"),
        "form.transfer_fallback_enabled form.transfer_fallback_interval_minutes "
        "form.fromtorrentpath form.remainoldcat form.remainoldtag "
        "form.add_torrent_tags form.deletesource form.deleteduplicate",
    )
    assert_order(
        pane("Config.vue", "iyuu_basic"),
        "form.iyuu_enabled form.iyuu_notify iyuuTokenInput form.iyuu_downloaders "
        "form.iyuu_auto_downloader form.iyuu_cron "
        "form.pieces_torrent_paths 辅种补查",
    )
    assert_order(
        pane("Config.vue", "iyuu_advanced"),
        "form.reseed_max_additions form.iyuu_retry_failed form.iyuu_retry_hours "
        "form.iyuu_permanent_retry_days form.iyuu_auto_category "
        "form.iyuu_categoryafterseed form.iyuu_labelsafterseed form.iyuu_clearcache",
    )


def test_speed_required_inputs_precede_schedule_and_samples_are_ordered():
    assert_order(
        pane("SpeedMonitorPane.vue", "monitor_basic"),
        "form.speed_monitor_enabled form.speed_monitor_notify "
        "form.speed_monitor_downloaders "
        "form.speed_monitor_mode setSpeedMiB('speed_monitor_manual_speed_bps' "
        "form.speed_monitor_interval_seconds",
    )
    assert_order(
        pane("SpeedMonitorPane.vue", "monitor_filter"),
        "form.speed_monitor_exclude_categories form.speed_monitor_min_samples "
        "form.speed_monitor_grace_minutes form.speed_monitor_tolerance "
        "form.speed_monitor_consecutive_abnormal_samples 样本建议",
    )


def test_new_tabs_and_single_page_seed_keep_business_keys_and_independent_logic():
    source = (COMPONENTS / "Config.vue").read_text(encoding="utf-8")
    for key, title in [
        ("auto_delete_filter", "删种规则"),
        ("upload_filter", "站点策略"),
        ("sync_delete_filter", "路径映射"),
    ]:
        assert f"key: '{key}', title: '{title}'" in source
    assert "sync_delete_advanced" not in source and "seed_advanced" not in source
    assert "keys: ['transfer', 'rename', 'tag', 'seed', 'iyuu']" in source
    assert_order(
        pane("Config.vue", "seed_basic"),
        "form.seed_autostart form.seed_skipverify "
        "form.seed_check_interval form.seed_max_wait_minutes",
    )


def test_rule_editor_does_not_split_action_or_sampling_and_scope_precedes_confirmation():
    source = (COMPONENTS / "AutoDeletePane.vue").read_text(encoding="utf-8")
    template = source.split("<template>", 1)[1]
    advanced = template[
        template.index('data-config-section="advanced"') : template.index(
            'data-config-section="filter"'
        )
    ]
    assert_order(
        advanced,
        "settings.max_tasks settings.sample_minutes settings.source_paths "
        "settings.exclude_paths 调试证据与正式确认 "
        "beginConfirm(rule) settings.history_days",
    )
    assert "VExpansionPanel" not in advanced
    assert "rule.action" not in advanced and "rule.consecutive" not in advanced
    assert 'class="dm-form-grid dm-form-grid--three"' not in source
    assert '@click="preview(rule)"' in source
    assert "selectedJobs.length > 0 && !acceptHistory" in source
    assert "evidence_fingerprint" in source


def test_sync_delete_keeps_safety_range_in_second_page_and_upload_shows_instant_state():
    source = (COMPONENTS / "SyncDeletePane.vue").read_text(encoding="utf-8")
    template = source.split("<template>", 1)[1]
    assert "section === 'advanced'" not in template
    assert_order(
        template,
        "基础设置 form.sync_delete_enabled form.sync_delete_notify "
        "form.sync_delete_servers 删除对象与动作 "
        "form.sync_delete_cloud form.sync_delete_source "
        "form.sync_delete_torrents form.sync_delete_records "
        "路径映射 允许删除范围 "
        "form.sync_delete_source_paths form.sync_delete_source_aliases "
        "form.sync_delete_exclude_paths",
    )
    assert "删除动作仅在允许范围内生效" in source
    upload = (COMPONENTS / "UploadLimitPane.vue").read_text(encoding="utf-8")
    assert "修改即时生效" in upload and "同步失败" in upload
    assert re.search(r"setTimeout\(.*?, 450\)", upload)
    assert "await flushUploadSiteRulesSave()" in upload
    assert_order(
        pane("UploadLimitPane.vue", "upload_basic"),
        "form.upload_limit_enabled form.upload_limit_downloaders "
        "uploadDownloaderLimit(item.value) form.upload_limit_grace_minutes",
    )
