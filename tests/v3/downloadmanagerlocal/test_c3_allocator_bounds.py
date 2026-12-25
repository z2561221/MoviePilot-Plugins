"""大数额度的整数精度、硬上限和有界执行回归。"""

import sys
from contextlib import contextmanager

import pytest
from app.plugins.downloadmanagerlocal.model.upload_limit import UploadPool
from app.plugins.downloadmanagerlocal.service import upload_allocator as allocator


@contextmanager
def allocation_step_budget(maximum=10_000):
    """只计分配器执行行数，让旧版大残差循环及时报错。"""
    previous = sys.gettrace()
    steps = 0

    def trace(frame, event, _argument):
        nonlocal steps
        if event == "line" and frame.f_code.co_filename == allocator.__file__:
            steps += 1
            assert steps <= maximum, "额度分配超过有界执行步数"
        return trace

    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(previous)


@pytest.mark.parametrize(
    "total", [101, (1 << 100) - 3, (1 << 100) + 10_000_003],
)
def test_task_allocation_is_exact_and_bounded_for_large_integer_caps(total):
    """超过浮点精度的大额度仍应准确分完，并保持等权误差至多一。"""
    with allocation_step_budget():
        result = allocator.allocate_task_limits(total, {"a": None, "b": None}, cycle=1)

    assert sum(result.values()) == total
    assert abs(result["a"] - result["b"]) <= 1
    assert all(isinstance(value, int) and value >= 0 for value in result.values())


def test_large_task_allocation_respects_finite_demands_and_probe_budget():
    """小需求和探测任务满足后，大额余量一次性分给真实活跃任务。"""
    total = (1 << 100) + 10_000_003
    with allocation_step_budget():
        result = allocator.allocate_task_limits(
            total,
            {"finite": 7, "active": None, "probe": None, "idle": 0},
            cycle=2,
            probe_keys={"probe"},
        )

    assert result == {"finite": 7, "active": total - 15, "probe": 8, "idle": 0}


@pytest.mark.parametrize(
    "total", [101, (1 << 100) - 3, (1 << 100) + 10_000_003],
)
def test_shared_site_pool_never_rounds_above_an_integer_cap(total):
    """跨下载器同站点的大数上限不能被浮点取整突破。"""
    pools = [
        UploadPool("left", "QB", "A", ("a",), 0, None),
        UploadPool("right", "TR", "A", ("b",), 0, None),
    ]
    with allocation_step_budget():
        result = allocator.allocate_site_pools(
            pools, {"QB": total, "TR": total}, {"A": total},
        )

    assert sum(result.values()) == total
    assert abs(result["left"] - result["right"]) <= 1
    assert all(0 <= value <= total for value in result.values())


def test_large_pool_graph_preserves_downloader_site_and_demand_caps():
    """共享站点、单实例上限和有限需求同时存在时都不能超分。"""
    total = (1 << 100) + 10_000_003
    pools = [
        UploadPool("qb-a", "QB", "A", ("a",), 0, None),
        UploadPool("qb-b", "QB", "B", ("b",), 0, 7),
        UploadPool("tr-a", "TR", "A", ("c",), 0, None),
        UploadPool("tr-c", "TR", "C", ("d",), 0, None),
    ]
    with allocation_step_budget():
        result = allocator.allocate_site_pools(
            pools, {"QB": total, "TR": total},
            {"A": total - 11, "B": total, "C": total},
        )

    assert result["qb-b"] == 7
    assert result["qb-a"] + result["tr-a"] == total - 11
    assert result["qb-a"] + result["qb-b"] <= total
    assert result["tr-a"] + result["tr-c"] <= total
    assert all(isinstance(value, int) and value >= 0 for value in result.values())
