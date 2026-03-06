"""
数据采集触发器实现
支持定时触发、事件触发、手动触发
"""

from abc import ABC, abstractmethod
from typing import Callable, Optional, Any
from datetime import datetime

from app.common.enums import TriggerType
from app.core.logging import get_logger

logger = get_logger(__name__)


class BaseTrigger(ABC):
    """触发器基类"""
    
    def __init__(self, trigger_id: str, callback: Callable):
        self.trigger_id = trigger_id
        self.callback = callback
        self.is_active = False
        self.last_triggered: Optional[datetime] = None
        self.trigger_count = 0
    
    @property
    @abstractmethod
    def trigger_type(self) -> TriggerType:
        """触发器类型"""
        pass
    
    @abstractmethod
    async def start(self):
        """启动触发器"""
        pass
    
    @abstractmethod
    async def stop(self):
        """停止触发器"""
        pass
    
    async def trigger(self, *args, **kwargs):
        """执行触发"""
        self.last_triggered = datetime.now()
        self.trigger_count += 1
        logger.info(f"触发器执行: {self.trigger_id}, 次数: {self.trigger_count}")
        
        try:
            if asyncio.iscoroutinefunction(self.callback):
                await self.callback(*args, **kwargs)
            else:
                self.callback(*args, **kwargs)
        except Exception as e:
            logger.error(f"触发器回调执行失败: {e}")
            raise


import asyncio
from app.modules.data_collection.triggers.cron_trigger import CronTrigger
from app.modules.data_collection.triggers.event_trigger import EventTrigger
from app.modules.data_collection.triggers.manual_trigger import ManualTrigger

__all__ = [
    "BaseTrigger",
    "CronTrigger",
    "EventTrigger",
    "ManualTrigger",
]
