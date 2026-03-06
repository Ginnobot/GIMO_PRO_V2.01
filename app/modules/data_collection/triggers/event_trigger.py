"""
事件触发器实现
"""

import asyncio
from typing import Callable, Optional, Dict, Any, List
from datetime import datetime

from app.modules.data_collection.triggers import BaseTrigger
from app.common.enums import TriggerType
from app.core.logging import get_logger

logger = get_logger(__name__)


class EventTrigger(BaseTrigger):
    """事件触发器"""
    
    _event_bus: Dict[str, List["EventTrigger"]] = {}
    
    def __init__(
        self, 
        trigger_id: str, 
        callback: Callable,
        event_type: str = "data_change",
        condition: Optional[Dict[str, Any]] = None,
        **kwargs
    ):
        super().__init__(trigger_id, callback)
        self.event_type = event_type
        self.condition = condition or {}
        self.debounce_seconds = kwargs.get("debounce_seconds", 0)
        self._last_event_time: Optional[datetime] = None
    
    @property
    def trigger_type(self) -> TriggerType:
        return TriggerType.EVENT
    
    async def start(self):
        """启动触发器（注册到事件总线）"""
        if self.is_active:
            logger.warning(f"事件触发器已在运行: {self.trigger_id}")
            return
        
        if self.event_type not in self._event_bus:
            self._event_bus[self.event_type] = []
        
        self._event_bus[self.event_type].append(self)
        self.is_active = True
        logger.info(f"事件触发器已启动: {self.trigger_id}, 事件类型: {self.event_type}")
    
    async def stop(self):
        """停止触发器（从事件总线移除）"""
        if not self.is_active:
            return
        
        if self.event_type in self._event_bus:
            self._event_bus[self.event_type] = [
                t for t in self._event_bus[self.event_type] 
                if t.trigger_id != self.trigger_id
            ]
        
        self.is_active = False
        logger.info(f"事件触发器已停止: {self.trigger_id}")
    
    async def on_event(self, event_data: Dict[str, Any]):
        """处理事件"""
        if not self.is_active:
            return
        
        if not self._check_condition(event_data):
            return
        
        if self.debounce_seconds > 0:
            now = datetime.now()
            if self._last_event_time:
                elapsed = (now - self._last_event_time).total_seconds()
                if elapsed < self.debounce_seconds:
                    logger.debug(f"事件触发器去抖动跳过: {self.trigger_id}")
                    return
            self._last_event_time = now
        
        await self.trigger(event_data)
    
    def _check_condition(self, event_data: Dict[str, Any]) -> bool:
        """检查事件条件"""
        if not self.condition:
            return True
        
        for key, expected in self.condition.items():
            actual = event_data.get(key)
            
            if isinstance(expected, dict):
                if "gt" in expected and not (actual > expected["gt"]):
                    return False
                if "gte" in expected and not (actual >= expected["gte"]):
                    return False
                if "lt" in expected and not (actual < expected["lt"]):
                    return False
                if "lte" in expected and not (actual <= expected["lte"]):
                    return False
                if "eq" in expected and actual != expected["eq"]:
                    return False
                if "ne" in expected and actual == expected["ne"]:
                    return False
                if "in" in expected and actual not in expected["in"]:
                    return False
            else:
                if actual != expected:
                    return False
        
        return True
    
    @classmethod
    async def emit_event(cls, event_type: str, event_data: Dict[str, Any]):
        """发送事件"""
        triggers = cls._event_bus.get(event_type, [])
        
        for trigger in triggers:
            try:
                await trigger.on_event(event_data)
            except Exception as e:
                logger.error(f"事件触发器处理失败 {trigger.trigger_id}: {e}")
    
    @classmethod
    def get_registered_events(cls) -> List[str]:
        """获取已注册的事件类型"""
        return list(cls._event_bus.keys())
