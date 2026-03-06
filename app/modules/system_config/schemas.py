"""
系统配置模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class SystemConfig(BaseModel):
    """系统配置"""
    
    config_key: str = Field(..., description="配置键")
    config_value: Any = Field(..., description="配置值")
    config_type: str = Field(default="string", description="配置类型")
    description: Optional[str] = Field(None, description="描述")
    is_readonly: bool = Field(default=False, description="是否只读")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class ConfigUpdate(BaseModel):
    """配置更新请求"""
    
    config_key: str = Field(..., description="配置键")
    config_value: Any = Field(..., description="配置值")


class User(BaseModel):
    """用户信息"""
    
    user_id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")
    email: Optional[str] = Field(None, description="邮箱")
    role: str = Field(default="user", description="角色")
    is_active: bool = Field(default=True, description="是否激活")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    last_login: Optional[datetime] = Field(None, description="最后登录时间")


class UserCreate(BaseModel):
    """创建用户请求"""
    
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    email: Optional[str] = Field(None, description="邮箱")
    password: str = Field(..., min_length=6, description="密码")
    role: str = Field(default="user", description="角色")


class LogEntry(BaseModel):
    """日志条目"""
    
    timestamp: datetime = Field(..., description="时间戳")
    level: str = Field(..., description="日志级别")
    module: str = Field(..., description="模块")
    message: str = Field(..., description="消息")
    details: Optional[Dict[str, Any]] = Field(None, description="详情")


class SystemStatus(BaseModel):
    """系统状态"""
    
    status: str = Field(..., description="状态")
    uptime_seconds: float = Field(..., description="运行时长(秒)")
    cpu_usage: float = Field(..., description="CPU使用率(%)")
    memory_usage: float = Field(..., description="内存使用率(%)")
    disk_usage: float = Field(..., description="磁盘使用率(%)")
    active_tasks: int = Field(..., description="活跃任务数")
    database_connected: bool = Field(..., description="数据库连接状态")
    redis_connected: bool = Field(..., description="Redis连接状态")
