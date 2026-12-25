"""后台停止先发全部信号，再共用总等待预算。"""

import threading
from collections import Counter
from types import SimpleNamespace

from app.plugins.downloadmanagerlocal.service import lifecycle


def test_all_stop_signals_precede_shared_join_budget(monkeypatch):
    clock, signals, joins, calls = [0.0], [], [], Counter()
    monkeypatch.setattr(lifecycle, "monotonic", lambda: clock[0])
    worker_names = ("stop_sync_delete", "stop_seed_recheck_worker", "stop_upload_limit_worker", "stop_speed_monitor_worker")

    def make_stop(name):
        def stop(plugin, join_timeout=10.0):
            assert plugin._event.is_set()
            calls[name] += 1
            if calls[name] == 1:
                assert join_timeout == 0
                signals.append(name)
            else:
                assert signals == list(worker_names)
                joins.append(join_timeout)
                clock[0] += min(4.0, join_timeout)
            return True
        return stop

    for name in worker_names:
        monkeypatch.setattr(lifecycle, name, make_stop(name))
    for name in ("stop_tag_completion_task", "stop_auto_delete", "clear_transfer_schedule", "stop_speed_monitor_runtime"):
        monkeypatch.setattr(lifecycle, name, lambda _: None)
    monkeypatch.setattr(lifecycle.reseed, "stop", lambda _: None)
    plugin = SimpleNamespace(_event=threading.Event(), _transfer_stop_generation=0, _scheduler=None)
    lifecycle.stop_plugin_service(plugin)
    assert joins == [10.0, 6.0, 2.0, 0.0]
    assert clock[0] == 10.0 and plugin._transfer_stop_generation == 1
