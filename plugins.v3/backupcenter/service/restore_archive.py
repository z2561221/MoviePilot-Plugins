"""备份负载校验、解密与安全解包，保持旧门面可调用的路径入口。"""

import shutil
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

from ..model.restore import RestoreServiceError
from .crypto_service import BackupCryptoError, CryptoService
from .manifest_service import ManifestError, ManifestService


class RestoreArchive:
    """为恢复事务提供有作用域的临时负载，不保留跨请求解析缓存。"""

    _max_zip_members = 100_000
    _max_zip_uncompressed_bytes = 20 * 1024 * 1024 * 1024

    @staticmethod
    def _safe_zip_path(name: str) -> Path:
        """拒绝 ZIP 中的绝对路径、盘符、反斜杠与父目录穿越。"""
        if "\\" in name or ":" in name:
            raise RestoreServiceError("备份负载包含不安全路径")
        value = PurePosixPath(name)
        if value.is_absolute() or ".." in value.parts or not value.parts:
            raise RestoreServiceError("备份负载包含不安全路径")
        return Path(*value.parts)

    @classmethod
    def _validate_zip_members(cls, members: Iterable[zipfile.ZipInfo]) -> None:
        """限制成员数量、重复路径和总展开大小，阻断资源耗尽负载。"""
        members = list(members)
        if len(members) > cls._max_zip_members:
            raise RestoreServiceError("备份负载条目数量超过限制")
        total_size = 0
        names: set[str] = set()
        for item in members:
            if item.filename in names:
                raise RestoreServiceError("备份负载包含重复路径")
            names.add(item.filename)
            if item.file_size < 0:
                raise RestoreServiceError("备份负载大小无效")
            total_size += item.file_size
            if total_size > cls._max_zip_uncompressed_bytes:
                raise RestoreServiceError("备份负载展开大小超过限制")

    def _extract_payload(self, backup_path: Path, root: Path, encryption: dict, password: str) -> None:
        """取得明文 ZIP 并逐成员安全展开，不使用未经校验的批量解压。"""
        payload_zip = root / "payload.zip"
        if encryption.get("enabled"):
            if not password:
                raise RestoreServiceError("加密备份需要口令")
            CryptoService.decrypt_file(backup_path / "payload.enc", payload_zip, password, encryption)
        else:
            shutil.copy2(backup_path / "payload.zip", payload_zip)
        with zipfile.ZipFile(payload_zip) as archive:
            members = archive.infolist()
            self._validate_zip_members(members)
            for item in members:
                target = root / self._safe_zip_path(item.filename)
                if item.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)

    @contextmanager
    def _payload_directory(self, backup_id: Any, public_manifest: dict, password: Any = None) -> Iterator[Path]:
        """校验并按需解密负载，退出作用域时清理所有临时文件。"""
        backup_path = self.backup_service.get_backup_path(backup_id)
        ManifestService.verify_checksums(backup_path)
        with tempfile.TemporaryDirectory(prefix=".restore-", dir=self.backup_service.get_backup_root()) as temporary:
            root = Path(temporary)
            try:
                encryption = public_manifest.get("encryption") or {}
                restore_password = str(password or self.plugin.get_stored_backup_password() or "") if encryption.get("enabled") else ""
                self._extract_payload(backup_path, root, encryption, restore_password)
            except BackupCryptoError as error:
                raise RestoreServiceError(str(error)) from error
            except RestoreServiceError:
                raise
            except (OSError, zipfile.BadZipFile, ManifestError) as error:
                raise RestoreServiceError("无法读取备份负载") from error
            payload_root = root / "payload"
            if not payload_root.is_dir():
                raise RestoreServiceError("备份负载缺少 payload 目录")
            yield payload_root
