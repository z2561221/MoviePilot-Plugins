"""Transmission 上传单位、真实库参数和恢复合同回归。"""

import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.plugins.downloadmanagerlocal.adapter import upload_limit as adapter
from app.plugins.downloadmanagerlocal.service import upload_limiter as limiter
from transmission_rpc import Client, Torrent
from transmission_rpc.session import Session

_SERVICE_FIXTURES = runpy.run_path(
    str(Path(__file__).with_name("test_upload_limiter_service.py")),
)
_HASH = "a" * 40


class MemoryTransmission:
    """使用真实 Client 编码 RPC 参数，仅以本地字典代替网络。"""

    change_torrent = Client.change_torrent
    set_session = Client.set_session

    def __init__(self, torrents=None):
        self.session = {
            "speed-limit-up": 55,
            "speed-limit-up-enabled": False,
            "alt-speed-up": 80,
            "alt-speed-enabled": True,
            "speed-limit-down": 999,
            "speed-limit-down-enabled": True,
            "units": {"speed-bytes": 1000},
        }
        self.torrents = list(torrents or [])
        self.calls = []
        self.arguments = []
        self.fail_torrent_write = False

    def _rpc_version_warning(self, *_args, **_kwargs):
        """测试 daemon 支持本批用到的 RPC 字段。"""

    def _request(self, method, arguments=None, ids=None, *_args, **_kwargs):
        kind = str(getattr(method, "value", method))
        payload = dict(arguments or {})
        self.calls.append((kind, payload, ids))
        if kind == "session-set":
            self.session.update(payload)
        elif kind == "torrent-set":
            if self.fail_torrent_write:
                raise RuntimeError("simulated write failure")
            targets = {ids} if isinstance(ids, str) else set(ids or [])
            for torrent in self.torrents:
                if torrent["hashString"] in targets or torrent["id"] in targets:
                    torrent.update(payload)
        return {}

    def get_session(self):
        return Session(fields=dict(self.session))

    def get_torrents(self, ids=None, arguments=None):
        self.arguments.append(tuple(arguments or ()))
        targets = {ids} if isinstance(ids, str) else set(ids or [])
        rows = [row for row in self.torrents if not targets or row["hashString"] in targets]
        return [Torrent(fields={
            key: value for key, value in row.items()
            if arguments is None or key in arguments
        }) for row in rows]


def tr_row(*, torrent_hash=_HASH, honors=False):
    """真实 Torrent 使用 camelCase 原始响应字段。"""
    return {
        "id": 1, "hashString": torrent_hash, "name": "Selected seed", "status": 6,
        "labels": [], "totalSize": 4096, "percentDone": 1.0, "leftUntilDone": 0,
        "addedDate": 100, "doneDate": 120, "downloadDir": "/downloads",
        "rateUpload": 500, "peersConnected": 1, "peersGettingFromUs": 1,
        "uploadLimit": 25, "uploadLimited": False, "honorsSessionLimits": honors,
    }


def test_transmission_reads_decimal_global_limits_and_restores_both_modes():
    """55 KB/s 是 55000 B/s，恢复必须精确写回原始的 55 和 80。"""
    client = MemoryTransmission()
    instance = SimpleNamespace(trc=client)
    original = adapter.read_global_upload_settings(instance, "transmission")

    assert original.upload_limit_bps == 55_000
    assert original.alternate_upload_limit_bps == 80_000
    assert original.upload_enabled is False
    assert original.alternate_upload_enabled is True

    serialized = adapter.global_settings_to_dict(original)
    restored = adapter.restore_global_upload_settings(
        instance, "transmission",
        adapter.global_settings_from_dict(serialized, "transmission"),
    )

    assert restored == original
    assert client.session["speed-limit-up"] == 55
    assert client.session["alt-speed-up"] == 80
    assert client.session["speed-limit-down"] == 999


@pytest.mark.parametrize("limit_kib", [1, 100, 125])
def test_transmission_global_write_matches_quantized_decimal_readback(limit_kib):
    """KiB 配额向下换算到 daemon 的整数 KB，回读与期望应一致。"""
    client = MemoryTransmission()
    instance = SimpleNamespace(trc=client)
    applied = adapter.write_global_upload_limit(instance, "transmission", limit_kib)
    rpc_limit = limit_kib * 1024 // 1000

    assert client.session["speed-limit-up"] == rpc_limit
    assert client.session["alt-speed-up"] == rpc_limit
    assert client.session["speed-limit-up-enabled"] is True
    assert applied.upload_limit_bps == rpc_limit * 1000
    assert adapter.global_settings_equal(
        applied, adapter.expected_global_upload_settings("transmission", limit_kib),
    )
    assert adapter.global_settings_equal(
        applied, adapter.read_global_upload_settings(instance, "transmission"),
    )


