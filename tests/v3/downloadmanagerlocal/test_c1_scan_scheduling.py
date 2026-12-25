"""C1 调度与续办代次的回归用例。"""

import hashlib
import threading
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.plugins.downloadmanagerlocal.model.state import IYUU_PENDING_KEY
from app.plugins.downloadmanagerlocal.service import iyuu, reseed
from app.plugins.downloadmanagerlocal.service.reseed_state import (
    release_submission,
    reserve_submission,
)
from app.plugins.downloadmanagerlocal.storage import reseed_history

from tests.v3.downloadmanagerlocal.test_reseed_runtime import (
    add_sources,
    execute,
)
from tests.v3.downloadmanagerlocal.test_reseed_runtime import (
    environment as _base_environment,
)


@pytest.fixture(name="environment")
def _c1_environment(monkeypatch):
    """复用核心辅种测试替身的工厂，避免依赖 pytest 的单文件 sys.path。"""
    return _base_environment.__wrapped__(monkeypatch)
OLD_TASK_ID = "1" * 32
NEW_TASK_ID = "2" * 32
EXPIRED_TASK_ID = "3" * 32


def _plugin(data, save_data):
    """构造只覆盖续办回查所需接口的插件替身。"""
    return SimpleNamespace(
        _event=threading.Event(),
        _transfer_stop_generation=0,
        get_data=lambda key=None: deepcopy(data.get(key)),
        save_data=save_data,
    )


def _pending_item(task_id):
    return {
        "downloader": "QB",
        "expected_hash": "a" * 40,
        "download_id": "a" * 40,
        "hash": "mother-hash",
        "reseed_task_id": task_id,
    }


def test_record_receipt_returns_false_when_persistence_fails():
    """回执写入失败必须可被调用方识别，不能静默当成已记录。"""
    data = {"reseed_task": {"task_id": OLD_TASK_ID}}

    def save_data(key, value):
        if key.endswith("_receipts"):
            raise OSError("receipt journal unavailable")
        data[key] = deepcopy(value)

    plugin = _plugin(data, save_data)
    result = reseed_history.record_receipt(
        plugin,
        _pending_item(OLD_TASK_ID),
        "failed",
        "目标不存在",
        "submission",
        "submission_absent",
    )

    assert result is False


def test_record_receipt_storage_failure_retries_successfully_and_is_idempotent():
    """回执写入失败可重试；成功后重复记录不产生重复身份。"""
    data = {"reseed_task": {"task_id": OLD_TASK_ID}}
    failures = {"remaining": 1}

    def save_data(key, value):
        if key.endswith("_receipts") and failures["remaining"]:
            failures["remaining"] -= 1
            raise OSError("receipt journal temporarily unavailable")
        data[key] = deepcopy(value)

    plugin = _plugin(data, save_data)
    item = _pending_item(OLD_TASK_ID)
    first = reseed_history.record_receipt(plugin, item, "failed", "目标不存在", "submission", "absent")
    second = reseed_history.record_receipt(plugin, item, "failed", "目标不存在", "submission", "absent")
    third = reseed_history.record_receipt(plugin, item, "failed", "目标不存在", "submission", "absent")

    receipts = data[reseed_history.page_key(OLD_TASK_ID, 0) + "_receipts"]
    assert first is False and second is True and third is True
    assert len(receipts) == 1


def test_record_receipt_returns_true_when_round_needs_no_persistence():
    """没有轮次身份或轮次已过期时，无需保存也算完成。"""
    data = {"reseed_task": {"task_id": NEW_TASK_ID}}
    plugin = _plugin(data, lambda key, value: data.__setitem__(key, deepcopy(value)))

    assert reseed_history.record_receipt(plugin, {}, "failed", "旧记录", "submission", "expired") is True
    assert reseed_history.record_receipt(
        plugin, _pending_item(EXPIRED_TASK_ID), "failed", "旧记录", "submission", "expired",
    ) is True


def test_record_receipt_returns_true_after_persistence():
    """回执确实落盘后返回 True，供 pending 清理方确认提交顺序。"""
    data = {"reseed_task": {"task_id": OLD_TASK_ID}}
    plugin = _plugin(data, lambda key, value: data.__setitem__(key, deepcopy(value)))

    result = reseed_history.record_receipt(
        plugin,
        _pending_item(OLD_TASK_ID),
        "failed",
        "目标不存在",
        "submission",
        "submission_absent",
    )

    assert result is True
    assert data[reseed_history.page_key(OLD_TASK_ID, 0) + "_receipts"]


def test_record_receipt_read_failure_returns_false():
    """无法读取回执存储时不能宣告无需保存或成功。"""
    plugin = _plugin({}, lambda _key, _value: pytest.fail("读取失败后不能写入"))
    plugin.get_data = Mock(side_effect=OSError("receipt store unavailable"))

    assert reseed_history.record_receipt(
        plugin, _pending_item(OLD_TASK_ID), "failed", "目标不存在", "submission", "absent",
    ) is False


