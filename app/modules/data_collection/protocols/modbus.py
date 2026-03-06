"""
Modbus协议客户端实现
支持Modbus TCP和Modbus RTU
"""

from typing import Optional, Union
from datetime import datetime
import struct

from app.modules.data_collection.protocols import BaseProtocolClient
from app.modules.data_collection.schemas import CollectionPoint, CollectionPointResult
from app.modules.data_collection.config import collection_config
from app.common.enums import DataQuality
from app.core.logging import get_logger

logger = get_logger(__name__)


class ModbusTcpClient(BaseProtocolClient):
    """Modbus TCP客户端"""
    
    def __init__(self, host: str, port: int = 502, **kwargs):
        super().__init__(host, port, **kwargs)
        self.unit_id = kwargs.get("unit_id", collection_config.modbus.unit_id)
        self.byte_order = kwargs.get("byte_order", collection_config.modbus.byte_order)
        self.word_order = kwargs.get("word_order", collection_config.modbus.word_order)
        self._client = None
    
    async def connect(self) -> bool:
        """建立连接"""
        try:
            from pymodbus.client import AsyncModbusTcpClient
            
            self._client = AsyncModbusTcpClient(
                host=self.host,
                port=self.port,
                timeout=self.extra_params.get("timeout", 10),
            )
            await self._client.connect()
            self.connected = self._client.connected
            
            if self.connected:
                logger.info(f"Modbus TCP连接成功: {self.host}:{self.port}")
            return self.connected
            
        except Exception as e:
            logger.error(f"Modbus TCP连接失败: {e}")
            self.connected = False
            return False
    
    async def disconnect(self) -> bool:
        """断开连接"""
        try:
            if self._client:
                self._client.close()
            self.connected = False
            logger.info(f"Modbus TCP连接已断开: {self.host}:{self.port}")
            return True
        except Exception as e:
            logger.error(f"Modbus TCP断开连接失败: {e}")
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
                error_message="未连接到Modbus服务器",
            )
        
        try:
            address_info = self._parse_address(point.address)
            func_code = address_info["func_code"]
            register_addr = address_info["address"]
            count = address_info.get("count", 1)
            
            if func_code == 1:
                result = await self._client.read_coils(
                    register_addr, count, slave=self.unit_id
                )
            elif func_code == 2:
                result = await self._client.read_discrete_inputs(
                    register_addr, count, slave=self.unit_id
                )
            elif func_code == 3:
                result = await self._client.read_holding_registers(
                    register_addr, count, slave=self.unit_id
                )
            elif func_code == 4:
                result = await self._client.read_input_registers(
                    register_addr, count, slave=self.unit_id
                )
            else:
                raise ValueError(f"不支持的功能码: {func_code}")
            
            if result.isError():
                return CollectionPointResult(
                    point_id=point.point_id,
                    point_name=point.point_name,
                    value=None,
                    timestamp=timestamp,
                    quality=DataQuality.BAD,
                    error_message=str(result),
                )
            
            raw_value = result.registers if hasattr(result, "registers") else result.bits
            value = self._convert_value(raw_value, point.data_type, point.scale_factor, point.offset)
            
            return CollectionPointResult(
                point_id=point.point_id,
                point_name=point.point_name,
                value=value,
                raw_value=raw_value,
                timestamp=timestamp,
                quality=DataQuality.GOOD,
                unit=point.unit,
            )
            
        except Exception as e:
            logger.error(f"Modbus读取点位失败 {point.point_id}: {e}")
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
            return await self.connect()
        
        try:
            result = await self._client.read_holding_registers(0, 1, slave=self.unit_id)
            return not result.isError()
        except Exception:
            return False
    
    def _parse_address(self, address: str) -> dict:
        """解析地址字符串
        格式: FC:ADDR[:COUNT]  例如: 3:100:2
        FC: 功能码 (1=线圈, 2=离散输入, 3=保持寄存器, 4=输入寄存器)
        ADDR: 寄存器地址
        COUNT: 寄存器数量（可选，默认1）
        """
        parts = address.split(":")
        if len(parts) < 2:
            raise ValueError(f"无效的地址格式: {address}")
        
        return {
            "func_code": int(parts[0]),
            "address": int(parts[1]),
            "count": int(parts[2]) if len(parts) > 2 else 1,
        }
    
    def _convert_value(
        self, 
        raw_value: list, 
        data_type: str,
        scale_factor: float = 1.0,
        offset: float = 0.0
    ) -> Union[int, float, bool]:
        """转换原始值"""
        if data_type == "bool":
            return bool(raw_value[0])
        elif data_type == "int":
            value = raw_value[0]
        elif data_type == "float" and len(raw_value) >= 2:
            if self.byte_order == "big":
                value = struct.unpack(">f", struct.pack(">HH", raw_value[0], raw_value[1]))[0]
            else:
                value = struct.unpack("<f", struct.pack("<HH", raw_value[1], raw_value[0]))[0]
        else:
            value = raw_value[0]
        
        return float(value) * scale_factor + offset


class ModbusRtuClient(ModbusTcpClient):
    """Modbus RTU客户端（通过串口）"""
    
    def __init__(self, port: str, baudrate: int = 9600, **kwargs):
        self.serial_port = port
        self.baudrate = baudrate
        self.parity = kwargs.get("parity", "N")
        self.stopbits = kwargs.get("stopbits", 1)
        self.bytesize = kwargs.get("bytesize", 8)
        super().__init__(host="", port=0, **kwargs)
    
    async def connect(self) -> bool:
        """建立串口连接"""
        try:
            from pymodbus.client import AsyncModbusSerialClient
            
            self._client = AsyncModbusSerialClient(
                port=self.serial_port,
                baudrate=self.baudrate,
                parity=self.parity,
                stopbits=self.stopbits,
                bytesize=self.bytesize,
                timeout=self.extra_params.get("timeout", 10),
            )
            await self._client.connect()
            self.connected = self._client.connected
            
            if self.connected:
                logger.info(f"Modbus RTU连接成功: {self.serial_port}")
            return self.connected
            
        except Exception as e:
            logger.error(f"Modbus RTU连接失败: {e}")
            self.connected = False
            return False