@pytest.mark.parametrize("limit_kib", [0, 1, 100, 125])
def test_transmission_task_write_uses_decimal_limit_and_enforces_session(limit_kib):
    """单种也使用同一换算，且明确参与 session 的合计限速。"""
    client = MemoryTransmission([tr_row()])
    instance = SimpleNamespace(trc=client)
    applied = adapter.write_torrent_upload_limit(instance, "transmission", _HASH, limit_kib)
    rpc_limit = limit_kib * 1024 // 1000

    assert client.torrents[0]["uploadLimit"] == rpc_limit
    assert client.torrents[0]["uploadLimited"] is True
    assert client.torrents[0]["honorsSessionLimits"] is True
    assert applied.limit_bps == rpc_limit * 1000
    current = adapter.normalize_upload_torrent(
        Torrent(fields=dict(client.torrents[0])), "TR", "transmission",
    )
    assert adapter.torrent_settings_equal(applied, current.upload_settings)
    assert adapter.torrent_settings_equal(
        applied, adapter.expected_torrent_upload_settings("transmission", limit_kib),
    )


def test_transmission_query_and_serialization_preserve_session_exemption():
    """继承开关与原限额同存同恢复，使用真实 Torrent 验证字段查询。"""
    client = MemoryTransmission([tr_row(honors=False)])
    instance = SimpleNamespace(trc=client)
    items, error = adapter.list_upload_torrents(instance, "TR", "transmission")

    assert not error
    assert "honorsSessionLimits" in client.arguments[-1]
    original = items[0].upload_settings
    assert original.limit_bps == 25_000
    assert original.honors_session_limits is False
    serialized = adapter.settings_to_dict(original)

    adapter.write_torrent_upload_limit(instance, "transmission", _HASH, 100)
    adapter.restore_torrent_upload_settings(
        instance, "transmission", _HASH, adapter.settings_from_dict(serialized),
    )

    assert client.torrents[0]["uploadLimit"] == 25
    assert client.torrents[0]["uploadLimited"] is False
    assert client.torrents[0]["honorsSessionLimits"] is False


def test_legacy_transmission_global_restore_preserves_original_daemon_numbers():
    """旧字典以 1024 编码 daemon 数字，升级后也应恢复 55/80。"""
    client = MemoryTransmission()
    legacy = {
        "upload_limit_bps": 55 * 1024, "upload_enabled": False,
        "alternate_upload_limit_bps": 80 * 1024, "alternate_upload_enabled": True,
    }

    adapter.restore_global_upload_settings(
        SimpleNamespace(trc=client), "transmission",
        adapter.global_settings_from_dict(legacy, "transmission"),
    )

    assert client.session["speed-limit-up"] == 55
    assert client.session["alt-speed-up"] == 80


def test_legacy_transmission_task_restore_keeps_unknown_session_flag():
    """旧恢复记录未记录继承开关，恢复原限额时保留当前开关。"""
    client = MemoryTransmission([tr_row(honors=True)])
    legacy = adapter.settings_from_dict({"limit_bps": 25 * 1024, "enabled": False})

    adapter.restore_torrent_upload_settings(
        SimpleNamespace(trc=client), "transmission", _HASH, legacy,
    )

    assert client.torrents[0]["uploadLimit"] == 25
    assert client.torrents[0]["honorsSessionLimits"] is True


def test_downloader_only_cycle_constrains_exempt_tasks_and_restores_after_reload():
    """无站点策略的任务也须参与合计上限，重载后能够恢复原始豁免。"""
    client = MemoryTransmission([tr_row(honors=False)])
    services = {"TR": SimpleNamespace(type="transmission", instance=SimpleNamespace(trc=client))}
    plugin = _SERVICE_FIXTURES["FakePlugin"](services, ["TR"], {"TR": 100}, {})

    result = limiter.run_upload_limit_cycle(plugin, now=1000)

    assert not result["errors"]
    assert client.torrents[0]["honorsSessionLimits"] is True
    plugin._upload_limit_state = None
    plugin._upload_limit_enabled = False
    restored = limiter.restore_upload_limits(plugin)

    assert restored["code"] == 0
    assert client.torrents[0]["honorsSessionLimits"] is False
    assert client.torrents[0]["uploadLimit"] == 25


def test_transmission_exemption_write_failure_is_visible_to_the_cycle():
    """继承约束写入失败必须向调用层报告，以保留后续恢复和重试依据。"""
    client = MemoryTransmission([tr_row(honors=False)])
    client.fail_torrent_write = True
    services = {"TR": SimpleNamespace(type="transmission", instance=SimpleNamespace(trc=client))}
    plugin = _SERVICE_FIXTURES["FakePlugin"](services, ["TR"], {"TR": 100}, {})

    result = limiter.run_upload_limit_cycle(plugin, now=1000)

    assert result["errors"]
    assert client.torrents[0]["honorsSessionLimits"] is False
