"""
手动触发器实现
"""

from typing import Callable, Optional
from datetime import datetime

from app.modules.data_collection.triggers import BaseTrigger
from app.common.enums import TriggerType
from app.core.logging import get_logger

logger = get_logger(__name__)


class ManualTrigger(BaseTrigger):
    """手动触发器"""
    
    def __init__(
        self, 
        trigger_id: str, 
        callback: Callable,
        **kwargs
    ):
        super().__init__(trigger_id, callback)
        self.max_concurrent = kwargs.get("max_concurrent", 1)
        self._running_count = 0
    
    @property
    def trigger_type(self) -> TriggerType:
        return TriggerType.MANUAL
    
    async def start(self):
        """启动触发器（手动触发器总是就绪状态）"""
        self.is_active = True
        logger.info(f"手动触发器已就绪: {self.trigger_id}")
    
    async def stop(self):
        """停止触发器"""
        self.is_active = False
        logger.info(f"手动触发器已停止: {self.trigger_id}")
    
    async def execute(self, *args, **kwargs):
        """执行手动触发"""
        if not self.is_active:
            raise RuntimeError(f"触发器未激活: {self.trigger_id}")
        
        if self._running_count >= self.max_concurrent:
            raise RuntimeError(f"已达到最大并发数: {self.max_concurrent}")
        
        try:
            self._running_count += 1
            await self.trigger(*args, **kwargs)
        finally:
            self._running_count -= 1
    
    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._running_count > 0
    
    @property
    def available_slots(self) -> int:
        """可用执行槽位"""
        return max(0, self.max_concurrent - self._running_count)
