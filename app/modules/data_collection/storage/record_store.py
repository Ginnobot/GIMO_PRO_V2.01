"""
记录存储器

负责:
- 将数据逐条存储到数据库
- 标记数据处理状态
- 支持查询待处理数据
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import json

from app.modules.data_collection.schemas import (
    ParsedRecord,
    StoredRecord,
    StorageConfig,
)
from app.core.logging import get_logger
from app.core.database import get_db

logger = get_logger(__name__)


class RecordStore:
    """
    记录存储器
    
    功能:
    - 存储解析后的数据记录
    - 标记处理状态
    - 查询待处理数据供后续流程使用
    """
    
    def __init__(self, config: StorageConfig):
        self.config = config
        self._memory_store: Dict[str, StoredRecord] = {}
        self._id_counter = 0
        
        self._stats = {
            "total_stored": 0,
            "total_processed": 0,
            "storage_errors": 0,
        }
    
    @property
    def statistics(self) -> dict:
        return {
            **self._stats,
            "pending_count": self._count_pending(),
        }
    
    async def store(self, record: ParsedRecord) -> Optional[StoredRecord]:
        """
        存储单条记录
        
        Returns:
            存储后的记录(含存储ID)
        """
        try:
            self._id_counter += 1
            
            data = {
                **record.fields,
                **record.derived_fields,
            }
            
            stored = StoredRecord(
                id=self._id_counter,
                record_id=record.record_id,
                device_id=record.device_id,
                timestamp=record.timestamp,
                data=data,
                is_processed=False,
            )
            
            if self.config.storage_type == "memory":
                self._memory_store[record.record_id] = stored
            else:
                await self._store_to_database(stored)
            
            self._stats["total_stored"] += 1
            
            return stored
            
        except Exception as e:
            logger.error(f"存储记录失败: {e}")
            self._stats["storage_errors"] += 1
            return None
    
    async def store_batch(self, records: List[ParsedRecord]) -> int:
        """
        批量存储记录
        
        Returns:
            成功存储的数量
        """
        stored_count = 0
        
        for record in records:
            result = await self.store(record)
            if result:
                stored_count += 1
        
        logger.debug(f"批量存储: {stored_count}/{len(records)}条")
        
        return stored_count
    
    async def get_pending(
        self,
        limit: int = 100,
        device_id: Optional[str] = None,
    ) -> List[StoredRecord]:
        """
        获取待处理数据
        
        Args:
            limit: 最大返回数量
            device_id: 按设备筛选
        
        Returns:
            待处理记录列表
        """
        pending = []
        
        if self.config.storage_type == "memory":
            for record in self._memory_store.values():
                if record.is_processed:
                    continue
                if device_id and record.device_id != device_id:
                    continue
                pending.append(record)
                if len(pending) >= limit:
                    break
        else:
            pending = await self._query_pending_from_db(limit, device_id)
        
        return pending
    
    async def mark_processed(
        self,
        record_ids: List[str],
    ) -> int:
        """
        标记记录为已处理
        
        Returns:
            成功标记的数量
        """
        marked = 0
        
        if self.config.storage_type == "memory":
            for rid in record_ids:
                if rid in self._memory_store:
                    self._memory_store[rid].is_processed = True
                    marked += 1
        else:
            marked = await self._mark_processed_in_db(record_ids)
        
        self._stats["total_processed"] += marked
        
        return marked
    
    async def query(
        self,
        device_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        is_processed: Optional[bool] = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> List[StoredRecord]:
        """查询记录"""
        results = []
        
        if self.config.storage_type == "memory":
            for record in self._memory_store.values():
                if device_id and record.device_id != device_id:
                    continue
                if start_time and record.timestamp < start_time:
                    continue
                if end_time and record.timestamp > end_time:
                    continue
                if is_processed is not None and record.is_processed != is_processed:
                    continue
                results.append(record)
        else:
            results = await self._query_from_db(
                device_id, start_time, end_time, is_processed, limit, offset
            )
        
        results.sort(key=lambda x: x.timestamp)
        
        return results[offset:offset + limit]
    
    async def delete_old(self, days: Optional[int] = None) -> int:
        """删除旧数据"""
        days = days or self.config.retention_days
        cutoff = datetime.now() - timedelta(days=days)
        
        deleted = 0
        
        if self.config.storage_type == "memory":
            to_delete = [
                rid for rid, record in self._memory_store.items()
                if record.timestamp < cutoff
            ]
            for rid in to_delete:
                del self._memory_store[rid]
                deleted += 1
        else:
            deleted = await self._delete_old_from_db(cutoff)
        
        logger.info(f"清理旧数据: 删除{deleted}条")
        
        return deleted
    
    def _count_pending(self) -> int:
        """统计待处理数量"""
        if self.config.storage_type == "memory":
            return sum(1 for r in self._memory_store.values() if not r.is_processed)
        return 0
    
    async def _store_to_database(self, record: StoredRecord):
        """存储到数据库"""
        pass
    
    async def _query_pending_from_db(
        self,
        limit: int,
        device_id: Optional[str],
    ) -> List[StoredRecord]:
        """从数据库查询待处理"""
        return []
    
    async def _mark_processed_in_db(self, record_ids: List[str]) -> int:
        """在数据库中标记已处理"""
        return 0
    
    async def _query_from_db(
        self,
        device_id: Optional[str],
        start_time: Optional[datetime],
        end_time: Optional[datetime],
        is_processed: Optional[bool],
        limit: int,
        offset: int,
    ) -> List[StoredRecord]:
        """从数据库查询"""
        return []
    
    async def _delete_old_from_db(self, cutoff: datetime) -> int:
        """从数据库删除旧数据"""
        return 0