def test_postprocess_receipt_does_not_overwrite_verification():
    """已有校验终态无需重写，后处理重复回执仍返回完成。"""
    identity = "QB::" + "a" * 40
    key = reseed_history.page_key(OLD_TASK_ID, 0) + "_receipts"
    verification = {"state": "seeding", "stage": "verification", "message": "校验已完成"}
    data = {"reseed_task": {"task_id": OLD_TASK_ID}, key: {identity: verification}}
    plugin = _plugin(data, lambda _key, _value: pytest.fail("不能回退已保存的校验结果"))

    assert reseed_history.record_receipt(
        plugin, _pending_item(OLD_TASK_ID), "added", "后处理完成", "postprocess", "completed",
    ) is True
    assert data[key][identity] == verification


def test_missing_target_receipt_failure_keeps_pending_intent():
    """目标消失但失败回执未落盘时，续办意图仍可恢复。"""
    key = "QB::mother-hash::" + "a" * 40
    item = {**_pending_item(OLD_TASK_ID), "download_id": None}
    data = {
        IYUU_PENDING_KEY: {key: item},
        "reseed_task": {"task_id": OLD_TASK_ID},
    }

    def save_data(name, value):
        if name.endswith("_receipts"):
            raise OSError("receipt journal unavailable")
        data[name] = deepcopy(value)

    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=lambda **_kwargs: ([], None)),
    )
    plugin = _plugin(data, save_data)
    plugin.service_info = lambda _name: service

    iyuu._resume_iyuu_postprocess(plugin, 0)

    assert data[IYUU_PENDING_KEY] == {key: item}


def test_completed_postprocess_receipt_failure_keeps_pending_intent(monkeypatch):
    """后处理成功但结果回执未落盘时，不能先移除续办记录。"""
    key = "QB::mother-hash::" + "a" * 40
    item = _pending_item(OLD_TASK_ID)
    data = {
        IYUU_PENDING_KEY: {key: item},
        "reseed_task": {"task_id": OLD_TASK_ID},
    }

    def save_data(name, value):
        if name.endswith("_receipts"):
            raise OSError("receipt journal unavailable")
        data[name] = deepcopy(value)

    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=lambda **_kwargs: ([{"hash": "a" * 40}], None)),
    )
    plugin = _plugin(data, save_data)
    plugin._iyuu_success_caches = []
    plugin._iyuu_success = 0
    plugin.service_info = lambda _name: service
    monkeypatch.setattr(iyuu, "target_retired", lambda *_args: False)
    monkeypatch.setattr(iyuu, "_postprocess_iyuu_target", lambda *_args, **_kwargs: True)

    finished = iyuu._finish_iyuu_pending(plugin, key, item, service, 0)

    assert finished is False
    assert data[IYUU_PENDING_KEY] == {key: item}


@pytest.mark.parametrize("advance_generation", [False, True])
def test_stale_empty_response_does_not_remove_new_round_pending(monkeypatch, advance_generation):
    """旧轮 RPC 返回空列表时，不能删除期间登记的同 key 新轮续办意图。"""
    key = "QB::mother-hash::" + "a" * 40
    old_item = _pending_item(OLD_TASK_ID)
    new_item = _pending_item(NEW_TASK_ID)
    data = {
        IYUU_PENDING_KEY: {key: old_item},
        "reseed_task": {"task_id": NEW_TASK_ID},
    }

    def save_data(name, value):
        data[name] = deepcopy(value)

    def get_torrents(**_kwargs):
        # 模拟旧轮查询在回包前被重载/新轮登记替换了同一 pending key。
        if advance_generation:
            plugin._transfer_stop_generation = 1
        data[IYUU_PENDING_KEY] = {key: new_item}
        return [], None

    plugin = _plugin(data, save_data)
    service = SimpleNamespace(
        name="QB",
        type="qbittorrent",
        instance=SimpleNamespace(get_torrents=get_torrents),
    )
    plugin.service_info = lambda _name: service
    receipts = []
    monkeypatch.setattr(iyuu, "record_receipt", lambda *args: receipts.append(args[1:]) or True)

    iyuu._resume_iyuu_postprocess(plugin, 0)

    assert data[IYUU_PENDING_KEY] == {key: new_item}
    assert receipts == []


