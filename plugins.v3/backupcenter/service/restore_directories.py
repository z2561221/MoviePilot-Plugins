"""标准插件目录快照、同卷原子替换及失败回退。"""

import os
import shutil
import tempfile
import uuid
from collections.abc import Iterable
from pathlib import Path

from ..model.restore import RestoreServiceError
from .backup_service import BackupService


class RestoreDirectories:
    """为恢复门面保留目录操作入口，单个目录替换使用同卷暂存。"""

    @staticmethod
    def _replace_directory(source: Path, target: Path) -> None:
        """原子替换单目录，发布失败时立即恢复原目录。"""
        rollback = target.parent / f".{target.name}.pre-restore-{uuid.uuid4().hex[:8]}"
        if not target.exists():
            os.replace(source, target)
            return
        os.replace(target, rollback)
        try:
            os.replace(source, target)
        except Exception:
            os.replace(rollback, target)
            raise
        if rollback.is_symlink() or rollback.is_file():
            rollback.unlink(missing_ok=True)
        else:
            shutil.rmtree(rollback, ignore_errors=True)

    def _restore_plugin_files(self, payload_root: Path, plugin_ids: Iterable[str]) -> list[str]:
        """逐目标在同卷复制后发布，缺少备份目录时保留现场。"""
        restored = []
        for plugin_id in plugin_ids:
            source = payload_root / "files" / "plugins" / plugin_id
            if not source.is_dir():
                continue
            target = self.host.data_path(plugin_id)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=f".backupcenter-{plugin_id}-", dir=target.parent) as temporary:
                staged = Path(temporary) / plugin_id
                shutil.copytree(source, staged)
                self._replace_directory(staged, target)
            restored.append(plugin_id)
        return restored

    def _snapshot_plugin_files(self, plugin_ids: Iterable[str], snapshot_root: Path) -> dict[str, Path | None]:
        """保留目标目录存在性及一致性快照，供跨范围失败补偿。"""
        snapshot_root.mkdir(parents=True, exist_ok=True)
        snapshots = {}
        for plugin_id in plugin_ids:
            target = self.host.data_path(plugin_id)
            if target.is_symlink():
                raise RestoreServiceError(f"不允许恢复符号链接目录：{plugin_id}")
            if not target.is_dir():
                snapshots[plugin_id] = None
                continue
            snapshot = snapshot_root / plugin_id
            snapshot.mkdir()
            BackupService._copy_tree(target, snapshot)
            snapshots[plugin_id] = snapshot
        return snapshots

    def _rollback_plugin_files(self, snapshots: dict[str, Path | None]) -> None:
        """用同卷暂存恢复目录快照，清理原先不存在的目标。"""
        for plugin_id, snapshot in snapshots.items():
            target = self.host.data_path(plugin_id)
            if snapshot is not None and snapshot.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix=f".backupcenter-rollback-{plugin_id}-", dir=target.parent) as temporary:
                    staged = Path(temporary) / plugin_id
                    shutil.copytree(snapshot, staged)
                    self._replace_directory(staged, target)
            elif target.is_symlink() or target.is_file():
                target.unlink()
            elif target.is_dir():
                shutil.rmtree(target)
