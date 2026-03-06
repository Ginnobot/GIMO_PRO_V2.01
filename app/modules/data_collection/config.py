"""
数据采集模块 - 配置管理
"""

from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class ModbusConfig(BaseModel):
    """Modbus协议配置"""
    
    default_port: int = Field(default=502, description="默认端口")
    byte_order: str = Field(default="big", description="字节序")
    word_order: str = Field(default="big", description="字序")
    unit_id: int = Field(default=1, description="设备单元ID")


class OpcUaConfig(BaseModel):
    """OPC UA协议配置"""
    
    default_port: int = Field(default=4840, description="默认端口")
    security_policy: str = Field(default="None", description="安全策略")
    security_mode: str = Field(default="None", description="安全模式")
    application_uri: str = Field(
        default="urn:energy:platform:client", 
        description="应用URI"
    )


class MqttConfig(BaseModel):
    """MQTT协议配置"""
    
    default_port: int = Field(default=1883, description="默认端口")
    qos: int = Field(default=1, description="服务质量等级")
    keep_alive: int = Field(default=60, description="保活时间(秒)")
    clean_session: bool = Field(default=True, description="清除会话")


class HttpConfig(BaseModel):
    """HTTP协议配置"""
    
    default_timeout: int = Field(default=30, description="默认超时时间(秒)")
    retry_times: int = Field(default=3, description="重试次数")
    headers: Dict[str, str] = Field(
        default={"Content-Type": "application/json"},
        description="默认请求头"
    )


class SqlConfig(BaseModel):
    """SQL协议配置"""
    
    pool_size: int = Field(default=5, description="连接池大小")
    pool_timeout: int = Field(default=30, description="连接池超时(秒)")
    pool_recycle: int = Field(default=3600, description="连接回收时间(秒)")


class TriggerConfig(BaseModel):
    """触发器配置"""
    
    default_cron_schedule: str = Field(
        default="0 * * * *", 
        description="默认CRON调度(每小时)"
    )
    max_concurrent_tasks: int = Field(default=10, description="最大并发任务数")
    task_timeout: int = Field(default=300, description="任务超时时间(秒)")


class DataCollectionConfig(BaseSettings):
    """数据采集模块配置"""
    
    max_retry_times: int = Field(default=3, description="最大重试次数")
    default_timeout: int = Field(default=30, description="默认超时时间(秒)")
    batch_size: int = Field(default=1000, description="批量采集大小")
    
    modbus: ModbusConfig = Field(default_factory=ModbusConfig)
    opc_ua: OpcUaConfig = Field(default_factory=OpcUaConfig)
    mqtt: MqttConfig = Field(default_factory=MqttConfig)
    http: HttpConfig = Field(default_factory=HttpConfig)
    sql: SqlConfig = Field(default_factory=SqlConfig)
    trigger: TriggerConfig = Field(default_factory=TriggerConfig)
    
    class Config:
        env_prefix = "COLLECTION_"


def load_collection_config(config_path: Optional[str] = None) -> DataCollectionConfig:
    """加载采集模块配置"""
    if config_path:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            config_dict = yaml.safe_load(f)
        return DataCollectionConfig(**config_dict)
    return DataCollectionConfig()


collection_config = load_collection_config()
