"""
数据采集任务管理器
负责任务的创建、调度、执行、监控
"""

import asyncio
from typing import Dict, Optional, List
from datetime import datetime
from collections import defaultdict

from app.modules.data_collection.schemas import (
    CollectionTaskInput,
    CollectionTaskOutput,
    CollectionPointResult,
    DataSourceConfig,
    CollectionEvaluationResult,
)
from app.modules.data_collection.protocols import (
    BaseProtocolClient,
    ModbusTcpClient,
    ModbusRtuClient,
    OpcUaClient,
    MqttClient,
    HttpClient,
    SqlClient,
)
from app.modules.data_collection.triggers import (
    BaseTrigger,
    CronTrigger,
    EventTrigger,
    ManualTrigger,
)
from app.common.enums import ProtocolType, TriggerType, TaskStatus
from app.common.utils import generate_task_id, Timer
from app.core.logging import get_logger
from app.core.exceptions import TaskExecutionError

logger = get_logger(__name__)


class CollectionTask:
    """采集任务"""
    
    def __init__(
        self,
        task_id: str,
        task_input: CollectionTaskInput,
        client: BaseProtocolClient,
        trigger: BaseTrigger,
    ):
        self.task_id = task_id
        self.task_input = task_input
        self.client = client
        self.trigger = trigger
        
        self.status = TaskStatus.PENDING
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.collected_data: List[CollectionPointResult] = []
        self.error_message: Optional[str] = None
        self.execution_times: List[float] = []
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
    
    def to_output(self) -> CollectionTaskOutput:
        """转换为输出模型"""
        collected_count = sum(1 for d in self.collected_data if d.quality.value == "good")
        failed_count = len(self.collected_data) - collected_count
        
        return CollectionTaskOutput(
            task_id=self.task_id,
            task_name=self.task_input.task_name,
            source_id=self.task_input.data_source_config.source_id,
            status=self.status,
            trigger_type=self.task_input.trigger_config.trigger_type,
            start_time=self.start_time,
            end_time=self.end_time,
            collected_data=self.collected_data,
            error_message=self.error_message,
            collected_count=collected_count,
            failed_count=failed_count,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class TaskManager:
    """任务管理器"""
    
    def __init__(self):
        self.tasks: Dict[str, CollectionTask] = {}
        self.data_sources: Dict[str, DataSourceConfig] = {}
        self.clients: Dict[str, BaseProtocolClient] = {}
        self._lock = asyncio.Lock()
    
    async def register_data_source(self, config: DataSourceConfig) -> bool:
        """注册数据源"""
        async with self._lock:
            client = self._create_client(config)
            
            if not await client.connect():
                logger.error(f"数据源连接失败: {config.source_id}")
                return False
            
            self.data_sources[config.source_id] = config
            self.clients[config.source_id] = client
            logger.info(f"数据源已注册: {config.source_id}")
            return True
    
    async def unregister_data_source(self, source_id: str) -> bool:
        """注销数据源"""
        async with self._lock:
            if source_id not in self.data_sources:
                return False
            
            client = self.clients.get(source_id)
            if client:
                await client.disconnect()
            
            del self.data_sources[source_id]
            del self.clients[source_id]
            logger.info(f"数据源已注销: {source_id}")
            return True
    
    async def create_task(self, task_input: CollectionTaskInput) -> CollectionTask:
        """创建采集任务"""
        task_id = generate_task_id()
        
        source_id = task_input.data_source_config.source_id
        if source_id not in self.clients:
            await self.register_data_source(task_input.data_source_config)
        
        client = self.clients[source_id]
        
        trigger = self._create_trigger(
            task_id=task_id,
            trigger_config=task_input.trigger_config,
            callback=lambda: self._execute_task(task_id),
        )
        
        task = CollectionTask(
            task_id=task_id,
            task_input=task_input,
            client=client,
            trigger=trigger,
        )
        
        self.tasks[task_id] = task
        logger.info(f"采集任务已创建: {task_id}")
        return task
    
    async def start_task(self, task_id: str) -> CollectionTask:
        """启动任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise TaskExecutionError(f"任务不存在: {task_id}", task_id=task_id)
        
        if task.status == TaskStatus.RUNNING:
            raise TaskExecutionError(f"任务正在运行: {task_id}", task_id=task_id)
        
        task.status = TaskStatus.RUNNING
        task.start_time = datetime.now()
        task.updated_at = datetime.now()
        
        await task.trigger.start()
        
        if task.trigger.trigger_type == TriggerType.MANUAL:
            asyncio.create_task(self._execute_task(task_id))
        
        logger.info(f"采集任务已启动: {task_id}")
        return task
    
    async def stop_task(self, task_id: str) -> CollectionTask:
        """停止任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise TaskExecutionError(f"任务不存在: {task_id}", task_id=task_id)
        
        await task.trigger.stop()
        
        task.status = TaskStatus.SUCCESS if not task.error_message else TaskStatus.FAILED
        task.end_time = datetime.now()
        task.updated_at = datetime.now()
        
        logger.info(f"采集任务已停止: {task_id}")
        return task
    
    async def pause_task(self, task_id: str) -> CollectionTask:
        """暂停任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise TaskExecutionError(f"任务不存在: {task_id}", task_id=task_id)
        
        await task.trigger.stop()
        task.status = TaskStatus.PAUSED
        task.updated_at = datetime.now()
        
        logger.info(f"采集任务已暂停: {task_id}")
        return task
    
    async def get_task(self, task_id: str) -> Optional[CollectionTask]:
        """获取任务"""
        return self.tasks.get(task_id)
    
    async def get_all_tasks(self) -> List[CollectionTask]:
        """获取所有任务"""
        return list(self.tasks.values())
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        task = self.tasks.get(task_id)
        if not task:
            return False
        
        if task.status == TaskStatus.RUNNING:
            await self.stop_task(task_id)
        
        del self.tasks[task_id]
        logger.info(f"采集任务已删除: {task_id}")
        return True
    
    async def execute_task_once(self, task_id: str) -> CollectionTaskOutput:
        """手动执行一次任务"""
        task = self.tasks.get(task_id)
        if not task:
            raise TaskExecutionError(f"任务不存在: {task_id}", task_id=task_id)
        
        await self._execute_task(task_id)
        return task.to_output()
    
    async def _execute_task(self, task_id: str):
        """执行采集任务"""
        task = self.tasks.get(task_id)
        if not task:
            return
        
        logger.info(f"开始执行采集任务: {task_id}")
        
        with Timer() as timer:
            try:
                points = task.task_input.data_source_config.collection_points
                results = await task.client.read_points(points)
                
                task.collected_data = results
                task.updated_at = datetime.now()
                
                collected = sum(1 for r in results if r.quality.value == "good")
                logger.info(f"采集完成: {task_id}, 成功: {collected}/{len(results)}")
                
            except Exception as e:
                task.error_message = str(e)
                task.status = TaskStatus.FAILED
                logger.error(f"采集任务执行失败: {task_id}, 错误: {e}")
        
        task.execution_times.append(timer.elapsed_seconds)
    
    def evaluate_task(self, task_id: str) -> CollectionEvaluationResult:
        """评估任务执行情况"""
        task = self.tasks.get(task_id)
        if not task:
            raise TaskExecutionError(f"任务不存在: {task_id}", task_id=task_id)
        
        total = len(task.collected_data)
        success = sum(1 for d in task.collected_data if d.quality.value == "good")
        success_rate = (success / total * 100) if total > 0 else 0
        
        latencies = [t * 1000 for t in task.execution_times] if task.execution_times else [0]
        avg_latency = sum(latencies) / len(latencies)
        
        non_null = sum(1 for d in task.collected_data if d.value is not None)
        completeness = (non_null / total * 100) if total > 0 else 0
        
        executions = len(task.execution_times)
        failed = sum(1 for d in task.collected_data if d.quality.value == "bad")
        stability = ((executions - failed) / executions * 100) if executions > 0 else 0
        
        return CollectionEvaluationResult(
            task_id=task_id,
            success_rate=success_rate,
            avg_latency_ms=avg_latency,
            max_latency_ms=max(latencies),
            min_latency_ms=min(latencies),
            data_completeness=completeness,
            task_stability=stability,
        )
    
    def _create_client(self, config: DataSourceConfig) -> BaseProtocolClient:
        """创建协议客户端"""
        conn = config.connection_params
        
        if config.protocol_type == ProtocolType.MODBUS_TCP:
            return ModbusTcpClient(
                host=conn.host,
                port=conn.port,
                timeout=conn.timeout,
                **conn.extra or {},
            )
        elif config.protocol_type == ProtocolType.MODBUS_RTU:
            return ModbusRtuClient(
                port=conn.host,
                **conn.extra or {},
            )
        elif config.protocol_type == ProtocolType.OPC_UA:
            return OpcUaClient(
                host=conn.host,
                port=conn.port,
                username=conn.username,
                password=conn.password,
                **conn.extra or {},
            )
        elif config.protocol_type == ProtocolType.MQTT:
            return MqttClient(
                host=conn.host,
                port=conn.port,
                username=conn.username,
                password=conn.password,
                **conn.extra or {},
            )
        elif config.protocol_type == ProtocolType.HTTP:
            return HttpClient(
                host=conn.host,
                port=conn.port,
                username=conn.username,
                password=conn.password,
                **conn.extra or {},
            )
        elif config.protocol_type == ProtocolType.SQL:
            return SqlClient(
                host=conn.host,
                port=conn.port,
                username=conn.username,
                password=conn.password,
                database=conn.extra.get("database") if conn.extra else "",
                **conn.extra or {},
            )
        else:
            raise ValueError(f"不支持的协议类型: {config.protocol_type}")
    
    def _create_trigger(
        self, 
        task_id: str,
        trigger_config,
        callback,
    ) -> BaseTrigger:
        """创建触发器"""
        if trigger_config.trigger_type == TriggerType.CRON:
            return CronTrigger(
                trigger_id=task_id,
                callback=callback,
                cron_expression=trigger_config.cron_expression or "0 * * * *",
            )
        elif trigger_config.trigger_type == TriggerType.EVENT:
            return EventTrigger(
                trigger_id=task_id,
                callback=callback,
                event_type=trigger_config.event_type or "data_change",
                condition=trigger_config.event_condition,
            )
        else:
            return ManualTrigger(
                trigger_id=task_id,
                callback=callback,
            )


task_manager = TaskManager()
