"""
全局异常定义
统一的异常处理机制
"""

from typing import Any, Optional, Dict


class AppException(Exception):
    """应用基础异常"""
    
    def __init__(
        self,
        message: str,
        code: str = "APP_ERROR",
        status_code: int = 500,
        detail: Optional[Any] = None,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.detail = detail
        super().__init__(message)


class ValidationException(AppException):
    """数据验证异常"""
    
    def __init__(self, message: str, errors: Optional[Dict] = None):
        self.errors = errors or {}
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=422,
            detail=errors,
        )


class NotFoundError(AppException):
    """资源未找到异常"""
    
    def __init__(self, message: str = "资源未找到", resource: Optional[str] = None):
        super().__init__(
            message=message,
            code="NOT_FOUND",
            status_code=404,
            detail={"resource": resource},
        )


class DatabaseError(AppException):
    """数据库操作异常"""
    
    def __init__(self, message: str = "数据库操作失败", detail: Optional[Any] = None):
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            status_code=500,
            detail=detail,
        )


class AuthenticationError(AppException):
    """认证失败异常"""
    
    def __init__(self, message: str = "认证失败"):
        super().__init__(
            message=message,
            code="AUTHENTICATION_ERROR",
            status_code=401,
        )


class PermissionDeniedError(AppException):
    """权限不足异常"""
    
    def __init__(self, message: str = "权限不足"):
        super().__init__(
            message=message,
            code="PERMISSION_DENIED",
            status_code=403,
        )


class ConfigurationError(AppException):
    """配置错误异常"""
    
    def __init__(self, message: str, config_key: Optional[str] = None):
        super().__init__(
            message=message,
            code="CONFIGURATION_ERROR",
            status_code=500,
            detail={"config_key": config_key},
        )


class TaskExecutionError(AppException):
    """任务执行异常"""
    
    def __init__(self, message: str, task_id: Optional[str] = None):
        super().__init__(
            message=message,
            code="TASK_EXECUTION_ERROR",
            status_code=500,
            detail={"task_id": task_id},
        )


class ModelError(AppException):
    """模型相关异常"""
    
    def __init__(self, message: str, model_name: Optional[str] = None):
        super().__init__(
            message=message,
            code="MODEL_ERROR",
            status_code=500,
            detail={"model_name": model_name},
        )


class ProtocolError(AppException):
    """协议通信异常"""
    
    def __init__(
        self, 
        message: str, 
        protocol: Optional[str] = None,
        detail: Optional[Any] = None
    ):
        super().__init__(
            message=message,
            code="PROTOCOL_ERROR",
            status_code=500,
            detail={"protocol": protocol, "error_detail": detail},
        )


class OptimizationError(AppException):
    """优化算法异常"""
    
    def __init__(self, message: str, algorithm: Optional[str] = None):
        super().__init__(
            message=message,
            code="OPTIMIZATION_ERROR",
            status_code=500,
            detail={"algorithm": algorithm},
        )
