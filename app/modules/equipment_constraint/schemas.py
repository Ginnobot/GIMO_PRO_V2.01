"""
设备约束推理模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import ConstraintType, TaskStatus


class EquipmentConstraint(BaseModel):
    """设备约束"""
    
    constraint_id: str = Field(..., description="约束ID")
    constraint_type: ConstraintType = Field(..., description="约束类型")
    constraint_name: str = Field(..., description="约束名称")
    limit_value: float = Field(..., description="约束极限值")
    unit: str = Field(..., description="单位")
    is_hard_constraint: bool = Field(default=True, description="是否硬约束")
    confidence: float = Field(default=0.9, description="约束置信度(0-1)")
    inference_method: str = Field(default="statistical", description="推理方法")
    valid_from: Optional[datetime] = Field(None, description="有效开始时间")
    valid_until: Optional[datetime] = Field(None, description="有效结束时间")


class ConstraintViolation(BaseModel):
    """约束违规记录"""
    
    violation_id: str = Field(..., description="违规ID")
    constraint_type: ConstraintType = Field(..., description="违规约束类型")
    violation_time: datetime = Field(..., description="违规时间")
    actual_value: float = Field(..., description="实际值")
    limit_value: float = Field(..., description="约束值")
    deviation: float = Field(..., description="偏差")
    severity: str = Field(..., description="严重程度")
    duration_minutes: float = Field(default=0, description="持续时间(分钟)")


class ConstraintInferenceInput(BaseModel):
    """约束推理输入"""
    
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    operation_data: List[Dict[str, Any]] = Field(..., description="运行数据")
    design_specs: Optional[Dict[str, Any]] = Field(None, description="设计参数")
    constraint_types: List[ConstraintType] = Field(
        default_factory=list, 
        description="需要推理的约束类型"
    )


class ConstraintTaskCreate(BaseModel):
    """创建约束推理任务请求"""
    
    task_name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    constraint_types: List[ConstraintType] = Field(
        default_factory=lambda: [
            ConstraintType.MAX_LOAD,
            ConstraintType.MIN_LOAD,
            ConstraintType.MAX_TEMPERATURE,
        ],
        description="约束类型"
    )
    description: Optional[str] = Field(None, description="描述")


class ConstraintInferenceOutput(BaseModel):
    """约束推理输出"""
    
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: TaskStatus = Field(..., description="任务状态")
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field(..., description="设备名称")
    constraints: List[EquipmentConstraint] = Field(
        default_factory=list, description="设备约束列表"
    )
    constraint_violations: List[ConstraintViolation] = Field(
        default_factory=list, description="约束违规记录"
    )
    constraint_summary: Dict[str, Any] = Field(
        default_factory=dict, description="约束摘要"
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class ConstraintEvaluationResult(BaseModel):
    """约束评估结果"""
    
    task_id: str = Field(..., description="任务ID")
    constraint_accuracy: float = Field(..., description="约束准确率(%)")
    violation_detection_rate: float = Field(..., description="违规检测率(%)")
    false_positive_rate: float = Field(..., description="误报率(%)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
