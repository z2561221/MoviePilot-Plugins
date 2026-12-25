"""保持列表存储合同的运行时 hash 索引，不持久化索引本身。"""

from collections import Counter
from copy import deepcopy


class IndexedCache(list):
    """缓存顺序、重复值和 JSON 格式不变，字符串成员查询使用计数索引。"""

    def __init__(self, values=()):
        super().__init__(values)
        self._counts = Counter(value for value in self if isinstance(value, str))

    def __contains__(self, value):
        return value in self._counts if isinstance(value, str) else super().__contains__(value)

    def _added(self, values):
        for value in values:
            if isinstance(value, str):
                self._counts[value] += 1

    def _removed(self, values):
        for value in values:
            if isinstance(value, str):
                self._counts[value] -= 1
                if self._counts[value] == 0:
                    del self._counts[value]

    def append(self, value):
        super().append(value)
        self._added((value,))

    def extend(self, values):
        values = list(values)
        super().extend(values)
        self._added(values)

    def insert(self, index, value):
        super().insert(index, value)
        self._added((value,))

    def __delitem__(self, key):
        old = self[key] if isinstance(key, slice) else [self[key]]
        super().__delitem__(key)
        self._removed(old)

    def __setitem__(self, key, value):
        old = self[key] if isinstance(key, slice) else [self[key]]
        new = list(value) if isinstance(key, slice) else [value]
        super().__setitem__(key, new if isinstance(key, slice) else value)
        self._removed(old)
        self._added(new)

    def pop(self, index=-1):
        value = super().pop(index)
        self._removed((value,))
        return value

    def remove(self, value):
        del self[self.index(value)]

    def clear(self):
        super().clear()
        self._counts.clear()

    def __iadd__(self, values):
        self.extend(values)
        return self

    def __imul__(self, count):
        super().__imul__(count)
        self._counts = Counter(value for value in self if isinstance(value, str))
        return self

    def __deepcopy__(self, memo):
        result = type(self)()
        memo[id(self)] = result
        result.extend(deepcopy(list(self), memo))
        return result


def ensure_iyuu_indexes(plugin):
    """配置替换后重新建索引，列表增删和到期切片自动维护当前索引。"""
    for name in ("_iyuu_error_caches", "_iyuu_permanent_error_caches", "_iyuu_success_caches"):
        values = getattr(plugin, name, None)
        if isinstance(values, list) and not isinstance(values, IndexedCache):
            setattr(plugin, name, IndexedCache(values))
