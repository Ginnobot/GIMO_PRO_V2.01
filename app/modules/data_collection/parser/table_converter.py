"""
表格化转换器

负责:
- 将JSON数据转换为表格化格式
- 生成标准化的记录结构
- 支持数据扁平化
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
import uuid

from app.modules.data_collection.schemas import (
    ParsedRecord,
    DataQuality,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class TableConverter:
    """
    表格化转换器
    
    将解析后的JSON数据转换为标准的表格记录格式
    """
    
    def __init__(self):
        self._field_mapping: Dict[str, str] = {}
        self._default_values: Dict[str, Any] = {}
    
    def set_field_mapping(self, mapping: Dict[str, str]):
        """设置字段映射"""
        self._field_mapping = mapping
    
    def set_default_values(self, defaults: Dict[str, Any]):
        """设置默认值"""
        self._default_values = defaults
    
    def convert(
        self,
        parsed_data: Dict[str, Any],
        derived_data: Optional[Dict[str, Any]] = None,
        source_topic: str = "",
    ) -> ParsedRecord:
        """
        转换为表格记录
        
        Args:
            parsed_data: 解析后的数据
            derived_data: 衍生参数数据
            source_topic: 来源主题
        
        Returns:
            标准化的ParsedRecord
        """
        record_id = self._generate_record_id()
        
        device_id = parsed_data.get("_device_id", "unknown")
        timestamp = parsed_data.get("_timestamp", datetime.now())
        receive_time = parsed_data.get("_receive_time", datetime.now())
        quality = parsed_data.get("_quality", DataQuality.GOOD)
        topic = parsed_data.get("_topic", source_topic)
        
        fields = {}
        for key, value in parsed_data.items():
            if not key.startswith("_"):
                mapped_key = self._field_mapping.get(key, key)
                fields[mapped_key] = value
        
        for key, default_value in self._default_values.items():
            if key not in fields:
                fields[key] = default_value
        
        derived_fields = derived_data or {}
        
        if isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp)
            except ValueError:
                timestamp = datetime.now()
        
        record = ParsedRecord(
            record_id=record_id,
            device_id=str(device_id),
            timestamp=timestamp,
            receive_time=receive_time,
            source_topic=topic,
            fields=fields,
            derived_fields=derived_fields,
            quality=quality if isinstance(quality, DataQuality) else DataQuality.GOOD,
        )
        
        return record
    
    def convert_batch(
        self,
        data_list: List[Dict[str, Any]],
        derived_list: Optional[List[Dict[str, Any]]] = None,
        source_topic: str = "",
    ) -> List[ParsedRecord]:
        """批量转换"""
        records = []
        
        derived_list = derived_list or [{}] * len(data_list)
        
        for parsed_data, derived_data in zip(data_list, derived_list):
            record = self.convert(parsed_data, derived_data, source_topic)
            records.append(record)
        
        return records
    
    def to_flat_dict(self, record: ParsedRecord) -> Dict[str, Any]:
        """转换为扁平字典(用于数据库存储)"""
        flat = {
            "record_id": record.record_id,
            "device_id": record.device_id,
            "timestamp": record.timestamp.isoformat(),
            "receive_time": record.receive_time.isoformat(),
            "source_topic": record.source_topic,
            "quality": record.quality.value,
        }
        
        for key, value in record.fields.items():
            flat[f"f_{key}"] = self._serialize_value(value)
        
        for key, value in record.derived_fields.items():
            flat[f"d_{key}"] = self._serialize_value(value)
        
        return flat
    
    def to_row(self, record: ParsedRecord, columns: List[str]) -> List[Any]:
        """转换为行数据(按指定列顺序)"""
        flat = self.to_flat_dict(record)
        return [flat.get(col) for col in columns]
    
    def get_schema(self, records: List[ParsedRecord]) -> Dict[str, str]:
        """从记录推断数据模式"""
        schema = {
            "record_id": "string",
            "device_id": "string",
            "timestamp": "datetime",
            "receive_time": "datetime",
            "source_topic": "string",
            "quality": "string",
        }
        
        for record in records:
            for key, value in record.fields.items():
                col_name = f"f_{key}"
                if col_name not in schema:
                    schema[col_name] = self._infer_type(value)
            
            for key, value in record.derived_fields.items():
                col_name = f"d_{key}"
                if col_name not in schema:
                    schema[col_name] = self._infer_type(value)
        
        return schema
    
    def _generate_record_id(self) -> str:
        """生成记录ID"""
        return f"rec_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"
    
    def _serialize_value(self, value: Any) -> Any:
        """序列化值"""
        if isinstance(value, datetime):
            return value.isoformat()
        elif isinstance(value, (list, dict)):
            import json
            return json.dumps(value, ensure_ascii=False)
        return value
    
    def _infer_type(self, value: Any) -> str:
        """推断数据类型"""
        if value is None:
            return "string"
        elif isinstance(value, bool):
            return "boolean"
        elif isinstance(value, int):
            return "integer"
        elif isinstance(value, float):
            return "float"
        elif isinstance(value, datetime):
            return "datetime"
        elif isinstance(value, (list, dict)):
            return "json"
        else:
            return "string"
