"""
设备性能推理模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import EquipmentHealthLevel, TaskStatus


class PerformanceMetrics(BaseModel):
    """性能指标"""
    
    efficiency: float = Field(..., description="运行效率(%)")
    energy_efficiency: float = Field(..., description="能效比(COP/EER)")
    stability_index: float = Field(..., description="运行稳定性指数(0-1)")
    utilization_rate: float = Field(..., description="设备利用率(%)")
    availability: float = Field(..., description="设备可用率(%)")
    load_factor: float = Field(..., description="负载率(%)")


class PerformanceTrendPoint(BaseModel):
    """性能趋势点"""
    
    timestamp: datetime = Field(..., description="时间戳")
    efficiency: float = Field(..., description="效率")
    energy_consumption: float = Field(..., description="能耗")
    output_power: float = Field(..., description="输出功率")


class DegradationInfo(BaseModel):
    """性能衰减信息"""
    
    is_degrading: bool = Field(..., description="是否存在性能衰减")
    degradation_rate: float = Field(..., description="衰减率(%/月)")
    degradation_trend: str = Field(..., description="衰减趋势：accelerating/stable/decelerating")
    estimated_remaining_life: Optional[float] = Field(None, description="预计剩余寿命(月)")
    degradation_factors: List[str] = Field(default_factory=list, description="衰减因素")


class MaintenanceRecommendation(BaseModel):
    """维护建议"""
    
    priority: str = Field(..., description="优先级：high/medium/low")
    action: str = Field(..., description="建议措施")
    reason: str = Field(..., description="原因")
    estimated_impact: str = Field(..., description="预计影响")


class EquipmentPerformanceInput(BaseModel):
    """设备性能推理输入"""
    
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    equipment_type: str = Field(..., description="设备类型")
    rated_power: float = Field(..., description="额定功率(kW)")
    rated_efficiency: float = Field(..., description="额定效率")
    operation_data: List[Dict[str, Any]] = Field(..., description="运行数据")
    analysis_period_days: int = Field(default=30, description="分析周期(天)")


class PerformanceTaskCreate(BaseModel):
    """创建性能分析任务请求"""
    
    task_name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    equipment_type: str = Field(default="chiller", description="设备类型")
    rated_power: float = Field(default=100, description="额定功率(kW)")
    rated_efficiency: float = Field(default=0.9, description="额定效率")
    description: Optional[str] = Field(None, description="描述")


class EquipmentPerformanceOutput(BaseModel):
    """设备性能推理输出"""
    
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: TaskStatus = Field(..., description="任务状态")
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    performance_metrics: Optional[PerformanceMetrics] = Field(None, description="性能指标")
    performance_trend: List[PerformanceTrendPoint] = Field(
        default_factory=list, description="性能趋势"
    )
    degradation_info: Optional[DegradationInfo] = Field(None, description="衰减信息")
    health_level: EquipmentHealthLevel = Field(
        default=EquipmentHealthLevel.NORMAL, description="健康等级"
    )
    health_score: float = Field(default=0, description="健康评分(0-100)")
    maintenance_recommendations: List[MaintenanceRecommendation] = Field(
        default_factory=list, description="维护建议"
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class PerformanceEvaluationResult(BaseModel):
    """性能评估结果"""
    
    task_id: str = Field(..., description="任务ID")
    accuracy: float = Field(..., description="评估准确率(%)")
    coverage: float = Field(..., description="指标覆盖率(%)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
