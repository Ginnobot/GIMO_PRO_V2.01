"""
数据采集模块 - 服务层

整合三个子功能:
1. 协议插件 - 实时获取采集数据
2. 数据解析 - 解析并计算衍生参数，JSON转表格
3. 数据存储 - 逐条存储等待后续处理
"""

import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime

from app.modules.data_collection.schemas import (
    DataSourceConfig,
    CollectionTaskInput,
    CollectionTaskOutput,
    CollectionStatus,
    CollectionStatistics,
    CollectionEvaluationResult,
    RawDataPoint,
    ParsedRecord,
    StoredRecord,
    MqttConfig,
    ParseRule,
    StorageConfig,
    ProtocolType,
)
from app.modules.data_collection.protocols.mqtt import MqttPlugin
from app.modules.data_collection.parser.json_parser import JsonDataParser
from app.modules.data_collection.parser.derived_calculator import DerivedCalculator
from app.modules.data_collection.parser.table_converter import TableConverter
from app.modules.data_collection.storage.buffer_manager import BufferManager
from app.modules.data_collection.storage.record_store import RecordStore
from app.common.utils import generate_id
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)


class CollectionPipeline:
    """
    采集管道
    
    将协议插件 -> 数据解析 -> 数据存储串联起来
    """
    
    def __init__(self, source_config: DataSourceConfig):
        self.config = source_config
        self._running = False
        self._task: Optional[asyncio.Task] = None
        
        self._mqtt_plugin: Optional[MqttPlugin] = None
        self._parser = JsonDataParser()
        self._calculator = DerivedCalculator()
        self._converter = TableConverter()
        self._buffer: Optional[BufferManager] = None
        self._store: Optional[RecordStore] = None
        
        self._stats = {
            "received": 0,
            "parsed": 0,
            "stored": 0,
            "errors": 0,
            "start_time": None,
        }
    
    @property
    def is_running(self) -> bool:
        return self._running
    
    @property
    def statistics(self) -> dict:
        uptime = 0
        if self._stats["start_time"]:
            uptime = (datetime.now() - self._stats["start_time"]).total_seconds()
        
        return {
            **self._stats,
            "uptime_seconds": uptime,
            "messages_per_second": self._stats["received"] / max(1, uptime),
        }
    
    async def initialize(self):
        """初始化管道组件"""
        protocol_config = self.config.protocol_config
        
        if protocol_config.protocol_type == ProtocolType.MQTT:
            mqtt_config = protocol_config.mqtt_config
            if mqtt_config:
                self._mqtt_plugin = MqttPlugin(mqtt_config)
        
        for rule in self.config.parse_rules:
            self._parser.add_rule(rule)
        
        self._store = RecordStore(self.config.storage_config)
        
        self._buffer = BufferManager(
            self.config.storage_config,
            flush_callback=self._store.store_batch,
        )
        
        logger.info(f"管道已初始化: {self.config.source_id}")
    
    async def start(self):
        """启动采集管道"""
        if self._running:
            return
        
        self._running = True
        self._stats["start_time"] = datetime.now()
        
        if self._mqtt_plugin:
            await self._mqtt_plugin.connect()
            await self._mqtt_plugin.subscribe()
        
        await self._buffer.start()
        
        self._task = asyncio.create_task(self._run_loop())
        
        logger.info(f"采集管道已启动: {self.config.source_id}")
    
    async def stop(self):
        """停止采集管道"""
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        await self._buffer.stop()
        
        if self._mqtt_plugin:
            await self._mqtt_plugin.disconnect()
        
        logger.info(f"采集管道已停止: {self.config.source_id}")
    
    async def _run_loop(self):
        """主处理循环"""
        while self._running:
            try:
                if self._mqtt_plugin:
                    raw_data = await self._mqtt_plugin.get_message(timeout=0.5)
                    
                    if raw_data:
                        await self._process_message(raw_data)
                else:
                    await asyncio.sleep(0.1)
                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"处理循环异常: {e}")
                self._stats["errors"] += 1
    
    async def _process_message(self, raw_data: RawDataPoint):
        """处理单条消息: 解析 -> 计算衍生 -> 转换 -> 存储"""
        self._stats["received"] += 1
        
        try:
            rule = self._parser.find_matching_rule(raw_data.topic)
            parsed = self._parser.parse(raw_data, rule)
            self._stats["parsed"] += 1
            
            derived = {}
            if rule and rule.derived_params:
                device_id = parsed.get("_device_id", "unknown")
                derived = self._calculator.calculate(
                    parsed, 
                    rule.derived_params,
                    device_id,
                )
            
            record = self._converter.convert(
                parsed,
                derived,
                raw_data.topic,
            )
            
            await self._buffer.add(record)
            self._stats["stored"] += 1
            
        except Exception as e:
            logger.error(f"消息处理失败: {e}")
            self._stats["errors"] += 1
    
    async def get_pending_data(self, limit: int = 100) -> List[StoredRecord]:
        """获取待处理数据"""
        if self._store:
            return await self._store.get_pending(limit)
        return []
    
    async def mark_processed(self, record_ids: List[str]) -> int:
        """标记数据已处理"""
        if self._store:
            return await self._store.mark_processed(record_ids)
        return 0


