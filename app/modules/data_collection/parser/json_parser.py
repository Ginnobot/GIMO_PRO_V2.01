"""
JSON数据解析器

负责:
- 解析JSON格式的原始数据
- 根据解析规则提取字段
- 支持嵌套JSON路径
"""

import json
import re
from typing import Any, Dict, Optional, List, Union
from datetime import datetime

from app.modules.data_collection.schemas import (
    RawDataPoint,
    ParseRule,
    DataQuality,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class JsonDataParser:
    """
    JSON数据解析器
    
    支持:
    - 简单路径: field_name
    - 嵌套路径: parent.child.value
    - 数组索引: items[0].value
    - 通配符: items[*].value (返回数组)
    """
    
    def __init__(self):
        self._parse_rules: Dict[str, ParseRule] = {}
        self._topic_patterns: Dict[str, re.Pattern] = {}
    
    def add_rule(self, rule: ParseRule):
        """添加解析规则"""
        self._parse_rules[rule.rule_id] = rule
        
        pattern = rule.topic_pattern.replace("*", ".*").replace("+", "[^/]+")
        self._topic_patterns[rule.rule_id] = re.compile(f"^{pattern}$")
        
        logger.debug(f"已添加解析规则: {rule.rule_id} -> {rule.topic_pattern}")
    
    def remove_rule(self, rule_id: str):
        """移除解析规则"""
        self._parse_rules.pop(rule_id, None)
        self._topic_patterns.pop(rule_id, None)
    
    def find_matching_rule(self, topic: str) -> Optional[ParseRule]:
        """查找匹配的解析规则"""
        for rule_id, pattern in self._topic_patterns.items():
            if pattern.match(topic):
                return self._parse_rules[rule_id]
        return None
    
    def parse(
        self,
        raw_data: RawDataPoint,
        rule: Optional[ParseRule] = None,
    ) -> Dict[str, Any]:
        """
        解析原始数据
        
        Returns:
            解析后的字段字典
        """
        rule = rule or self.find_matching_rule(raw_data.topic)
        
        payload = raw_data.payload
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as e:
                logger.warning(f"JSON解析失败: {e}")
                return {"_raw": raw_data.payload, "_error": str(e)}
        
        if not isinstance(payload, dict):
            return {"_value": payload}
        
        if rule is None:
            return self._flatten_dict(payload)
        
        result = {}
        
        for field_name, json_path in rule.json_paths.items():
            value = self._extract_by_path(payload, json_path)
            
            if field_name in rule.data_types:
                value = self._convert_type(value, rule.data_types[field_name])
            
            result[field_name] = value
        
        if rule.timestamp_field and rule.timestamp_field in result:
            ts_value = result[rule.timestamp_field]
            result["_timestamp"] = self._parse_timestamp(ts_value)
        else:
            result["_timestamp"] = raw_data.timestamp
        
        if rule.device_id_field and rule.device_id_field in result:
            result["_device_id"] = str(result[rule.device_id_field])
        else:
            result["_device_id"] = self._extract_device_id(raw_data.topic)
        
        result["_topic"] = raw_data.topic
        result["_receive_time"] = raw_data.timestamp
        result["_quality"] = DataQuality.GOOD
        
        return result
    
    def _extract_by_path(self, data: Dict, path: str) -> Any:
        """根据路径提取值"""
        if not path:
            return data
        
        parts = self._parse_path(path)
        current = data
        
        for part in parts:
            if current is None:
                return None
            
            if isinstance(part, int):
                if isinstance(current, list) and 0 <= part < len(current):
                    current = current[part]
                else:
                    return None
            elif part == "*":
                if isinstance(current, list):
                    return current
                return None
            else:
                if isinstance(current, dict):
                    current = current.get(part)
                else:
                    return None
        
        return current
    
    def _parse_path(self, path: str) -> List[Union[str, int]]:
        """解析路径字符串"""
        parts = []
        current = ""
        i = 0
        
        while i < len(path):
            char = path[i]
            
            if char == ".":
                if current:
                    parts.append(current)
                    current = ""
            elif char == "[":
                if current:
                    parts.append(current)
                    current = ""
                end = path.find("]", i)
                if end != -1:
                    index_str = path[i+1:end]
                    if index_str == "*":
                        parts.append("*")
                    else:
                        try:
                            parts.append(int(index_str))
                        except ValueError:
                            parts.append(index_str.strip("'\""))
                    i = end
            else:
                current += char
            
            i += 1
        
        if current:
            parts.append(current)
        
        return parts
    
    def _convert_type(self, value: Any, target_type: str) -> Any:
        """类型转换"""
        if value is None:
            return None
        
        try:
            if target_type == "int":
                return int(float(value))
            elif target_type == "float":
                return float(value)
            elif target_type == "str":
                return str(value)
            elif target_type == "bool":
                if isinstance(value, bool):
                    return value
                return str(value).lower() in ("true", "1", "yes", "on")
            elif target_type == "datetime":
                return self._parse_timestamp(value)
            else:
                return value
        except (ValueError, TypeError):
            return value
    
    def _parse_timestamp(self, value: Any) -> datetime:
        """解析时间戳"""
        if isinstance(value, datetime):
            return value
        
        if isinstance(value, (int, float)):
            if value > 1e12:
                return datetime.fromtimestamp(value / 1000)
            else:
                return datetime.fromtimestamp(value)
        
        if isinstance(value, str):
            formats = [
                "%Y-%m-%dT%H:%M:%S.%fZ",
                "%Y-%m-%dT%H:%M:%SZ",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
        
        return datetime.now()
    
    def _extract_device_id(self, topic: str) -> str:
        """从主题提取设备ID"""
        parts = topic.split("/")
        
        for i, part in enumerate(parts):
            if part.lower() in ("device", "devices", "dev", "equipment"):
                if i + 1 < len(parts):
                    return parts[i + 1]
        
        if len(parts) >= 2:
            return parts[-2]
        
        return topic.replace("/", "_")
    
    def _flatten_dict(self, data: Dict, prefix: str = "") -> Dict[str, Any]:
        """扁平化字典"""
        result = {}
        
        for key, value in data.items():
            full_key = f"{prefix}.{key}" if prefix else key
            
            if isinstance(value, dict):
                result.update(self._flatten_dict(value, full_key))
            elif isinstance(value, list):
                result[full_key] = value
            else:
                result[full_key] = value
        
        return result
