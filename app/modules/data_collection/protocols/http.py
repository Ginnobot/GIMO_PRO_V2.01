"""
HTTP协议客户端实现
支持RESTful API数据采集
"""

from typing import Optional, Dict, Any
from datetime import datetime
import json

from app.modules.data_collection.protocols import BaseProtocolClient
from app.modules.data_collection.schemas import CollectionPoint, CollectionPointResult
from app.modules.data_collection.config import collection_config
from app.common.enums import DataQuality
from app.core.logging import get_logger

logger = get_logger(__name__)


class HttpClient(BaseProtocolClient):
    """HTTP客户端"""
    
    def __init__(self, host: str, port: int = 80, **kwargs):
        super().__init__(host, port, **kwargs)
        self.scheme = kwargs.get("scheme", "http")
        self.base_path = kwargs.get("base_path", "")
        self.timeout = kwargs.get("timeout", collection_config.http.default_timeout)
        self.headers = kwargs.get("headers", collection_config.http.headers.copy())
        self.auth_type = kwargs.get("auth_type")  # basic, bearer, api_key
        self.auth_token = kwargs.get("auth_token")
        self.username = kwargs.get("username")
        self.password = kwargs.get("password")
        
        self._session = None
    
    @property
    def base_url(self) -> str:
        """构建基础URL"""
        port_str = f":{self.port}" if self.port not in (80, 443) else ""
        return f"{self.scheme}://{self.host}{port_str}{self.base_path}"
    
    async def connect(self) -> bool:
        """建立连接（初始化HTTP Session）"""
        try:
            import httpx
            
            auth = None
            if self.auth_type == "basic" and self.username and self.password:
                auth = httpx.BasicAuth(self.username, self.password)
            
            headers = self.headers.copy()
            if self.auth_type == "bearer" and self.auth_token:
                headers["Authorization"] = f"Bearer {self.auth_token}"
            elif self.auth_type == "api_key" and self.auth_token:
                headers["X-API-Key"] = self.auth_token
            
            self._session = httpx.AsyncClient(
                base_url=self.base_url,
                headers=headers,
                auth=auth,
                timeout=self.timeout,
            )
            
            self.connected = True
            logger.info(f"HTTP客户端初始化成功: {self.base_url}")
            return True
            
        except Exception as e:
            logger.error(f"HTTP客户端初始化失败: {e}")
            self.connected = False
            return False
    
    async def disconnect(self) -> bool:
        """关闭连接"""
        try:
            if self._session:
                await self._session.aclose()
            self.connected = False
            logger.info(f"HTTP客户端已关闭: {self.base_url}")
            return True
        except Exception as e:
            logger.error(f"HTTP客户端关闭失败: {e}")
            return False
    
    async def read_point(self, point: CollectionPoint) -> CollectionPointResult:
        """读取单个点位"""
        timestamp = datetime.now()
        
        if not self.connected or not self._session:
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message="HTTP客户端未初始化",
            )
        
        try:
            request_config = self._parse_address(point.address)
            
            method = request_config.get("method", "GET").upper()
            path = request_config.get("path", "/")
            params = request_config.get("params", {})
            body = request_config.get("body")
            value_path = request_config.get("value_path", "")
            
            if method == "GET":
                response = await self._session.get(path, params=params)
            elif method == "POST":
                response = await self._session.post(path, json=body)
            else:
                raise ValueError(f"不支持的HTTP方法: {method}")
            
            response.raise_for_status()
            
            data = response.json()
            raw_value = self._extract_value(data, value_path)
            
            processed_value = self._process_value(
                raw_value, 
                point.data_type,
                point.scale_factor, 
                point.offset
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
            logger.error(f"HTTP读取点位失败 {point.point_id}: {e}")
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=None,
                timestamp=timestamp,
                quality=DataQuality.BAD,
                error_message=str(e),
            )
    
    async def test_connection(self) -> bool:
        """测试连接"""
        if not self.connected:
            result = await self.connect()
            if not result:
                return False
        
        try:
            response = await self._session.get("/")
            return response.status_code < 500
        except Exception:
            return False
    
    async def request(
        self,
        method: str,
        path: str,
        params: Optional[Dict] = None,
        json_data: Optional[Dict] = None,
        headers: Optional[Dict] = None,
    ) -> Dict:
        """通用HTTP请求"""
        if not self.connected or not self._session:
            raise RuntimeError("HTTP客户端未初始化")
        
        request_headers = self.headers.copy()
        if headers:
            request_headers.update(headers)
        
        response = await self._session.request(
            method=method,
            url=path,
            params=params,
            json=json_data,
            headers=request_headers,
        )
        response.raise_for_status()
        return response.json()
    
    def _parse_address(self, address: str) -> Dict:
        """解析地址配置
        支持两种格式：
        1. 简单路径: /api/data/temperature
        2. JSON配置: {"method": "GET", "path": "/api/data", "value_path": "data.temp"}
        """
        if address.startswith("{"):
            return json.loads(address)
        
        return {"method": "GET", "path": address, "value_path": ""}
    
    def _extract_value(self, data: Any, value_path: str) -> Any:
        """从响应数据中提取值
        value_path格式: data.sensors[0].value
        """
        if not value_path:
            return data
        
        current = data
        for key in value_path.split("."):
            if "[" in key:
                base_key = key[:key.index("[")]
                index = int(key[key.index("[") + 1:key.index("]")])
                current = current[base_key][index]
            else:
                current = current[key]
        
        return current
    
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
