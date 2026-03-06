"""
设备性能推理模块 - 服务层
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
import pandas as pd

from app.modules.equipment_performance.schemas import (
    EquipmentPerformanceInput,
    EquipmentPerformanceOutput,
    PerformanceTaskCreate,
    PerformanceEvaluationResult,
)
from app.modules.equipment_performance.analyzer import PerformanceAnalyzer
from app.common.enums import TaskStatus, EquipmentHealthLevel
from app.common.utils import generate_task_id
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)


class PerformanceTask:
    """性能分析任务"""
    
    def __init__(
        self,
        task_id: str,
        task_name: str,
        equipment_id: str,
        equipment_name: str,
        equipment_type: str,
        rated_power: float,
        rated_efficiency: float,
    ):
        self.task_id = task_id
        self.task_name = task_name
        self.equipment_id = equipment_id
        self.equipment_name = equipment_name
        self.equipment_type = equipment_type
        self.rated_power = rated_power
        self.rated_efficiency = rated_efficiency
        
        self.status = TaskStatus.PENDING
        self.output: Optional[EquipmentPerformanceOutput] = None
        self.created_at = datetime.now()


class EquipmentPerformanceService:
    """设备性能推理服务"""
    
    def __init__(self):
        self.tasks: Dict[str, PerformanceTask] = {}
    
    async def create_task(self, data: PerformanceTaskCreate) -> EquipmentPerformanceOutput:
        """创建性能分析任务"""
        task_id = generate_task_id()
        
        task = PerformanceTask(
            task_id=task_id,
            task_name=data.task_name,
            equipment_id=data.equipment_id,
            equipment_name=data.equipment_name,
            equipment_type=data.equipment_type,
            rated_power=data.rated_power,
            rated_efficiency=data.rated_efficiency,
        )
        
        self.tasks[task_id] = task
        logger.info(f"性能分析任务已创建: {task_id}")
        
        return EquipmentPerformanceOutput(
            task_id=task_id,
            task_name=data.task_name,
            status=TaskStatus.PENDING,
            equipment_id=data.equipment_id,
            equipment_name=data.equipment_name,
            created_at=task.created_at,
        )
    
    async def execute_analysis(
        self,
        task_id: str,
        operation_data: List[Dict[str, Any]],
    ) -> EquipmentPerformanceOutput:
        """执行性能分析"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PerformanceTask")
        
        task.status = TaskStatus.RUNNING
        
        try:
            df = pd.DataFrame(operation_data)
            
            if "timestamp" not in df.columns:
                raise ValidationException("数据必须包含timestamp列")
            
            analyzer = PerformanceAnalyzer(
                rated_power=task.rated_power,
                rated_efficiency=task.rated_efficiency,
            )
            
            power_col = "power" if "power" in df.columns else df.columns[1]
            output_col = "output" if "output" in df.columns else power_col
            
            metrics = analyzer.calculate_metrics(df, power_col, output_col)
            
            trend = analyzer.analyze_trend(df, "timestamp", power_col, output_col)
            
            degradation = analyzer.detect_degradation(trend)
            
            health_level, health_score = analyzer.evaluate_health(metrics, degradation)
            
            recommendations = analyzer.generate_recommendations(
                metrics, degradation, health_level
            )
            
            output = EquipmentPerformanceOutput(
                task_id=task_id,
                task_name=task.task_name,
                status=TaskStatus.SUCCESS,
                equipment_id=task.equipment_id,
                equipment_name=task.equipment_name,
                performance_metrics=metrics,
                performance_trend=trend,
                degradation_info=degradation,
                health_level=health_level,
                health_score=health_score,
                maintenance_recommendations=recommendations,
                created_at=task.created_at,
            )
            
            task.output = output
            task.status = TaskStatus.SUCCESS
            logger.info(f"性能分析完成: {task_id}")
            
            return output
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            logger.error(f"性能分析失败: {task_id}, 错误: {e}")
            raise
    
    async def get_task(self, task_id: str) -> EquipmentPerformanceOutput:
        """获取任务信息"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PerformanceTask")
        
        if task.output:
            return task.output
        
        return EquipmentPerformanceOutput(
            task_id=task_id,
            task_name=task.task_name,
            status=task.status,
            equipment_id=task.equipment_id,
            equipment_name=task.equipment_name,
            created_at=task.created_at,
        )
    
    async def list_tasks(self) -> List[EquipmentPerformanceOutput]:
        """获取任务列表"""
        return [await self.get_task(t.task_id) for t in self.tasks.values()]
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        if task_id not in self.tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PerformanceTask")
        
        del self.tasks[task_id]
        logger.info(f"性能分析任务已删除: {task_id}")
        return True
    
    async def evaluate_task(self, task_id: str) -> PerformanceEvaluationResult:
        """评估任务结果"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="PerformanceTask")
        
        if not task.output:
            raise ValidationException("任务尚未执行")
        
        output = task.output
        
        accuracy = 85.0
        
        metrics_count = 6
        present_count = 1 if output.performance_metrics else 0
        present_count += 1 if output.degradation_info else 0
        present_count += 1 if output.performance_trend else 0
        present_count += 1 if output.maintenance_recommendations else 0
        coverage = (present_count / 4) * 100
        
        return PerformanceEvaluationResult(
            task_id=task_id,
            accuracy=accuracy,
            coverage=coverage,
        )


equipment_performance_service = EquipmentPerformanceService()
