"""
缓冲区管理器

负责:
- 内存缓冲队列管理
- 批量刷新控制
- 背压处理
"""

import asyncio
from typing import List, Optional, Callable, Awaitable
from datetime import datetime
from collections import deque

from app.modules.data_collection.schemas import ParsedRecord, StorageConfig
from app.core.logging import get_logger

logger = get_logger(__name__)


class BufferManager:
    """
    数据缓冲区管理器
    
    功能:
    - 接收解析后的记录
    - 缓冲到达batch_size或flush_interval时批量写入
    - 支持背压控制
    """
    
    def __init__(
        self,
        config: StorageConfig,
        flush_callback: Optional[Callable[[List[ParsedRecord]], Awaitable[int]]] = None,
    ):
        self.config = config
        self._flush_callback = flush_callback
        
        self._buffer: deque = deque(maxlen=config.batch_size * 10)
        self._running = False
        self._flush_task: Optional[asyncio.Task] = None
        
        self._stats = {
            "total_received": 0,
            "total_flushed": 0,
            "flush_count": 0,
            "last_flush_time": None,
            "dropped_count": 0,
        }
    
    @property
    def buffer_size(self) -> int:
        return len(self._buffer)
    
    @property
    def statistics(self) -> dict:
        return {
            **self._stats,
            "buffer_size": self.buffer_size,
            "buffer_capacity": self._buffer.maxlen,
        }
    
    def set_flush_callback(self, callback: Callable[[List[ParsedRecord]], Awaitable[int]]):
        """设置刷新回调"""
        self._flush_callback = callback
    
    async def start(self):
        """启动缓冲管理"""
        if self._running:
            return
        
        self._running = True
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("缓冲管理器已启动")
    
    async def stop(self):
        """停止缓冲管理"""
        self._running = False
        
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        await self.flush()
        logger.info("缓冲管理器已停止")
    
    async def add(self, record: ParsedRecord) -> bool:
        """
        添加记录到缓冲区
        
        Returns:
            是否成功添加(缓冲区满时可能失败)
        """
        self._stats["total_received"] += 1
        
        if len(self._buffer) >= self._buffer.maxlen:
            self._stats["dropped_count"] += 1
            logger.warning("缓冲区已满，丢弃记录")
            return False
        
        self._buffer.append(record)
        
        if len(self._buffer) >= self.config.batch_size:
            await self.flush()
        
        return True
    
    async def add_batch(self, records: List[ParsedRecord]) -> int:
        """
        批量添加记录
        
        Returns:
            成功添加的数量
        """
        added = 0
        for record in records:
            if await self.add(record):
                added += 1
        return added
    
    async def flush(self) -> int:
        """
        刷新缓冲区
        
        Returns:
            成功写入的记录数
        """
        if not self._buffer:
            return 0
        
        batch = []
        batch_size = min(len(self._buffer), self.config.batch_size)
        
        for _ in range(batch_size):
            if self._buffer:
                batch.append(self._buffer.popleft())
        
        if not batch:
            return 0
        
        flushed = 0
        if self._flush_callback:
            try:
                flushed = await self._flush_callback(batch)
            except Exception as e:
                logger.error(f"刷新失败: {e}")
                for record in reversed(batch):
                    self._buffer.appendleft(record)
                return 0
        else:
            flushed = len(batch)
        
        self._stats["total_flushed"] += flushed
        self._stats["flush_count"] += 1
        self._stats["last_flush_time"] = datetime.now()
        
        logger.debug(f"缓冲区刷新: {flushed}条记录")
        
        return flushed
    
    async def _flush_loop(self):
        """定时刷新循环"""
        while self._running:
            try:
                await asyncio.sleep(self.config.flush_interval)
                
                if self._buffer:
                    await self.flush()
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"刷新循环异常: {e}")
    
    def get_pending_records(self) -> List[ParsedRecord]:
        """获取待处理记录(不移除)"""
        return list(self._buffer)
    
    def clear(self):
        """清空缓冲区"""
        dropped = len(self._buffer)
        self._buffer.clear()
        self._stats["dropped_count"] += dropped
        return dropped
