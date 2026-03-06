"""
能效诊断模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import EnergyProblemType, SeverityLevel, TaskStatus


class EnergyProblem(BaseModel):
    """能耗问题"""
    
    problem_id: str = Field(..., description="问题ID")
    problem_type: EnergyProblemType = Field(..., description="问题类型")
    start_time: datetime = Field(..., description="问题开始时间")
    end_time: datetime = Field(..., description="问题结束时间")
    duration_hours: float = Field(..., description="持续时长(小时)")
    impact_energy: float = Field(..., description="影响能耗量(kWh)")
    severity: SeverityLevel = Field(..., description="严重程度")
    affected_equipment: List[str] = Field(default_factory=list, description="影响的设备")
    description: str = Field(..., description="问题描述")
    suggestion: str = Field(..., description="优化建议")
    confidence: float = Field(default=0.8, description="置信度(0-1)")


class EnergyTrendData(BaseModel):
    """能耗趋势数据"""
    
    timestamp: datetime = Field(..., description="时间戳")
    energy_consumption: float = Field(..., description="能耗值(kWh)")
    power_demand: Optional[float] = Field(None, description="功率需求(kW)")
    temperature: Optional[float] = Field(None, description="温度")
    humidity: Optional[float] = Field(None, description="湿度")


class PeakValleyAnalysis(BaseModel):
    """峰谷分析"""
    
    peak_hours: List[int] = Field(..., description="峰值时段")
    valley_hours: List[int] = Field(..., description="谷值时段")
    peak_energy: float = Field(..., description="峰值能耗(kWh)")
    valley_energy: float = Field(..., description="谷值能耗(kWh)")
    peak_ratio: float = Field(..., description="峰值占比(%)")
    valley_ratio: float = Field(..., description="谷值占比(%)")
    peak_shift_potential: float = Field(..., description="削峰填谷潜力(kWh)")


class ComparisonAnalysis(BaseModel):
    """同比环比分析"""
    
    current_period_energy: float = Field(..., description="当期能耗(kWh)")
    previous_period_energy: float = Field(..., description="上期能耗(kWh)")
    yoy_energy: Optional[float] = Field(None, description="同比能耗(kWh)")
    mom_change: float = Field(..., description="环比变化(%)")
    yoy_change: Optional[float] = Field(None, description="同比变化(%)")
    trend: str = Field(..., description="趋势：increase/decrease/stable")


class EnergySavingCalculation(BaseModel):
    """节能量计算"""
    
    baseline_energy: float = Field(..., description="基准能耗(kWh)")
    actual_energy: float = Field(..., description="实际能耗(kWh)")
    saving_energy: float = Field(..., description="节能量(kWh)")
    saving_rate: float = Field(..., description="节能率(%)")
    saving_cost: float = Field(..., description="节约成本(元)")
    carbon_reduction: float = Field(..., description="碳减排(kgCO2)")
    calculation_method: str = Field(..., description="计算方法")


class EnergyDiagnosisInput(BaseModel):
    """能效诊断输入"""
    
    diagnosis_name: str = Field(..., description="诊断名称")
    start_time: datetime = Field(..., description="诊断开始时间")
    end_time: datetime = Field(..., description="诊断结束时间")
    energy_data: Optional[List[Dict[str, Any]]] = Field(None, description="能耗数据")
    equipment_ids: List[str] = Field(default_factory=list, description="设备ID列表")
    baseline_period_start: Optional[datetime] = Field(None, description="基准期开始")
    baseline_period_end: Optional[datetime] = Field(None, description="基准期结束")
    electricity_price: float = Field(default=0.8, description="电价(元/kWh)")
    carbon_factor: float = Field(default=0.5, description="碳排放因子(kgCO2/kWh)")
    problem_detection_config: Optional[Dict[str, Any]] = Field(
        None, description="问题检测配置"
    )


class DiagnosisTaskCreate(BaseModel):
    """创建诊断任务请求"""
    
    diagnosis_name: str = Field(..., min_length=1, max_length=100, description="诊断名称")
    start_time: datetime = Field(..., description="诊断开始时间")
    end_time: datetime = Field(..., description="诊断结束时间")
    equipment_ids: List[str] = Field(default_factory=list, description="设备ID列表")
    electricity_price: float = Field(default=0.8, ge=0, description="电价")
    description: Optional[str] = Field(None, description="描述")


class EnergyDiagnosisOutput(BaseModel):
    """能效诊断输出"""
    
    diagnosis_id: str = Field(..., description="诊断ID")
    diagnosis_name: str = Field(..., description="诊断名称")
    status: TaskStatus = Field(..., description="诊断状态")
    time_range: Dict[str, datetime] = Field(..., description="诊断时间范围")
    total_energy_consumption: float = Field(..., description="总能耗(kWh)")
    avg_power_demand: float = Field(..., description="平均功率需求(kW)")
    max_power_demand: float = Field(..., description="最大功率需求(kW)")
    energy_trend: List[EnergyTrendData] = Field(
        default_factory=list, description="能耗趋势数据"
    )
    peak_valley_analysis: Optional[PeakValleyAnalysis] = Field(
        None, description="峰谷分析"
    )
    comparison_analysis: Optional[ComparisonAnalysis] = Field(
        None, description="同比环比分析"
    )
    identified_problems: List[EnergyProblem] = Field(
        default_factory=list, description="识别的能耗问题"
    )
    energy_saving: Optional[EnergySavingCalculation] = Field(
        None, description="节能量计算"
    )
    energy_saving_potential: float = Field(default=0, description="节能潜力(kWh)")
    recommendations: List[str] = Field(default_factory=list, description="优化建议")
    report_url: Optional[str] = Field(None, description="诊断报告URL")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class DiagnosisEvaluationResult(BaseModel):
    """诊断评估结果"""
    
    diagnosis_id: str = Field(..., description="诊断ID")
    problem_accuracy: float = Field(..., description="问题识别准确率(%)")
    saving_calculation_error: float = Field(..., description="节能量计算误差(%)")
    diagnosis_coverage: float = Field(..., description="诊断覆盖率(%)")
    report_completeness: float = Field(..., description="报告完整性(%)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
