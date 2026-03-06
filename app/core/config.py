"""
应用配置管理
基于Pydantic Settings，支持环境变量和配置文件
"""

from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    """应用全局配置"""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    
    # 应用基础配置
    APP_NAME: str = Field(default="能源数据分析平台", description="应用名称")
    APP_VERSION: str = Field(default="1.0.0", description="应用版本")
    APP_DEBUG: bool = Field(default=False, description="调试模式")
    APP_HOST: str = Field(default="0.0.0.0", description="服务主机")
    APP_PORT: int = Field(default=8000, description="服务端口")
    
    # 数据库配置
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:password@localhost:5432/energy_platform",
        description="数据库连接URL"
    )
    DATABASE_POOL_SIZE: int = Field(default=10, description="连接池大小")
    DATABASE_MAX_OVERFLOW: int = Field(default=20, description="最大溢出连接数")
    
    # Redis配置
    REDIS_URL: str = Field(default="redis://localhost:6379/0", description="Redis连接URL")
    REDIS_PASSWORD: Optional[str] = Field(default=None, description="Redis密码")
    
    # 安全配置
    SECRET_KEY: str = Field(
        default="dev-secret-key-change-in-production",
        description="密钥"
    )
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, description="Token过期时间(分钟)")
    ALGORITHM: str = Field(default="HS256", description="加密算法")
    
    # 日志配置
    LOG_LEVEL: str = Field(default="INFO", description="日志级别")
    LOG_FORMAT: str = Field(default="json", description="日志格式: json/text")
    LOG_FILE: str = Field(default="logs/app.log", description="日志文件路径")
    
    # 存储配置
    MODEL_STORAGE_PATH: str = Field(default="./models", description="模型存储路径")
    DATA_STORAGE_PATH: str = Field(default="./data", description="数据存储路径")
    
    # 任务队列配置
    CELERY_BROKER_URL: str = Field(
        default="redis://localhost:6379/1",
        description="Celery Broker URL"
    )
    CELERY_RESULT_BACKEND: str = Field(
        default="redis://localhost:6379/2",
        description="Celery Result Backend"
    )
    
    # 监控配置
    PROMETHEUS_ENABLED: bool = Field(default=True, description="是否启用Prometheus监控")
    PROMETHEUS_PORT: int = Field(default=9090, description="Prometheus端口")


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()


settings = get_settings()
