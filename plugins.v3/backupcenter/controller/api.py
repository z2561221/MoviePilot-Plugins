"""备份中心 Bearer API 路由与稳定响应契约。"""

from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from app.api.endpoints.plugin import verify_token
from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from ..model.api import (
    AutomaticBackupData,
    BackupConfigData,
    BackupDeleteData,
    BackupLogsData,
    BackupManifestData,
    BackupOverviewData,
    BackupVerificationData,
    CreateBackupRequest,
    EncryptionSecretRequest,
    EncryptionStatusData,
    RecoveryGuideData,
    RestoreLogicalData,
    RestoreLogicalRequest,
    RestorePreviewData,
)
from ..model.backup import ScopeError
from ..service.application_service import BackupApplicationService
from ..service.backup_service import BackupServiceError
from ..service.crypto_service import BackupCryptoError
from ..service.manifest_service import ManifestError
from ..service.restore_service import RestoreServiceError
from ..service.secret_service import SecretServiceError

ResultT = TypeVar("ResultT")


class BackupCenterApiError(Exception):
    """表示可以映射为稳定 HTTP 错误的 API 异常。"""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        """保存状态码、机器码和用户可读消息。"""
        self.status_code = int(status_code)
        self.code = str(code)
        self.message = str(message)
        super().__init__(self.message)

