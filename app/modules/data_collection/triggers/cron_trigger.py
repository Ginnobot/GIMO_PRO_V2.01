"""
CRON定时触发器实现
"""

from typing import Callable, Optional
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger as APSCronTrigger

from app.modules.data_collection.triggers import BaseTrigger
from app.common.enums import TriggerType
from app.core.logging import get_logger

logger = get_logger(__name__)


class CronTrigger(BaseTrigger):
    """CRON定时触发器"""
    
    _scheduler: Optional[AsyncIOScheduler] = None
    
    def __init__(
        self, 
        trigger_id: str, 
        callback: Callable,
        cron_expression: str = "0 * * * *",
        **kwargs
    ):
        super().__init__(trigger_id, callback)
        self.cron_expression = cron_expression
        self.job_id = f"cron_job_{trigger_id}"
        self.timezone = kwargs.get("timezone", "Asia/Shanghai")
    
    @property
    def trigger_type(self) -> TriggerType:
        return TriggerType.CRON
    
    @classmethod
    def get_scheduler(cls) -> AsyncIOScheduler:
        """获取全局调度器"""
        if cls._scheduler is None:
            cls._scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
            cls._scheduler.start()
            logger.info("APScheduler调度器已启动")
        return cls._scheduler
    
    async def start(self):
        """启动触发器"""
        if self.is_active:
            logger.warning(f"触发器已在运行: {self.trigger_id}")
            return
        
        try:
            scheduler = self.get_scheduler()
            
            cron_parts = self._parse_cron_expression()
            
            scheduler.add_job(
                func=self._execute_callback,
                trigger=APSCronTrigger(
                    minute=cron_parts.get("minute", "*"),
                    hour=cron_parts.get("hour", "*"),
                    day=cron_parts.get("day", "*"),
                    month=cron_parts.get("month", "*"),
                    day_of_week=cron_parts.get("day_of_week", "*"),
                ),
                id=self.job_id,
                name=f"Collection Task: {self.trigger_id}",
                replace_existing=True,
            )
            
            self.is_active = True
            logger.info(f"CRON触发器已启动: {self.trigger_id}, 表达式: {self.cron_expression}")
            
        except Exception as e:
            logger.error(f"CRON触发器启动失败: {e}")
            raise
    
    async def stop(self):
        """停止触发器"""
        if not self.is_active:
            return
        
        try:
            scheduler = self.get_scheduler()
            scheduler.remove_job(self.job_id)
            self.is_active = False
            logger.info(f"CRON触发器已停止: {self.trigger_id}")
            
        except Exception as e:
            logger.error(f"CRON触发器停止失败: {e}")
            raise
    
    async def _execute_callback(self):
        """执行回调"""
        await self.trigger()
    
    def _parse_cron_expression(self) -> dict:
        """解析CRON表达式
        格式: minute hour day month day_of_week
        示例: 0 * * * * (每小时)
             */5 * * * * (每5分钟)
             0 8 * * 1-5 (工作日8点)
        """
        parts = self.cron_expression.strip().split()
        
        if len(parts) != 5:
            raise ValueError(f"无效的CRON表达式: {self.cron_expression}")
        
        return {
            "minute": parts[0],
            "hour": parts[1],
            "day": parts[2],
            "month": parts[3],
            "day_of_week": parts[4],
        }
    
    def get_next_run_time(self) -> Optional[datetime]:
        """获取下次运行时间"""
        try:
            scheduler = self.get_scheduler()
            job = scheduler.get_job(self.job_id)
            if job:
                return job.next_run_time
        except Exception:
            pass
        return None
