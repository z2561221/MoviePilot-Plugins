from pathlib import Path

COMPONENTS = Path(__file__).resolve().parents[2] / "plugins.v3" / "downloadmanagerlocal" / "frontend" / "src" / "components"

def _source(name):
    return (COMPONENTS / name).read_text(encoding="utf-8")

def test_downloadmanagerlocal_mobile_history_and_archive_use_cards():
    source = _source("Page.vue")
    assert source.count("<HistoryPanel") == 2
    assert source.count("<HistoryRow") == 2
    assert "dm-desktop-table" not in source
    assert "dm-history-facts" in source
    assert "命名记录" in source and "归档记录" in source

def test_downloadmanagerlocal_mobile_hides_desktop_tables():
    source = _source("history-layout.css")
    assert "@container dm-history (max-width: 760px)" in source
    assert "@media (max-width: 760px)" in source
    assert "overflow-y: auto" in source
    assert "scrollbar-width: none" in source
    assert "dm-history-mobile-pages" in source
    assert "dm-history-pages" in source
    assert "display: none" in source

def test_downloadmanagerlocal_mobile_status_chip_keeps_full_label():
    source = _source("history-layout.css")
    assert ".dm-history-status" in source
    assert "overflow: visible" in source
    assert "white-space: nowrap" in source
    assert "width: max-content" in source
    assert "max-width: none" in source
    assert 'aria-haspopup="dialog"' in _source("HistoryRow.vue")