class BackupCenterApiController:
    """协调备份服务、恢复服务和 Bearer 权限边界。"""

    def __init__(self, plugin: Any) -> None:
        """绑定已初始化的备份中心插件实例。"""
        self.plugin = plugin
        self.application = getattr(plugin, "_application_service", None) or BackupApplicationService(plugin)

    @staticmethod
    def _require_superuser(token_payload: Any) -> None:
        """要求登录用户为超级用户，避免普通用户操作敏感备份。"""
        if bool(getattr(token_payload, "super_user", False)):
            return
        error = BackupCenterApiError(403, "superuser_required", "需要超级用户权限")
        raise HTTPException(status_code=error.status_code, detail=error.message)

    @staticmethod
    def _translate_error(error: Exception) -> BackupCenterApiError:
        """将内部错误映射为不泄露敏感路径和凭据的稳定错误。"""
        if isinstance(error, BackupCenterApiError):
            return error
        if isinstance(error, (ScopeError, ManifestError, BackupCryptoError, SecretServiceError)):
            return BackupCenterApiError(422, "invalid_request", str(error))
        if isinstance(error, RestoreServiceError):
            return BackupCenterApiError(409, "restore_blocked", str(error))
        if isinstance(error, BackupServiceError):
            return BackupCenterApiError(409, "backup_failed", str(error))
        return BackupCenterApiError(500, "backupcenter_error", "备份中心操作失败")

    def _run(
        self,
        callback: Callable[..., ResultT],
        *args: Any,
        **kwargs: Any,
    ) -> ResultT:
        """执行业务回调并把已知错误交给 V3 统一错误响应处理。"""
        try:
            return callback(*args, **kwargs)
        except Exception as error:
            mapped = self._translate_error(error)
            raise HTTPException(
                status_code=mapped.status_code,
                detail=mapped.message,
            ) from error

    def overview(self) -> dict[str, Any]:
        """返回备份中心概览、加密状态与备份摘要。"""
        return self.application.overview()

    def config(self) -> dict[str, Any]:
        """返回配置页所需的已保存配置和口令状态。"""
        result = dict(self.plugin._config or {})
        result["encryption_configured"] = self.plugin._secret_service.has_password()
        return result

    def run_automatic_backup(self) -> dict[str, Any]:
        """按当前周期备份配置立即执行一次自动备份。"""
        return self.plugin.run_automatic_backup()

    def create_backup(self, payload: CreateBackupRequest) -> dict[str, Any]:
        """创建 MoviePilot 范围或单插件范围的手动备份包。"""
        return self.application.create_backup(payload)

    def encryption_status(self) -> dict[str, Any]:
        """返回备份口令是否已经密文保存。"""
        return {"configured": self.plugin._secret_service.has_password()}

    def update_encryption_secret(
        self,
        payload: EncryptionSecretRequest,
    ) -> dict[str, Any]:
        """设置或清除密文保存的备份口令。"""
        action = payload.action
        if action == "clear":
            self.plugin._secret_service.clear_password()
        elif action == "set":
            self.plugin._secret_service.set_password(payload.password)
        else:
            raise BackupCenterApiError(422, "invalid_secret_action", "口令操作无效")
        return {"configured": self.plugin._secret_service.has_password()}

    def verify_backup(self, backup_id: str) -> dict[str, Any]:
        """验证备份外层文件的 SHA-256 清单。"""
        return self.application.verify_backup(backup_id)

    def delete_backup(self, backup_id: str) -> dict[str, Any]:
        """删除指定备份目录和索引记录。"""
        return self.application.delete_backup(backup_id)

    def operation_logs(self) -> dict[str, Any]:
        """返回最近的脱敏运行日志。"""
        logs = self.plugin._operation_log_service.list_logs()
        return {"logs": logs, "total": len(logs)}

    def preview_restore(self, backup_id: str) -> dict[str, Any]:
        """返回无需解密负载的恢复预检信息。"""
        return self.application.preview_restore(backup_id)

    def restore_logical(self, payload: RestoreLogicalRequest) -> dict[str, Any]:
        """执行受限的在线选择性恢复。"""
        return self.application.restore_logical(payload)

    def read_guide(self, backup_id: str) -> dict[str, Any]:
        """读取公开离线恢复教程。"""
        return self.application.read_guide(backup_id)

    def export_backup(self, backup_id: str) -> FileResponse:
        """导出包含教程、工具、公开摘要和备份负载的完整 ZIP。"""
        archive_path, download_name = self.application.create_export_archive(
            backup_id
        )
        return FileResponse(
            path=archive_path,
            filename=download_name,
            media_type="application/zip",
            background=BackgroundTask(archive_path.unlink, missing_ok=True),
        )

    def endpoint_overview(
        self, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> BackupOverviewData:
        """FastAPI 备份概览入口。"""
        self._require_superuser(token_payload)
        return self._run(self.overview)

    def endpoint_create_backup(
        self,
        payload: CreateBackupRequest,
        token_payload: Annotated[Any, Depends(verify_token)],
    ) -> BackupManifestData:
        """FastAPI 创建备份入口。"""
        self._require_superuser(token_payload)
        return self._run(self.create_backup, payload)

    def endpoint_config(
        self, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> BackupConfigData:
        """FastAPI 配置页读取入口。"""
        self._require_superuser(token_payload)
        return self._run(self.config)

    def endpoint_run_automatic_backup(
        self, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> AutomaticBackupData:
        """FastAPI 立即执行自动备份入口。"""
        self._require_superuser(token_payload)
        return self._run(self.run_automatic_backup)

    def endpoint_encryption_status(
        self, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> EncryptionStatusData:
        """FastAPI 备份口令状态入口。"""
        self._require_superuser(token_payload)
        return self._run(self.encryption_status)

    def endpoint_operation_logs(
        self, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> BackupLogsData:
        """FastAPI 运行日志查询入口。"""
        self._require_superuser(token_payload)
        return self._run(self.operation_logs)

    def endpoint_update_encryption_secret(
        self,
        payload: EncryptionSecretRequest,
        token_payload: Annotated[Any, Depends(verify_token)],
    ) -> EncryptionStatusData:
        """FastAPI 设置或清除备份口令入口。"""
        self._require_superuser(token_payload)
        return self._run(self.update_encryption_secret, payload)

    def endpoint_verify_backup(
        self, backup_id: str, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> BackupVerificationData:
        """FastAPI 校验备份入口。"""
        self._require_superuser(token_payload)
        return self._run(self.verify_backup, backup_id)

    def endpoint_delete_backup(
        self, backup_id: str, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> BackupDeleteData:
        """FastAPI 删除备份入口。"""
        self._require_superuser(token_payload)
        return self._run(self.delete_backup, backup_id)

    def endpoint_preview_restore(
        self, backup_id: str, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> RestorePreviewData:
        """FastAPI 恢复预检入口。"""
        self._require_superuser(token_payload)
        return self._run(self.preview_restore, backup_id)

    def endpoint_restore_logical(
        self,
        payload: RestoreLogicalRequest,
        token_payload: Annotated[Any, Depends(verify_token)],
    ) -> RestoreLogicalData:
        """FastAPI 在线选择性恢复入口。"""
        self._require_superuser(token_payload)
        return self._run(self.restore_logical, payload)

    def endpoint_read_guide(
        self, backup_id: str, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> RecoveryGuideData:
        """FastAPI 读取离线教程入口。"""
        self._require_superuser(token_payload)
        return self._run(self.read_guide, backup_id)

    def endpoint_export_backup(
        self, backup_id: str, token_payload: Annotated[Any, Depends(verify_token)]
    ) -> FileResponse:
        """FastAPI 完整备份包导出入口。"""
        self._require_superuser(token_payload)
        try:
            return self.export_backup(backup_id)
        except Exception as error:
            mapped = self._translate_error(error)
            raise HTTPException(
                status_code=mapped.status_code,
                detail=mapped.message,
            ) from error


def build_api_routes(plugin: Any) -> list[dict[str, Any]]:
    """构建供联邦 UI 使用的 Bearer API 路由。"""
    controller = BackupCenterApiController(plugin)
    plugin._api_controller = controller
    specs = [
        ("/overview", controller.endpoint_overview, ["GET"], "获取备份中心概览", BackupOverviewData),
        ("/config", controller.endpoint_config, ["GET"], "读取备份中心配置", BackupConfigData),
        ("/logs", controller.endpoint_operation_logs, ["GET"], "读取备份中心运行日志", BackupLogsData),
        ("/run", controller.endpoint_run_automatic_backup, ["POST"], "立即执行一次自动备份", AutomaticBackupData),
        ("/backups", controller.endpoint_create_backup, ["POST"], "创建可选加密备份", BackupManifestData),
        ("/encryption/status", controller.endpoint_encryption_status, ["GET"], "读取备份口令状态", EncryptionStatusData),
        ("/encryption/secret", controller.endpoint_update_encryption_secret, ["POST"], "设置备份加密口令", EncryptionStatusData),
        ("/backups/{backup_id}/verify", controller.endpoint_verify_backup, ["GET"], "校验备份", BackupVerificationData),
        ("/backups/{backup_id}/delete", controller.endpoint_delete_backup, ["POST"], "删除备份", BackupDeleteData),
        ("/backups/{backup_id}/preview", controller.endpoint_preview_restore, ["GET"], "预检恢复", RestorePreviewData),
        ("/backups/{backup_id}/guide", controller.endpoint_read_guide, ["GET"], "读取离线恢复教程", RecoveryGuideData),
        ("/backups/{backup_id}/export", controller.endpoint_export_backup, ["GET"], "导出完整离线恢复包", None),
        ("/restore/logical", controller.endpoint_restore_logical, ["POST"], "执行选择性恢复", RestoreLogicalData),
    ]
    routes: list[dict[str, Any]] = []
    for path, endpoint, methods, summary, response_model in specs:
        route: dict[str, Any] = {
            "path": path,
            "endpoint": endpoint,
            "methods": methods,
            "auth": "bear",
            "summary": summary,
            "response_model": response_model,
        }
        if response_model is None:
            route["response_class"] = FileResponse
            route["responses"] = {
                200: {
                    "description": "完整离线恢复包",
                    "content": {"application/zip": {}},
                }
            }
        routes.append(route)
    return routes
