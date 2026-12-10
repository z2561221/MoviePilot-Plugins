from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN_DIR = REPO / "plugins.v3" / "downloadmanagerlocal"
COMPONENTS = PLUGIN_DIR / "frontend" / "src" / "components"
PAGE = COMPONENTS / "Page.vue"
ROUTES = PLUGIN_DIR / "controller" / "api.py"

def _source():
    return "\n".join((COMPONENTS / name).read_text(encoding="utf-8") for name in FILES)

FILES = ["Config.vue", "TagToolsPane.vue"]

def test_frontend_exposes_positive_selection_cleanup_workflow():
    source = _source()
    assert "{ key: 'tag_advanced', title: '标签清理'" in source
    assert "cleanupSelected[tagSelectionKey(group.name, item.tag)] = false" in source
    assert "if (cleanupSelected[tagSelectionKey(group.name, item.tag)])" in source
    assert "if (!cleanupSelected" not in source
    for token in ["全选待清理", "取消全选", "扫描并清理临时标签", "使用中的临时标签保留"]:
        assert token in source
    for token in ["previewCleanupTags", "tag_cleanup_scan", "tag_cleanup_execute", "cleanupRemovals.value", "hashes: [...(item.hashes || [])]", "确认标签清理", "cleanupExecuting", 'icon="mdi-close"']:
        assert token in source
    assert "handleBack" in source
