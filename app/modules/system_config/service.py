"""
系统配置模块 - 服务层
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import time
import os

from app.modules.system_config.schemas import (
    SystemConfig,
    ConfigUpdate,
    User,
    UserCreate,
    LogEntry,
    SystemStatus,
)
from app.common.utils import generate_id
from app.core.config import settings
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)

_start_time = time.time()


class SystemConfigService:
    """系统配置服务"""
    
    def __init__(self):
        self.configs: Dict[str, SystemConfig] = {}
        self.users: Dict[str, User] = {}
        self._init_default_configs()
    
    def _init_default_configs(self):
        """初始化默认配置"""
        default_configs = [
            ("app_name", settings.APP_NAME, "string", "应用名称", True),
            ("app_version", settings.APP_VERSION, "string", "应用版本", True),
            ("log_level", settings.LOG_LEVEL, "string", "日志级别", False),
            ("max_concurrent_tasks", 10, "integer", "最大并发任务数", False),
            ("data_retention_days", 90, "integer", "数据保留天数", False),
            ("auto_backup_enabled", True, "boolean", "自动备份", False),
        ]
        
        for key, value, ctype, desc, readonly in default_configs:
            self.configs[key] = SystemConfig(
                config_key=key,
                config_value=value,
                config_type=ctype,
                description=desc,
                is_readonly=readonly,
            )
    
    async def get_config(self, config_key: str) -> SystemConfig:
        """获取配置"""
        if config_key not in self.configs:
            raise NotFoundError(f"配置不存在: {config_key}", resource="SystemConfig")
        return self.configs[config_key]
    
    async def list_configs(self) -> List[SystemConfig]:
        """获取所有配置"""
        return list(self.configs.values())
    
    async def update_config(self, update: ConfigUpdate) -> SystemConfig:
        """更新配置"""
        if update.config_key not in self.configs:
            raise NotFoundError(f"配置不存在: {update.config_key}", resource="SystemConfig")
        
        config = self.configs[update.config_key]
        if config.is_readonly:
            raise ValidationException(f"配置 {update.config_key} 为只读，不可修改")
        
        config.config_value = update.config_value
        config.updated_at = datetime.now()
        
        logger.info(f"配置已更新: {update.config_key} = {update.config_value}")
        return config
    
    async def create_user(self, user_data: UserCreate) -> User:
        """创建用户"""
        for user in self.users.values():
            if user.username == user_data.username:
                raise ValidationException(f"用户名已存在: {user_data.username}")
        
        user_id = generate_id("usr")
        user = User(
            user_id=user_id,
            username=user_data.username,
            email=user_data.email,
            role=user_data.role,
        )
        
        self.users[user_id] = user
        logger.info(f"用户已创建: {user_id}")
        return user
    
    async def get_user(self, user_id: str) -> User:
        """获取用户"""
        if user_id not in self.users:
            raise NotFoundError(f"用户不存在: {user_id}", resource="User")
        return self.users[user_id]
    
    async def list_users(self) -> List[User]:
        """获取所有用户"""
        return list(self.users.values())
    
    async def delete_user(self, user_id: str) -> bool:
        """删除用户"""
        if user_id not in self.users:
            raise NotFoundError(f"用户不存在: {user_id}", resource="User")
        
        del self.users[user_id]
        logger.info(f"用户已删除: {user_id}")
        return True
    
    async def get_system_status(self) -> SystemStatus:
        """获取系统状态"""
        uptime = time.time() - _start_time
        
        try:
            import psutil
            cpu_usage = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            memory_usage = memory.percent
            disk = psutil.disk_usage('/')
            disk_usage = disk.percent
        except ImportError:
            cpu_usage = 0
            memory_usage = 0
            disk_usage = 0
        
        active_tasks = 0
        try:
            from app.modules.data_collection.service import data_collection_service
            tasks = await data_collection_service.list_tasks()
            active_tasks = sum(1 for t in tasks if t.status.value == "running")
        except Exception:
            pass
        
        from app.core.database import db_manager
        db_connected = db_manager._engine is not None
        redis_connected = db_manager._redis is not None
        
        return SystemStatus(
            status="running",
            uptime_seconds=uptime,
            cpu_usage=cpu_usage,
            memory_usage=memory_usage,
            disk_usage=disk_usage,
            active_tasks=active_tasks,
            database_connected=db_connected,
            redis_connected=redis_connected,
        )
    
    async def get_recent_logs(
        self, 
        level: Optional[str] = None,
        module: Optional[str] = None,
        limit: int = 100,
    ) -> List[LogEntry]:
        """获取最近日志"""
        log_file = settings.LOG_FILE
        logs = []
        
        if os.path.exists(log_file):
            try:
                with open(log_file, "r", encoding="utf-8") as f:
                    lines = f.readlines()[-limit:]
                
                for line in lines:
                    try:
                        import json
                        data = json.loads(line)
                        
                        if level and data.get("level") != level:
                            continue
                        if module and module not in data.get("message", ""):
                            continue
                        
                        logs.append(LogEntry(
                            timestamp=datetime.fromisoformat(data.get("time", datetime.now().isoformat())),
                            level=data.get("level", "INFO"),
                            module=data.get("name", "unknown"),
                            message=data.get("message", ""),
                            details=data,
                        ))
                    except json.JSONDecodeError:
                        logs.append(LogEntry(
                            timestamp=datetime.now(),
                            level="INFO",
                            module="unknown",
                            message=line.strip(),
                        ))
            except Exception as e:
                logger.warning(f"读取日志文件失败: {e}")
        
        return logs


system_config_service = SystemConfigService()
