"""铺种运行态互斥与当前批次提交名额。"""

import threading

_INIT_LOCK = threading.Lock()


def task_lock(plugin):
    """获取当前插件实例任务锁。"""
    with _INIT_LOCK:
        if not hasattr(plugin, "_reseed_lock"):
            plugin._reseed_lock = threading.RLock()
        return plugin._reseed_lock


def reserve_submission(plugin, generation):
    """实际提交前登记本轮名额，旧入口和旧实例保留原有调用约定。"""
    execution = getattr(plugin, "_reseed_execution", None)
    if execution is None or getattr(plugin, "_reseed_worker", None) is not threading.current_thread():
        return True
    with task_lock(plugin):
        if execution.generation != generation or execution.stopped() or execution.limit_reached():
            return False
        execution.task["submission_count"] += 1
        execution.save()
        return True


def release_submission(plugin, generation):
    """明确拒绝后归还本轮名额，未知回执继续保留原预留。"""
    execution = getattr(plugin, "_reseed_execution", None)
    if execution is None or getattr(plugin, "_reseed_worker", None) is not threading.current_thread():
        return False
    with task_lock(plugin):
        if execution.generation != generation or execution.task["submission_count"] <= 0:
            return False
        execution.task["submission_count"] -= 1
        execution.save()
        return True
