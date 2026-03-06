"""
模型评估模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class EvaluationMetric(BaseModel):
    """评估指标"""
    
    metric_name: str = Field(..., description="指标名称")
    metric_value: float = Field(..., description="指标值")
    unit: Optional[str] = Field(None, description="单位")
    threshold: Optional[float] = Field(None, description="阈值")
    is_passed: bool = Field(default=True, description="是否达标")
    description: Optional[str] = Field(None, description="描述")


class ModuleEvaluation(BaseModel):
    """模块评估结果"""
    
    module_name: str = Field(..., description="模块名称")
    task_id: str = Field(..., description="任务ID")
    metrics: List[EvaluationMetric] = Field(..., description="评估指标列表")
    overall_score: float = Field(..., description="综合评分(0-100)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
    recommendations: List[str] = Field(default_factory=list, description="改进建议")


class EvaluationComparison(BaseModel):
    """评估对比"""
    
    comparison_id: str = Field(..., description="对比ID")
    module_name: str = Field(..., description="模块名称")
    evaluations: List[ModuleEvaluation] = Field(..., description="评估列表")
    best_task_id: str = Field(..., description="最优任务ID")
    comparison_summary: Dict[str, Any] = Field(..., description="对比摘要")


class EvaluationReport(BaseModel):
    """评估报告"""
    
    report_id: str = Field(..., description="报告ID")
    report_name: str = Field(..., description="报告名称")
    modules_evaluated: List[str] = Field(..., description="评估的模块")
    evaluations: List[ModuleEvaluation] = Field(..., description="评估结果")
    overall_platform_score: float = Field(..., description="平台综合评分")
    report_path: Optional[str] = Field(None, description="报告文件路径")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class EvaluationRequest(BaseModel):
    """评估请求"""
    
    module_name: str = Field(..., description="模块名称")
    task_id: str = Field(..., description="任务ID")
