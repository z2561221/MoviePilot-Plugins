"""C3 上传限速协调合同回归。"""

import runpy
from collections import defaultdict
from pathlib import Path

from app.plugins.downloadmanagerlocal.service import upload_limit_apply as apply
from app.plugins.downloadmanagerlocal.service import upload_limiter as limiter

_FIXTURES = runpy.run_path(str(Path(__file__).with_name("test_upload_limit_batches.py")))


def test_partial_batch_failure_reserves_pending_limit_above_last_allocation():
    """部分 RPC 已应用时，共享额度至少按待确认的新限额预留。"""
    instance, tasks, records, contexts, desired = _FIXTURES["case"](1)
    desired["D:0"] = 9
    original_write = instance.qbc.torrents_set_upload_limit

    def partial_write(limit, torrent_hashes):
        """让第一块先改动任务再返回异常，模拟响应未知。"""
        original_write(limit, torrent_hashes[0])
        raise RuntimeError("partial RPC error")

    instance.qbc.torrents_set_upload_limit = partial_write
    errors = defaultdict(list)

    failed = apply.apply_torrent_limits(
        tasks, contexts, records, desired, 1000, lambda: None, errors,
    )

    record = records["D:0"]
    record.update(
        downloader_id="D",
        downloader_type="qbittorrent",
        site_key="A",
        last_allocation_kib=2,
    )
    reserved_by_site, reserved_by_pool = limiter._failed_allocation_reservations(
        records, failed, {"A": {"limit_kib": 20}},
    )

    assert failed == {"D"}
    assert errors["D"]
    assert record["pending_write_settings"]["limit_bps"] == 9 * 1024
    assert reserved_by_site == {"A": 9}
    assert reserved_by_pool == {("D", "A"): 9}


def test_followup_reallocation_uses_settings_confirmed_by_previous_batch():
    """重算额度回到扫描旧值时，仍必须覆盖上一轮已确认的新值。"""
    instance, tasks, records, contexts, desired = _FIXTURES["case"](1)
    desired["D:0"] = 9

    assert not apply.apply_torrent_limits(
        tasks, contexts, records, desired, 1000, lambda: None, defaultdict(list),
    )
    assert instance.qbc.torrents[0]["up_limit"] == 9 * 1024
    assert tasks["D:0"].upload_settings.limit_bps == 9 * 1024

    desired["D:0"] = 7
    assert not apply.apply_torrent_limits(
        tasks, contexts, records, desired, 1030, lambda: None, defaultdict(list),
    )

    assert instance.qbc.torrents[0]["up_limit"] == 7 * 1024
    assert len(instance.qbc.torrent_calls) == 2