class CollectionTask:
    """采集任务"""
    
    def __init__(
        self,
        task_id: str,
        task_name: str,
        data_sources: List[DataSourceConfig],
    ):
        self.task_id = task_id
        self.task_name = task_name
        self.data_sources = data_sources
        self.status = CollectionStatus.IDLE
        self.created_at = datetime.now()
        self.started_at: Optional[datetime] = None
        self.last_error: Optional[str] = None
        
        self._pipelines: Dict[str, CollectionPipeline] = {}
    
    async def initialize(self):
        """初始化所有管道"""
        for source in self.data_sources:
            pipeline = CollectionPipeline(source)
            await pipeline.initialize()
            self._pipelines[source.source_id] = pipeline
    
    async def start(self):
        """启动任务"""
        self.status = CollectionStatus.RUNNING
        self.started_at = datetime.now()
        
        for pipeline in self._pipelines.values():
            await pipeline.start()
    
    async def stop(self):
        """停止任务"""
        for pipeline in self._pipelines.values():
            await pipeline.stop()
        
        self.status = CollectionStatus.STOPPED
    
    async def pause(self):
        """暂停任务"""
        await self.stop()
        self.status = CollectionStatus.PAUSED
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = {"received": 0, "parsed": 0, "stored": 0, "errors": 0}
        
        for pipeline in self._pipelines.values():
            stats = pipeline.statistics
            total["received"] += stats["received"]
            total["parsed"] += stats["parsed"]
            total["stored"] += stats["stored"]
            total["errors"] += stats["errors"]
        
        return total
    
    def to_output(self) -> CollectionTaskOutput:
        """转换为输出模型"""
        stats = self.get_statistics()
        
        return CollectionTaskOutput(
            task_id=self.task_id,
            task_name=self.task_name,
            status=self.status,
            created_at=self.created_at,
            started_at=self.started_at,
            data_sources=[s.source_id for s in self.data_sources],
            total_received=stats["received"],
            total_parsed=stats["parsed"],
            total_stored=stats["stored"],
            error_count=stats["errors"],
            last_error=self.last_error,
        )


class DataCollectionService:
    """数据采集服务"""
    
    def __init__(self):
        self._tasks: Dict[str, CollectionTask] = {}
        self._data_sources: Dict[str, DataSourceConfig] = {}
    
    async def create_task(self, task_input: CollectionTaskInput) -> CollectionTaskOutput:
        """创建采集任务"""
        task_id = task_input.task_id or generate_id("col")
        
        if task_id in self._tasks:
            raise ValidationException(f"任务已存在: {task_id}")
        
        task = CollectionTask(
            task_id=task_id,
            task_name=task_input.task_name,
            data_sources=task_input.data_sources,
        )
        
        await task.initialize()
        
        if task_input.auto_start:
            await task.start()
        
        self._tasks[task_id] = task
        
        for source in task_input.data_sources:
            self._data_sources[source.source_id] = source
        
        logger.info(f"采集任务已创建: {task_id}")
        
        return task.to_output()
    
    async def get_task(self, task_id: str) -> CollectionTaskOutput:
        """获取任务信息"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        return self._tasks[task_id].to_output()
    
    async def list_tasks(self) -> List[CollectionTaskOutput]:
        """列出所有任务"""
        return [task.to_output() for task in self._tasks.values()]
    
    async def start_task(self, task_id: str) -> CollectionTaskOutput:
        """启动任务"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        await task.start()
        
        return task.to_output()
    
    async def stop_task(self, task_id: str) -> CollectionTaskOutput:
        """停止任务"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        await task.stop()
        
        return task.to_output()
    
    async def pause_task(self, task_id: str) -> CollectionTaskOutput:
        """暂停任务"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        await task.pause()
        
        return task.to_output()
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        
        if task.status == CollectionStatus.RUNNING:
            await task.stop()
        
        del self._tasks[task_id]
        
        logger.info(f"采集任务已删除: {task_id}")
        
        return True
    
    async def get_pending_data(
        self,
        task_id: str,
        limit: int = 100,
    ) -> List[StoredRecord]:
        """获取待处理数据"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        all_pending = []
        
        for pipeline in task._pipelines.values():
            pending = await pipeline.get_pending_data(limit)
            all_pending.extend(pending)
            if len(all_pending) >= limit:
                break
        
        return all_pending[:limit]
    
    async def mark_processed(
        self,
        task_id: str,
        record_ids: List[str],
    ) -> int:
        """标记数据已处理"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        total_marked = 0
        
        for pipeline in task._pipelines.values():
            marked = await pipeline.mark_processed(record_ids)
            total_marked += marked
        
        return total_marked
    
    async def get_statistics(self, task_id: str) -> CollectionStatistics:
        """获取任务统计"""
        if task_id not in self._tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="CollectionTask")
        
        task = self._tasks[task_id]
        stats = task.get_statistics()
        
        uptime = 0
        if task.started_at:
            uptime = (datetime.now() - task.started_at).total_seconds()
        
        parse_rate = stats["parsed"] / max(1, stats["received"]) * 100
        store_rate = stats["stored"] / max(1, stats["parsed"]) * 100
        
        return CollectionStatistics(
            task_id=task_id,
            uptime_seconds=uptime,
            messages_per_second=stats["received"] / max(1, uptime),
            bytes_received=0,
            parse_success_rate=parse_rate,
            storage_success_rate=store_rate,
            queue_size=0,
        )
    
    async def evaluate_task(self, task_id: str) -> CollectionEvaluationResult:
        """评估任务"""
        stats = await self.get_statistics(task_id)
        
        return CollectionEvaluationResult(
            task_id=task_id,
            success_rate=stats.parse_success_rate,
            parse_rate=stats.parse_success_rate,
            storage_rate=stats.storage_success_rate,
            avg_latency_ms=0,
            data_completeness=stats.storage_success_rate,
        )


data_collection_service = DataCollectionService()