@pytest.mark.parametrize("failed_key", [reseed.TASK_KEY, reseed.REQUESTS_KEY])
def test_failed_request_registry_write_does_not_leave_queued_task(environment, failed_key):
    """任务或 request_id 台账写失败后，已登记任务必须补偿为非 queued 状态。"""
    plugin = environment.plugin
    original_save = plugin.save_data
    fail_once = {"pending": True}

    def save_data(key, value):
        if key == failed_key and fail_once["pending"]:
            fail_once["pending"] = False
            original_save(key, value)
            raise OSError("request registry unavailable")
        return original_save(key, value)

    plugin.save_data = save_data
    plugin.del_data = lambda key: environment.stored.pop(key, None)
    try:
        result = reseed.start(plugin, "registry-write-failure", preview=True)
    except OSError:
        result = None

    task = reseed.status(plugin)
    assert result is None or result["status"] != "queued"
    assert task["status"] != "queued"
    assert reseed.start(plugin, "after-registry-failure", preview=True)["status"] == "queued"


def test_failed_registration_state_write_is_visible_and_does_not_block_next_request(environment, monkeypatch):
    """调度失败且失败态落盘暂不可用时，内存补偿拒绝把任务当成 queued。"""
    from app.sdk import scheduler

    plugin = environment.plugin
    original_save = plugin.save_data

    def save_data(key, value):
        if key == reseed.TASK_KEY and value.get("status") == "failed":
            raise OSError("task failure write unavailable")
        return original_save(key, value)

    plugin.save_data = save_data
    plugin.del_data = lambda key: environment.stored.pop(key, None)
    monkeypatch.setattr(scheduler, "add_plugin_once_job", Mock(return_value=False))
    failed = reseed.start(plugin, "scheduler-refused", preview=True)

    assert reseed.TASK_KEY not in environment.stored
    assert failed["status"] == reseed.status(plugin)["status"] == "failed"

    plugin.save_data = original_save
    monkeypatch.setattr(scheduler, "add_plugin_once_job", Mock(return_value=True))
    next_task = reseed.start(plugin, "scheduler-recovered", preview=True)
    assert next_task["task_id"] != failed["task_id"]
    assert next_task["status"] == "queued"


def test_duplicate_request_reads_archived_task_state(environment):
    """request_id 命中旧轮次时返回归档后的真实终态。"""
    original = reseed.start(environment.plugin, "archived-request", preview=True)
    reseed.run(environment.plugin, original["task_id"])
    assert reseed.status(environment.plugin)["status"] == "completed"

    current = reseed.start(environment.plugin, "new-current-request", preview=True)
    duplicate = reseed.start(environment.plugin, "archived-request", preview=True)

    assert duplicate["task_id"] == original["task_id"]
    assert duplicate["status"] == "completed"
    assert reseed.status(environment.plugin)["task_id"] == current["task_id"]


def test_duplicate_request_does_not_return_queued_after_history_expiry(environment):
    """轮次已过保留期时，重复请求返回失效状态而非旧 queued 快照。"""
    original = reseed.start(environment.plugin, "expired-request", preview=True)
    reseed.run(environment.plugin, original["task_id"])
    reseed.start(environment.plugin, "replacement-request", preview=True)
    environment.stored[reseed_history.INDEX_KEY] = {"items": []}

    duplicate = reseed.start(environment.plugin, "expired-request", preview=True)

    assert duplicate["task_id"] == original["task_id"]
    assert duplicate["status"] == "expired"


def test_downloader_inactive_check_failure_does_not_stop_other_scans(environment, monkeypatch):
    """单个下载器 is_inactive 抛错时，只跳过它并继续扫描在线下载器。"""
    environment.plugin._pieces_site_keys = ""

    def inactive_error():
        raise RuntimeError("downloader status unavailable")

    offline = SimpleNamespace(
        name="A",
        type="qbittorrent",
        instance=SimpleNamespace(is_inactive=inactive_error),
    )
    monkeypatch.setattr(reseed, "get_downloader_services", lambda **_kwargs: {"A": offline, "QB": environment.service})
    query = Mock(return_value=None)
    monkeypatch.setattr(iyuu, "iyuu_seed_torrents", query)

    task, _ = execute(environment)

    assert task["failed"] == 1
    assert query.call_count == 1
    assert query.call_args.args[2].name == "QB"
    assert environment.stored[reseed.PROGRESS_KEY]["services"]["QB"]["done"] is True


def test_rejected_candidates_release_quota_for_large_scan(environment):
    """连续明确拒绝都归还预留名额，不会让后续大库扫描卡在限额。"""
    plugin = environment.plugin
    task = reseed.start(plugin, "rejected-candidates", addition_limit=1)
    execution = reseed.ReseedRun(plugin, task)
    plugin._reseed_worker = threading.current_thread()
    plugin._reseed_execution = execution

    for _ in range(200):
        assert reserve_submission(plugin, execution.generation) is True
        assert release_submission(plugin, execution.generation) is True

    assert execution.task["submission_count"] == 0
    assert execution.limit_reached() is False


