"""
数据采集模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum


class ProtocolType(str, Enum):
    """协议类型"""
    MQTT = "mqtt"
    MODBUS_TCP = "modbus_tcp"
    MODBUS_RTU = "modbus_rtu"
    OPC_UA = "opc_ua"
    HTTP = "http"
    SQL = "sql"


class DataQuality(str, Enum):
    """数据质量"""
    GOOD = "good"
    BAD = "bad"
    UNCERTAIN = "uncertain"


class CollectionStatus(str, Enum):
    """采集状态"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    STOPPED = "stopped"


# ==================== 协议插件相关 ====================

class MqttConfig(BaseModel):
    """MQTT协议配置"""
    broker_host: str = Field(..., description="MQTT Broker地址")
    broker_port: int = Field(default=1883, description="端口")
    username: Optional[str] = Field(None, description="用户名")
    password: Optional[str] = Field(None, description="密码")
    client_id: Optional[str] = Field(None, description="客户端ID")
    topics: List[str] = Field(..., description="订阅主题列表")
    qos: int = Field(default=1, description="QoS级别")
    keepalive: int = Field(default=60, description="心跳间隔(秒)")
    clean_session: bool = Field(default=True, description="清除会话")
    use_tls: bool = Field(default=False, description="使用TLS")


class ProtocolConfig(BaseModel):
    """协议配置(通用)"""
    protocol_type: ProtocolType = Field(..., description="协议类型")
    mqtt_config: Optional[MqttConfig] = Field(None, description="MQTT配置")
    connection_params: Optional[Dict[str, Any]] = Field(None, description="其他协议连接参数")


class RawDataPoint(BaseModel):
    """原始采集数据点"""
    topic: str = Field(..., description="数据来源主题/地址")
    payload: Union[str, bytes, Dict] = Field(..., description="原始载荷")
    timestamp: datetime = Field(default_factory=datetime.now, description="接收时间戳")
    protocol: ProtocolType = Field(..., description="协议类型")


# ==================== 数据解析相关 ====================

class DerivedParameter(BaseModel):
    """衍生参数定义"""
    name: str = Field(..., description="参数名称")
    expression: str = Field(..., description="计算表达式")
    unit: Optional[str] = Field(None, description="单位")
    description: Optional[str] = Field(None, description="描述")


class ParseRule(BaseModel):
    """解析规则"""
    rule_id: str = Field(..., description="规则ID")
    topic_pattern: str = Field(..., description="主题匹配模式")
    json_paths: Dict[str, str] = Field(..., description="JSON路径映射 {字段名: JSON路径}")
    data_types: Dict[str, str] = Field(default_factory=dict, description="数据类型 {字段名: 类型}")
    derived_params: List[DerivedParameter] = Field(default_factory=list, description="衍生参数")
    timestamp_field: Optional[str] = Field(None, description="时间戳字段")
    device_id_field: Optional[str] = Field(None, description="设备ID字段")


class ParsedRecord(BaseModel):
    """解析后的表格化记录"""
    record_id: str = Field(..., description="记录ID")
    device_id: str = Field(..., description="设备ID")
    timestamp: datetime = Field(..., description="数据时间戳")
    receive_time: datetime = Field(default_factory=datetime.now, description="接收时间")
    source_topic: str = Field(..., description="来源主题")
    fields: Dict[str, Any] = Field(..., description="字段值")
    derived_fields: Dict[str, Any] = Field(default_factory=dict, description="衍生字段值")
    quality: DataQuality = Field(default=DataQuality.GOOD, description="数据质量")
    raw_payload: Optional[str] = Field(None, description="原始载荷(可选保留)")


# ==================== 数据存储相关 ====================

class StorageConfig(BaseModel):
    """存储配置"""
    storage_type: str = Field(default="database", description="存储类型: database/file/memory")
    table_name: str = Field(default="collected_data", description="数据表名")
    batch_size: int = Field(default=100, description="批量写入大小")
    flush_interval: float = Field(default=5.0, description="刷新间隔(秒)")
    retention_days: int = Field(default=90, description="数据保留天数")
    enable_compression: bool = Field(default=False, description="启用压缩")


class StoredRecord(BaseModel):
    """已存储的记录"""
    id: int = Field(..., description="存储ID")
    record_id: str = Field(..., description="记录ID")
    device_id: str = Field(..., description="设备ID")
    timestamp: datetime = Field(..., description="数据时间戳")
    stored_at: datetime = Field(default_factory=datetime.now, description="存储时间")
    data: Dict[str, Any] = Field(..., description="完整数据")
    is_processed: bool = Field(default=False, description="是否已处理")


# ==================== 任务和服务相关 ====================

class DataSourceConfig(BaseModel):
    """数据源配置"""
    source_id: str = Field(..., description="数据源ID")
    source_name: str = Field(..., description="数据源名称")
    protocol_config: ProtocolConfig = Field(..., description="协议配置")
    parse_rules: List[ParseRule] = Field(default_factory=list, description="解析规则")
    storage_config: StorageConfig = Field(default_factory=StorageConfig, description="存储配置")
    enabled: bool = Field(default=True, description="是否启用")
    description: Optional[str] = Field(None, description="描述")


class CollectionTaskInput(BaseModel):
    """采集任务输入"""
    task_id: Optional[str] = Field(None, description="任务ID(可选,自动生成)")
    task_name: str = Field(..., description="任务名称")
    data_sources: List[DataSourceConfig] = Field(..., description="数据源列表")
    auto_start: bool = Field(default=True, description="是否自动启动")


class CollectionTaskOutput(BaseModel):
    """采集任务输出"""
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: CollectionStatus = Field(..., description="任务状态")
    created_at: datetime = Field(..., description="创建时间")
    started_at: Optional[datetime] = Field(None, description="启动时间")
    data_sources: List[str] = Field(..., description="数据源ID列表")
    total_received: int = Field(default=0, description="总接收数量")
    total_parsed: int = Field(default=0, description="总解析数量")
    total_stored: int = Field(default=0, description="总存储数量")
    error_count: int = Field(default=0, description="错误数量")
    last_error: Optional[str] = Field(None, description="最后错误")


class CollectionStatistics(BaseModel):
    """采集统计"""
    task_id: str = Field(..., description="任务ID")
    uptime_seconds: float = Field(..., description="运行时长(秒)")
    messages_per_second: float = Field(..., description="每秒消息数")
    bytes_received: int = Field(..., description="接收字节数")
    parse_success_rate: float = Field(..., description="解析成功率")
    storage_success_rate: float = Field(..., description="存储成功率")
    queue_size: int = Field(..., description="待处理队列大小")


class CollectionEvaluationResult(BaseModel):
    """采集评估结果"""
    task_id: str = Field(..., description="任务ID")
    success_rate: float = Field(..., description="采集成功率(%)")
    parse_rate: float = Field(..., description="解析成功率(%)")
    storage_rate: float = Field(..., description="存储成功率(%)")
    avg_latency_ms: float = Field(..., description="平均延迟(毫秒)")
    data_completeness: float = Field(..., description="数据完整性(%)")
    evaluation_time: datetime = Field(default_factory=datetime.now)
