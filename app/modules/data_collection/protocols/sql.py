"""
SQL协议客户端实现
支持从关系型数据库采集数据
"""

from typing import Optional, List, Dict, Any
from datetime import datetime

from app.modules.data_collection.protocols import BaseProtocolClient
from app.modules.data_collection.schemas import CollectionPoint, CollectionPointResult
from app.modules.data_collection.config import collection_config
from app.common.enums import DataQuality
from app.core.logging import get_logger

logger = get_logger(__name__)


class SqlClient(BaseProtocolClient):
    """SQL客户端"""
    
    def __init__(self, host: str, port: int = 5432, **kwargs):
        super().__init__(host, port, **kwargs)
        self.database = kwargs.get("database", "")
        self.username = kwargs.get("username", "")
        self.password = kwargs.get("password", "")
        self.driver = kwargs.get("driver", "postgresql")  # postgresql, mysql, mssql
        self.pool_size = kwargs.get("pool_size", collection_config.sql.pool_size)
        
        self._engine = None
        self._session_factory = None
    
    @property
    def connection_url(self) -> str:
        """构建连接URL"""
        if self.driver == "postgresql":
            return f"postgresql+asyncpg://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"
        elif self.driver == "mysql":
            return f"mysql+aiomysql://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"
        elif self.driver == "mssql":
            return f"mssql+aioodbc://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"
        else:
            raise ValueError(f"不支持的数据库驱动: {self.driver}")
    
    async def connect(self) -> bool:
        """建立连接"""
        try:
            from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
            
            self._engine = create_async_engine(
                self.connection_url,
                pool_size=self.pool_size,
                pool_pre_ping=True,
            )
            
            self._session_factory = async_sessionmaker(
                bind=self._engine,
                expire_on_commit=False,
            )
            
            async with self._engine.connect() as conn:
                await conn.execute("SELECT 1")
            
            self.connected = True
            logger.info(f"SQL连接成功: {self.host}:{self.port}/{self.database}")
            return True
            
        except Exception as e:
            logger.error(f"SQL连接失败: {e}")
            self.connected = False
            return False
    
    async def disconnect(self) -> bool:
        """断开连接"""
        try:
            if self._engine:
                await self._engine.dispose()
            self.connected = False
            logger.info(f"SQL连接已断开: {self.host}:{self.port}/{self.database}")
            return True
        except Exception as e:
            logger.error(f"SQL断开连接失败: {e}")
            return False
    
    async def read_point(self, point: CollectionPoint) -> CollectionPointResult:
        """读取单个点位"""
        timestamp = datetime.now()
        
        if not self.connected or not self._engine:
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message="SQL客户端未连接",
            )
        
        try:
            from sqlalchemy import text
            
            query_config = self._parse_address(point.address)
            query = query_config.get("query", point.address)
            params = query_config.get("params", {})
            
            async with self._engine.connect() as conn:
                result = await conn.execute(text(query), params)
                row = result.fetchone()
            
            if row is None:
                return CollectionPointResult(
                    point_id=point.point_id,
                    point_name=point.point_name,
                    value=None,
                    timestamp=timestamp,
                    quality=DataQuality.UNCERTAIN,
                    error_message="查询无结果",
                )
            
            raw_value = row[0] if len(row) == 1 else dict(row._mapping)
            
            processed_value = self._process_value(
                raw_value,
                point.data_type,
                point.scale_factor,
                point.offset,
            )
            
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=processed_value,
                raw_value=raw_value,
                timestamp=timestamp,
                quality=DataQuality.GOOD,
                unit=point.unit,
            )
            
        except Exception as e:
            logger.error(f"SQL读取点位失败 {point.point_id}: {e}")
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message=str(e),
            )
    
    async def execute_query(
        self, 
        query: str, 
        params: Optional[Dict] = None
    ) -> List[Dict]:
        """执行查询"""
        if not self.connected or not self._engine:
            raise RuntimeError("SQL客户端未连接")
        
        from sqlalchemy import text
        
        async with self._engine.connect() as conn:
            result = await conn.execute(text(query), params or {})
            rows = result.fetchall()
            columns = result.keys()
            return [dict(zip(columns, row)) for row in rows]
    
    async def test_connection(self) -> bool:
        """测试连接"""
        if not self.connected:
            return await self.connect()
        
        try:
            from sqlalchemy import text
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False
    
    def _parse_address(self, address: str) -> Dict:
        """解析地址配置
        支持两种格式：
        1. 直接SQL: SELECT value FROM sensors WHERE id = 'temp_01' ORDER BY timestamp DESC LIMIT 1
        2. JSON配置: {"query": "SELECT ...", "params": {"id": "temp_01"}}
        """
        import json
        
        if address.strip().startswith("{"):
            return json.loads(address)
        
        return {"query": address, "params": {}}
    
    def _process_value(
        self, 
        value: Any, 
        data_type: str,
        scale_factor: float = 1.0,
        offset: float = 0.0
    ) -> Any:
        """处理值"""
        if data_type == "bool":
            return bool(value)
        elif data_type == "int":
            return int(value)
        elif data_type == "float":
            return float(value) * scale_factor + offset
        elif data_type == "string":
            return str(value)
        return value