def test_repeated_add_rejections_do_not_starve_later_source_pages(environment, monkeypatch):
    """两百多个来源连续被拒绝时，扫描仍跨过分页且不消耗新增名额。"""
    plugin = environment.plugin
    add_sources(environment, 205)
    plugin._reseed_max_additions = 1
    queried = []

    def query(_plugin, sources, service, *_args, **kwargs):
        for source in sources:
            queried.append(source["hash"])
            number = int(source["hash"], 16)
            kwargs["candidate_handler"](
                {"info_hash": f"{number + 1000:040x}", "torrent_id": number},
                source,
                service,
                environment.sites[0],
            )

    def download(_plugin, seed, target, save_path, category, source_hash, site,
                 generation, source_service, source_added_at, source_binding, **_kwargs):
        return iyuu.submit_verified_torrent(
            _plugin, b"fixture", seed["info_hash"], target, save_path, category,
            site, source_hash, source_service, source_added_at, source_binding, generation,
        )

    def reject_add(_plugin, **kwargs):
        assert kwargs["submit"](lambda _downloader: False) is False

    monkeypatch.setattr(iyuu, "iyuu_seed_torrents", query)
    monkeypatch.setattr(iyuu, "iyuu_download_torrent", download)
    monkeypatch.setattr(iyuu, "iyuu_download", reject_add)

    task, _ = execute(environment)

    assert queried == sorted(environment.rows)
    assert task["scanned"] == task["failed"] == 205
    assert task["submission_count"] == task["added"] == 0
    assert environment.stored[reseed.PROGRESS_KEY] == {}


def test_partial_pieces_result_caches_only_explicit_empty_and_failed_hashes(environment, monkeypatch):
    """部分 Pieces 结果只缓存明确空命中，失败指纹逐源记录并带 retry_at。"""
    from app.plugins.downloadmanagerlocal.service import iyuu_cache, pieces

    plugin = environment.plugin
    plugin._pieces_site_keys = ""
    task = reseed.start(plugin, "partial-pieces-result")
    execution = reseed.ReseedRun(plugin, task)
    execution.save = Mock()
    execution.wait_budget = Mock(return_value=True)
    site = {
        "id": 1,
        "name": "站点A",
        "url": "https://a.invalid/",
        "query_path": "/test/lookup",
        "passkey": "fixture-passkey",
        "interval": 1,
    }
    sources = [
        {"hash": f"{index:040x}", "source_binding": site["url"], "source_name": f"source-{index}.mkv"}
        for index in range(1, 4)
    ]
    fingerprints = {source["hash"]: f"{index + 100:040x}" for index, source in enumerate(sources)}
    matched_hash, empty_hash, failed_hash = (fingerprints[source["hash"]] for source in sources)
    class QueryMatches(dict):
        """保持命中映射行为，同时提供逐指纹业务结果分类。"""

        def __init__(self):
            super().__init__({matched_hash: [123]})
            self.empty_fingerprints = {empty_hash}
            self.failed_fingerprints = {failed_hash}
            self.failure_diagnostics = {failed_hash: {
                "reason_code": "site_business_error",
                "http_status": 200,
                "response_kind": "json_error",
                "business_code": "temporary_error",
            }}

    result = (QueryMatches(), 45, "")
    monkeypatch.setattr(reseed, "_pieces_cached", lambda *_args: False)
    monkeypatch.setattr(reseed, "_source_metadata", lambda _execution, _service, source, _row: {
        "pieces_hash": fingerprints[source["hash"]],
    })
    monkeypatch.setattr(reseed, "list_site_dicts", lambda: [site])
    monkeypatch.setattr(pieces, "query_site", lambda *_args: result)
    candidates = []
    monkeypatch.setattr(reseed, "_pieces_candidate", lambda _execution, _service, source, _metadata,
                        _site, torrent_id, _budget: candidates.append((source["hash"], torrent_id)) or True)

    reseed._query_pieces(
        execution,
        environment.service,
        sources,
        {source["hash"]: {} for source in sources},
        [site],
        {},
    )

    cache_prefix = hashlib.sha256(f"{site['id']}:{reseed.pieces_hash_url(site)}:{site['passkey']}".encode()).hexdigest()
    assert cache_prefix + empty_hash in execution.empty_matches
    assert cache_prefix + failed_hash not in execution.empty_matches
    assert cache_prefix + matched_hash not in execution.empty_matches
    failure_entry = iyuu_cache.failure_entry(plugin, reseed._pieces_key(site, sources[2]), site)
    assert failure_entry and failure_entry["retry_at"] is not None
    failure_rows = [row for row in execution.buffer if row["source_hash"] == sources[2]["hash"]]
    assert len(failure_rows) == 1
    assert failure_rows[0]["state"] == "failed"
    assert failure_rows[0]["reason_code"] == "site_business_error"
    assert failure_rows[0]["retry_at"] is not None
    assert candidates == [(sources[0]["hash"], 123)]
