"""
OPC UA协议客户端实现
"""

from typing import Optional, List
from datetime import datetime

from app.modules.data_collection.protocols import BaseProtocolClient
from app.modules.data_collection.schemas import CollectionPoint, CollectionPointResult
from app.modules.data_collection.config import collection_config
from app.common.enums import DataQuality
from app.core.logging import get_logger

logger = get_logger(__name__)


class OpcUaClient(BaseProtocolClient):
    """OPC UA客户端"""
    
    def __init__(self, host: str, port: int = 4840, **kwargs):
        super().__init__(host, port, **kwargs)
        self.security_policy = kwargs.get(
            "security_policy", 
            collection_config.opc_ua.security_policy
        )
        self.security_mode = kwargs.get(
            "security_mode", 
            collection_config.opc_ua.security_mode
        )
        self.username = kwargs.get("username")
        self.password = kwargs.get("password")
        self._client = None
    
    @property
    def endpoint_url(self) -> str:
        """构建OPC UA端点URL"""
        return f"opc.tcp://{self.host}:{self.port}"
    
    async def connect(self) -> bool:
        """建立连接"""
        try:
            from asyncua import Client
            
            self._client = Client(url=self.endpoint_url)
            
            if self.username and self.password:
                self._client.set_user(self.username)
                self._client.set_password(self.password)
            
            await self._client.connect()
            self.connected = True
            logger.info(f"OPC UA连接成功: {self.endpoint_url}")
            return True
            
        except Exception as e:
            logger.error(f"OPC UA连接失败: {e}")
            self.connected = False
            return False
    
    async def disconnect(self) -> bool:
        """断开连接"""
        try:
            if self._client:
                await self._client.disconnect()
            self.connected = False
            logger.info(f"OPC UA连接已断开: {self.endpoint_url}")
            return True
        except Exception as e:
            logger.error(f"OPC UA断开连接失败: {e}")
            return False
    
    async def read_point(self, point: CollectionPoint) -> CollectionPointResult:
        """读取单个点位"""
        timestamp = datetime.now()
        
        if not self.connected or not self._client:
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message="未连接到OPC UA服务器",
            )
        
        try:
            node = self._client.get_node(point.address)
            value = await node.read_value()
            
            processed_value = self._process_value(
                value, 
                point.data_type,
                point.scale_factor, 
                point.offset
            )
            
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=processed_value,
                raw_value=value,
                timestamp=timestamp,
                quality=DataQuality.GOOD,
                unit=point.unit,
            )
            
        except Exception as e:
            logger.error(f"OPC UA读取点位失败 {point.point_id}: {e}")
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message=str(e),
            )
    
    async def read_points(self, points: List[CollectionPoint]) -> List[CollectionPointResult]:
        """批量读取点位"""
        if not self.connected or not self._client:
            return [
                CollectionPointResult(
                    point_id=p.point_id,
                    point_name=p.point_name,
                    value=None,
                    timestamp=datetime.now(),
                    quality=DataQuality.BAD,
                    error_message="未连接到OPC UA服务器",
                )
                for p in points
            ]
        
        results = []
        timestamp = datetime.now()
        
        try:
            nodes = [self._client.get_node(p.address) for p in points]
            values = await self._client.read_values(nodes)
            
            for point, value in zip(points, values):
                try:
                    processed_value = self._process_value(
                        value, 
                        point.data_type,
                        point.scale_factor, 
                        point.offset
                    )
                    results.append(CollectionPointResult(
                        point_id=point.point_id,
                        point_name=point.point_name,
                        value=processed_value,
                        raw_value=value,
                        timestamp=timestamp,
                        quality=DataQuality.GOOD,
                        unit=point.unit,
                    ))
                except Exception as e:
                    results.append(CollectionPointResult(
                        point_id=point.point_id,
                        point_name=point.point_name,
                        value=None,
                        timestamp=timestamp,
                        quality=DataQuality.BAD,
                        error_message=str(e),
                    ))
                    
        except Exception as e:
            logger.error(f"OPC UA批量读取失败: {e}")
            for point in points:
                results.append(CollectionPointResult(
                    point_id=point.point_id,
                    point_name=point.point_name,
                    value=None,
                    timestamp=timestamp,
                    quality=DataQuality.BAD,
                    error_message=str(e),
                ))
        
        return results
    
    async def test_connection(self) -> bool:
        """测试连接"""
        if not self.connected:
            return await self.connect()
        
        try:
            root = self._client.get_root_node()
            await root.read_browse_name()
            return True
        except Exception:
            return False
    
    async def browse_nodes(self, node_id: str = "i=84") -> List[dict]:
        """浏览节点"""
        if not self.connected or not self._client:
            return []
        
        try:
            node = self._client.get_node(node_id)
            children = await node.get_children()
            
            result = []
            for child in children:
                browse_name = await child.read_browse_name()
                result.append({
                    "node_id": child.nodeid.to_string(),
                    "browse_name": browse_name.Name,
                    "namespace": browse_name.NamespaceIndex,
                })
            return result
            
        except Exception as e:
            logger.error(f"浏览OPC UA节点失败: {e}")
            return []
    
    def _process_value(
        self, 
        value, 
        data_type: str,
        scale_factor: float = 1.0,
        offset: float = 0.0
    ):
        """处理原始值"""
        if value is None:
            return None
        
        if data_type == "bool":
            return bool(value)
        elif data_type == "int":
            return int(value)
        elif data_type == "float":
            return float(value) * scale_factor + offset
        elif data_type == "string":
            return str(value)
        else:
            try:
                return float(value) * scale_factor + offset
            except (ValueError, TypeError):
                return value
