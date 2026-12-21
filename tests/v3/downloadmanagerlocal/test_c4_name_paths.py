"""C4 发布组名称保护与转种路径边界回归。"""

from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.service import transfer_candidates
from app.plugins.downloadmanagerlocal.utils import name_cleaner


@pytest.mark.parametrize("name", [
    "[VCB-Studio] Example.S01E01.1080p.HEVC",
    "[Group] - Example.2026.1080p.WEB-DL",
    "[Group][SubGroup] Example.S01E01.1080p",
    "[Example (2026)] Example.2026.1080p",
])
def test_release_group_prefix_is_preserved(name):
    """方括号本身不能证明是 MoviePilot 重命名前缀。"""
    assert name_cleaner.clean_torrent_original_name(name) == name
    assert name_cleaner.is_polluted_original_name(name) is False
    assert name_cleaner.is_dirty_renamed_torrent_name(name) is False


@pytest.mark.parametrize("prefix", [
    "[ 示例 (2026) - S01E01 ] - ",
    "[示例 (2026)] - ",
    "[ 示例 (2026) ] - ",
    "[ 示例 (2026) ] - - - ",
])
def test_moviepilot_prefix_cleanup_keeps_the_original_release_group(prefix):
    """剥离本插件前缀后，原始发布组仍然是发布名的一部分。"""
    release = "[VCB-Studio] Example.S01E01.1080p.HEVC"
    assert name_cleaner.clean_torrent_original_name(prefix + release) == release
    assert name_cleaner.is_dirty_renamed_torrent_name(prefix + release) is False


def test_moviepilot_dirty_subtitle_still_triggers_cleanup():
    """保留组名不影响已有副标题污染清理。"""
    release = "Example S01E01 2026 1080p WEB-DL AAC-ADWeb"
    value = f"[ 示例 (2026) - S01E01 ] - {release}示例 第1集 | 类型：动画"
    assert name_cleaner.clean_torrent_original_name(value) == release
    assert name_cleaner.is_dirty_renamed_torrent_name(value) is True


@pytest.mark.parametrize(("excluded", "save_path", "blocked"), [
    ("/data/media", "/data/media", True),
    ("/data/media", "/data/media/season1", True),
    ("/data/media", "/data/media-archive", False),
    ("/data/media", "/data/mediabox/season1", False),
    ("/data/media", "/data/media/../other", False),
    ("/data/media", "/data/other/../media/season1", True),
    ("\n   \n /data/media/ \n", "/data/media/season1", True),
    ("/other\n\n", "/data/media", False),
    ("/data/Media", "/data/media", False),
    ("/", "/data/media", True),
    ("C:/Downloads/Media", "c:/downloads/media/season1", True),
    ("C:/Downloads/Media", "C:/Downloads/MediaOld", False),
    ("C:/Downloads", "D:/Downloads/Media", False),
    ("//files.invalid/share/media", "//files.invalid/share/media/season1", True),
    ("//files.invalid/share/media", "//files.invalid/share/media-old", False),
])
def test_nopaths_matches_only_normalized_directory_boundaries(monkeypatch, excluded, save_path, blocked):
    """使用下载器路径语义，排除项只命中自身或真实子目录。"""
    torrent = {"hash": "a" * 40, "save_path": save_path}
    plugin = SimpleNamespace(
        _nopaths=excluded, _includecategory="", _nolabels="", _includelabels="",
        _transferemptylabel=True,
        get_hash=lambda item, _kind: item["hash"],
        get_save_path=lambda item, _kind: item["save_path"],
        get_label=lambda *_args: [], get_category=lambda *_args: "",
    )
    monkeypatch.setattr(transfer_candidates, "task_blocked", lambda *_args: False)
    result = transfer_candidates.select_candidates(
        plugin, SimpleNamespace(name="source", type="qbittorrent"), [torrent], "手动", 0,
        stopped=lambda *_args: False, delay_status=lambda *_args: (False, None, 25),
    )
    assert bool(result) is (not blocked)
