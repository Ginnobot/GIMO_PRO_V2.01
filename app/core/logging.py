"""
日志管理模块
基于Loguru实现结构化日志
"""

import sys
import os
import io
from loguru import logger
from app.core.config import settings


def setup_logging():
    """配置日志系统"""
    logger.remove()
    # Windows 控制台默认 GBK，无法输出部分 Unicode 字符，改用 UTF-8 避免 UnicodeEncodeError
    if sys.platform == "win32":
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    
    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )
    
    if settings.LOG_FORMAT == "json":
        log_format = "{message}"
        logger.add(
            sys.stdout,
            format=log_format,
            level=settings.LOG_LEVEL,
            serialize=True,
        )
    else:
        logger.add(
            sys.stdout,
            format=log_format,
            level=settings.LOG_LEVEL,
            colorize=True,
        )
    
    log_dir = os.path.dirname(settings.LOG_FILE)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)
    
    logger.add(
        settings.LOG_FILE,
        format=log_format if settings.LOG_FORMAT != "json" else "{message}",
        level=settings.LOG_LEVEL,
        rotation="10 MB",
        retention="30 days",
        compression="gz",
        serialize=(settings.LOG_FORMAT == "json"),
    )


class LoggerAdapter:
    """日志适配器，提供模块级别的日志上下文"""
    
    def __init__(self, module_name: str):
        self.module_name = module_name
    
    def _log(self, level: str, message: str, **kwargs):
        """统一日志记录"""
        extra = {"module": self.module_name, **kwargs}
        getattr(logger.bind(**extra), level)(message)
    
    def debug(self, message: str, **kwargs):
        self._log("debug", message, **kwargs)
    
    def info(self, message: str, **kwargs):
        self._log("info", message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        self._log("warning", message, **kwargs)
    
    def error(self, message: str, **kwargs):
        self._log("error", message, **kwargs)
    
    def critical(self, message: str, **kwargs):
        self._log("critical", message, **kwargs)


def get_logger(module_name: str) -> LoggerAdapter:
    """获取模块日志适配器"""
    return LoggerAdapter(module_name)


__all__ = ["logger", "setup_logging", "get_logger", "LoggerAdapter"]
