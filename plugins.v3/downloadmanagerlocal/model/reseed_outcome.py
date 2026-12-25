"""为当前候选附带处理回执，保留旧调用方的布尔返回合同。"""

from contextlib import contextmanager
from contextvars import ContextVar

from ..utils.reseed_diagnostics import fields

_RESULT = ContextVar("downloadcenter_reseed_outcome", default=None)


@contextmanager
def capture():
    """隔离并发候选回执，离开后恢复原上下文。"""
    result = {}
    token = _RESULT.set(result)
    try:
        yield result
    finally:
        _RESULT.reset(token)


def rejected(state, message, stage, code, **diagnostics):
    """附带明确原因并维持 False 返回值。"""
    result = _RESULT.get()
    if result is not None:
        result.update(state=state, message=message, stage=stage, reason_code=code, **diagnostics)
        result.update(fields(result))
    return False
