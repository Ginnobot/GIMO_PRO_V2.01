"""
数据库连接管理
支持PostgreSQL和Redis
"""

from typing import AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import MetaData
import redis.asyncio as aioredis
from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """SQLAlchemy声明基类"""
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class DatabaseManager:
    """数据库连接管理器"""
    
    def __init__(self):
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker[AsyncSession]] = None
        self._redis: Optional[Redis] = None
    
    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            raise RuntimeError("数据库引擎未初始化，请先调用init_db()")
        return self._engine
    
    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is None:
            raise RuntimeError("会话工厂未初始化，请先调用init_db()")
        return self._session_factory
    
    @property
    def redis(self) -> Optional[Redis]:
        """获取Redis连接，可能为None（如果Redis不可用）"""
        return self._redis
    
    @property
    def redis_available(self) -> bool:
        """检查Redis是否可用"""
        return self._redis is not None
    
    async def init(self):
        """初始化数据库连接"""
        try:
            # 本地连接时禁用 SSL，避免部分环境下 "connection was closed" 错误
            connect_args = {}
            url = settings.DATABASE_URL
            if "localhost" in url or "127.0.0.1" in url:
                connect_args["ssl"] = False
            self._engine = create_async_engine(
                url,
                pool_size=settings.DATABASE_POOL_SIZE,
                max_overflow=settings.DATABASE_MAX_OVERFLOW,
                pool_pre_ping=True,
                echo=settings.APP_DEBUG,
                connect_args=connect_args if connect_args else {},
            )
            
            self._session_factory = async_sessionmaker(
                bind=self._engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
            
            logger.info("PostgreSQL连接已建立")
        except Exception as e:
            logger.warning(f"PostgreSQL连接失败: {e}，将使用内存模式")
            self._engine = None
            self._session_factory = None
        
        try:
            self._redis = await aioredis.from_url(
                settings.REDIS_URL,
                password=settings.REDIS_PASSWORD,
                encoding="utf-8",
                decode_responses=True,
            )
            await self._redis.ping()
            logger.info("Redis连接已建立")
        except Exception as e:
            logger.warning(f"Redis连接失败: {e}，将使用内存缓存")
            self._redis = None
    
    async def close(self):
        """关闭数据库连接"""
        if self._engine:
            await self._engine.dispose()
            logger.info("PostgreSQL连接已关闭")
        
        if self._redis:
            await self._redis.close()
            logger.info("Redis连接已关闭")
    
    async def create_tables(self):
        """创建所有数据表"""
        if self._engine:
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            logger.info("数据表已创建")


db_manager = DatabaseManager()


async def init_db():
    """初始化数据库"""
    await db_manager.init()


async def close_db():
    """关闭数据库连接"""
    await db_manager.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """获取数据库会话（依赖注入）"""
    if db_manager._session_factory is None:
        yield None
        return
    
    async with db_manager.session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_redis() -> Optional[Redis]:
    """获取Redis连接（依赖注入），可能为None"""
    return db_manager.redis


def is_redis_available() -> bool:
    """检查Redis是否可用"""
    return db_manager.redis_available


__all__ = [
    "Base",
    "db_manager",
    "init_db",
    "close_db",
    "get_db",
    "get_redis",
    "is_redis_available",
]
