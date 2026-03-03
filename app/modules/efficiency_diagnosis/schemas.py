"""
能效诊断模块 - 数据模型
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


class SeverityLevel(str, Enum):
    """问题严重程度"""
    INFO = "info"           # 信息提示
    WARNING = "warning"     # 警告
    CRITICAL = "critical"   # 严重
    

class ProblemCategory(str, Enum):
    """问题类别"""
    LOW_COP = "low_cop"                     # COP过低
    HIGH_ENERGY = "high_energy"             # 能耗过高
    TEMP_ABNORMAL = "temp_abnormal"         # 温度异常
    PRESSURE_ABNORMAL = "pressure_abnormal" # 压力异常
    LOAD_IMBALANCE = "load_imbalance"       # 负载不均衡
    EQUIPMENT_INEFFICIENT = "equipment_inefficient"  # 设备低效
    CONTROL_DEVIATION = "control_deviation" # 控制偏差
    PHYSICAL_CONSTRAINT = "physical_constraint"  # 物理约束违反


class DiagnosisProblem(BaseModel):
    """诊断问题"""
    
    problem_id: str = Field(..., description="问题ID")
    category: ProblemCategory = Field(..., description="问题类别")
    severity: SeverityLevel = Field(..., description="严重程度")
    title: str = Field(..., description="问题标题")
    description: str = Field(..., description="问题描述")
    affected_equipment: List[str] = Field(default=[], description="受影响设备")
    affected_parameters: List[str] = Field(default=[], description="相关参数")
    current_value: Optional[float] = Field(None, description="当前值")
    expected_range: Optional[str] = Field(None, description="期望范围")
    duration_minutes: float = Field(0, description="持续时间(分钟)")
    first_occurrence: Optional[str] = Field(None, description="首次发生时间")
    last_occurrence: Optional[str] = Field(None, description="最后发生时间")
    occurrence_count: int = Field(1, description="发生次数")
    energy_loss_kwh: float = Field(0, description="估计能耗损失(kWh)")
    cop_impact: float = Field(0, description="对COP的影响")


class OptimizationStrategy(BaseModel):
    """优化策略"""
    
    strategy_id: str = Field(..., description="策略ID")
    title: str = Field(..., description="策略标题")
    description: str = Field(..., description="策略描述")
    target_problems: List[str] = Field(default=[], description="针对的问题类别")
    implementation_steps: List[str] = Field(default=[], description="实施步骤")
    expected_cop_improvement: float = Field(0, description="预期COP提升")
    expected_energy_saving_percent: float = Field(0, description="预期节能百分比")
    priority: int = Field(1, description="优先级(1最高)")
    difficulty: str = Field("medium", description="实施难度: easy/medium/hard")
    parameters_to_adjust: List[Dict[str, Any]] = Field(default=[], description="需调整的参数")


class COPImprovementPotential(BaseModel):
    """COP提升空间评估"""
    
    current_avg_cop: float = Field(..., description="当前平均COP")
    best_observed_cop: float = Field(..., description="观测到的最佳COP")
    theoretical_max_cop: float = Field(6.0, description="理论最大COP")
    achievable_cop: float = Field(..., description="可达到的COP")
    improvement_potential: float = Field(..., description="提升空间(绝对值)")
    improvement_percent: float = Field(..., description="提升空间(百分比)")
    limiting_factors: List[str] = Field(default=[], description="限制因素")
    key_actions: List[str] = Field(default=[], description="关键改进措施")


class DiagnosisReport(BaseModel):
    """诊断报告"""
    
    report_id: str = Field(..., description="报告ID")
    generated_at: datetime = Field(default_factory=datetime.now)
    data_period: Dict[str, str] = Field(default={}, description="数据周期")
    total_records: int = Field(0, description="分析记录数")
    
    # 总体评分
    overall_score: float = Field(0, description="综合评分(0-100)")
    cop_score: float = Field(0, description="COP评分")
    stability_score: float = Field(0, description="稳定性评分")
    efficiency_score: float = Field(0, description="效率评分")
    
    # 问题列表
    problems: List[DiagnosisProblem] = Field(default=[], description="诊断问题列表")
    problem_summary: Dict[str, int] = Field(default={}, description="问题汇总")
    
    # 优化建议
    optimization_strategies: List[OptimizationStrategy] = Field(default=[], description="优化策略")
    
    # COP提升空间
    cop_improvement: Optional[COPImprovementPotential] = Field(None, description="COP提升空间")
    
    # 统计信息
    statistics: Dict[str, Any] = Field(default={}, description="统计信息")


class PhysicalConstraint(BaseModel):
    """物理约束规则"""
    
    constraint_id: str = Field(..., description="约束ID")
    name: str = Field(..., description="约束名称")
    description: str = Field(..., description="约束描述")
    parameter_id: str = Field(..., description="参数ID")
    min_value: Optional[float] = Field(None, description="最小值")
    max_value: Optional[float] = Field(None, description="最大值")
    related_parameters: List[str] = Field(default=[], description="相关参数")
    check_expression: Optional[str] = Field(None, description="检查表达式")


class AnalysisMode(str, Enum):
    """分析模式"""
    PRE_SALES = "pre_sales"          # 售前预测分析
    OPERATION = "operation"           # 过程运维分析
    AI_COMPARISON = "ai_comparison"   # AI控制对比分析


class AIControlStats(BaseModel):
    """AI控制统计"""
    
    mode: int = Field(..., description="控制模式: 0=未启用AI, 1=已启用AI")
    mode_name: str = Field(..., description="模式名称")
    record_count: int = Field(0, description="记录数")
    duration_hours: float = Field(0, description="运行时长(小时)")
    
    # COP统计
    avg_cop: float = Field(0, description="平均COP")
    max_cop: float = Field(0, description="最高COP")
    min_cop: float = Field(0, description="最低COP")
    cop_std: float = Field(0, description="COP标准差")
    
    # 能耗统计
    total_energy_kwh: float = Field(0, description="总能耗(kWh)")
    total_cooling_kwh: float = Field(0, description="总制冷量(kWh)")
    avg_power_kw: float = Field(0, description="平均功率(kW)")
    
    # 稳定性
    cop_stability_score: float = Field(0, description="COP稳定性评分")


class ConditionRange(BaseModel):
    """工况范围"""
    min_value: float = Field(0, description="最小值")
    max_value: float = Field(0, description="最大值")
    avg_value: float = Field(0, description="平均值")
    std_value: float = Field(0, description="标准差")


class OperatingCondition(BaseModel):
    """运行工况"""
    outdoor_temp: Optional[ConditionRange] = Field(None, description="室外温度范围")
    outdoor_humidity: Optional[ConditionRange] = Field(None, description="室外湿度范围")
    load_rate: Optional[ConditionRange] = Field(None, description="负荷率范围")
    cooling_load: Optional[ConditionRange] = Field(None, description="冷负荷范围")
    similarity_score: float = Field(0, description="工况相似度评分(0-100)")




class ConditionMatchedPair(BaseModel):
    """同工况匹配对（含原始数据详情）"""
    pair_id: int = Field(0, description="匹配对序号")
    without_ai_timestamp: str = Field("", description="未启用AI时间点")
    with_ai_timestamp: str = Field("", description="启用AI时间点")
    without_ai_cop: float = Field(0, description="未启用AI时COP")
    with_ai_cop: float = Field(0, description="启用AI时COP")
    cop_improvement: float = Field(0, description="COP提升")
    cop_improvement_percent: float = Field(0, description="COP提升百分比")
    similarity: float = Field(0, description="工况相似度")
    
    # 未启用AI原始数据
    without_ai_data: Dict[str, Any] = Field(default={}, description="未启用AI原始记录")
    # 启用AI原始数据
    with_ai_data: Dict[str, Any] = Field(default={}, description="启用AI原始记录")
    # 工况参数差异
    condition_diff: Dict[str, Any] = Field(default={}, description="工况参数差异")


class ConditionMatchedComparison(BaseModel):
    """同工况对比结果"""
    comparable_pairs: int = Field(0, description="可比较的数据对数")
    avg_similarity: float = Field(0, description="平均相似度")
    without_ai_avg_cop: float = Field(0, description="未启用AI平均COP")
    with_ai_avg_cop: float = Field(0, description="启用AI平均COP")
    cop_improvement: float = Field(0, description="COP提升值")
    avg_cop_improvement_percent: float = Field(0, description="平均COP提升百分比")
    message: str = Field("", description="分析说明")
    
    # 匹配工况的差异统计（证明工况相似）
    condition_diff_stats: Dict[str, Any] = Field(default={}, description="匹配工况差异统计")
    
    # 匹配的数据对详情（最多显示10条）
    matched_pairs: List[ConditionMatchedPair] = Field(default=[], description="匹配的数据对详情")


class ParameterDifference(BaseModel):
    """参数差异"""
    parameter: str = Field(..., description="参数ID")
    parameter_name: str = Field("", description="参数中文名")
    without_ai_avg: float = Field(0, description="非AI模式平均值")
    without_ai_std: float = Field(0, description="非AI模式标准差")
    with_ai_avg: float = Field(0, description="AI模式平均值")
    with_ai_std: float = Field(0, description="AI模式标准差")
    difference: float = Field(0, description="差异值(AI - 非AI)")
    difference_percent: float = Field(0, description="差异百分比")
    stability_note: str = Field("", description="稳定性说明")
    impact_on_cop: str = Field("", description="对COP的影响说明")
    unit: str = Field("", description="单位")


class ParameterDifferenceAnalysis(BaseModel):
    """参数差异分析"""
    # 环境参数差异
    environment_params: List[ParameterDifference] = Field(default=[], description="环境参数差异")
    # 冷负荷差异
    cooling_load_params: List[ParameterDifference] = Field(default=[], description="冷负荷参数差异")
    # 控制参数（设定值）差异
    control_setpoint_params: List[ParameterDifference] = Field(default=[], description="控制参数差异")
    # 拓扑方案差异
    topology_analysis: Dict[str, Any] = Field(default={}, description="拓扑方案分析")
    # 设备启停状态差异
    equipment_status_params: List[ParameterDifference] = Field(default=[], description="设备启停差异")
    # 主要原因总结
    primary_cause: str = Field("", description="COP差异的主要原因")
    secondary_causes: List[str] = Field(default=[], description="次要原因")


class AIComparisonResult(BaseModel):
    """AI控制对比结果"""
    
    comparison_id: str = Field(..., description="对比ID")
    
    # 总体统计数据
    without_ai: Optional[AIControlStats] = Field(None, description="未启用AI统计")
    with_ai: Optional[AIControlStats] = Field(None, description="启用AI统计")
    
    # 总体对比结果
    cop_improvement: float = Field(0, description="COP提升值")
    cop_improvement_percent: float = Field(0, description="COP提升百分比")
    energy_saving_kwh: float = Field(0, description="节能量(kWh)")
    energy_saving_percent: float = Field(0, description="节能百分比")
    stability_improvement: float = Field(0, description="稳定性提升")
    
    # 同工况对比（核心结果）
    condition_matched: Optional[ConditionMatchedComparison] = Field(None, description="同工况对比结果")
    
    # 参数差异分析
    parameter_difference: Optional[ParameterDifferenceAnalysis] = Field(None, description="参数差异分析")
    
    # 分析结论
    conclusion: str = Field("", description="分析结论")
    recommendations: List[str] = Field(default=[], description="改进建议")


class SegmentInfluenceFactor(BaseModel):
    """分段关键影响因素"""
    factor_name: str = Field(..., description="因素名称")
    factor_id: str = Field("", description="因素ID")
    start_value: float = Field(0, description="时段开始值")
    end_value: float = Field(0, description="时段结束值")
    avg_value: float = Field(0, description="时段平均值")
    change_amount: float = Field(0, description="变化量")
    change_percent: float = Field(0, description="变化百分比")
    change_direction: str = Field("", description="变化方向：上升/下降/稳定")
    impact_note: str = Field("", description="影响说明")


class AnomalyTimeSegment(BaseModel):
    """异常时间分段"""
    segment_id: int = Field(..., description="分段ID")
    start_time: str = Field(..., description="开始时间")
    end_time: str = Field(..., description="结束时间")
    duration_minutes: float = Field(0, description="持续时间(分钟)")
    avg_value: float = Field(0, description="分段平均值(异常参数)")
    min_value: float = Field(0, description="分段最小值")
    max_value: float = Field(0, description="分段最大值")
    data_points: int = Field(0, description="数据点数")
    segment_cop_avg: float = Field(0, description="分段系统COP均值")
    baseline_cop: float = Field(0, description="基线COP")
    cop_diff_from_baseline: float = Field(0, description="与基线COP差异(百分比)")
    influence_factors: List[SegmentInfluenceFactor] = Field(default_factory=list, description="关键影响因素")


class AnomalyParamValue(BaseModel):
    """异常现象相关采集参数值"""
    param_id: str = Field(..., description="参数ID")
    param_name: str = Field(..., description="参数名称")
    avg_value: float = Field(0, description="平均值")
    min_value: float = Field(0, description="最小值")
    max_value: float = Field(0, description="最大值")
    unit: str = Field("", description="单位")


class ControlActionSuggestion(BaseModel):
    """控制动作建议"""
    control_param_id: str = Field(..., description="控制参数ID")
    control_param_name: str = Field(..., description="控制参数名称")
    current_value: float = Field(0, description="当前平均值")
    suggested_value: float = Field(0, description="建议值")
    adjustment_direction: str = Field("", description="调整方向：上调/下调/维持")
    adjustment_amount: float = Field(0, description="调整幅度")
    unit: str = Field("", description="单位")
    reason: str = Field("", description="调整原因")


class AnomalyRecord(BaseModel):
    """异常/不良现象记录"""
    anomaly_id: str = Field(..., description="异常ID")
    anomaly_type: str = Field(..., description="异常类型")
    parameter: str = Field(..., description="相关参数")
    parameter_name: str = Field("", description="参数中文名")
    severity: str = Field("warning", description="严重程度")
    start_time: str = Field("", description="最早开始时间")
    end_time: str = Field("", description="最晚结束时间")
    duration_minutes: float = Field(0, description="总持续时间(分钟)")
    occurrence_count: int = Field(1, description="发生次数/分段数")
    avg_value: float = Field(0, description="异常期间平均值")
    expected_range: str = Field("", description="正常范围")
    impact_description: str = Field("", description="影响描述")
    time_segments: List[AnomalyTimeSegment] = Field(default=[], description="具体时间分段列表")
    related_params: List[AnomalyParamValue] = Field(default_factory=list, description="相关采集参数值")
    control_suggestions: List[ControlActionSuggestion] = Field(default_factory=list, description="控制动作建议")


class EquipmentPerformance(BaseModel):
    """设备性能分析"""
    equipment_id: str = Field(..., description="设备ID")
    equipment_name: str = Field("", description="设备名称")
    equipment_type: str = Field("", description="设备类型")
    
    # 运行统计
    running_hours: float = Field(0, description="运行时长(小时)")
    running_rate: float = Field(0, description="运行率(%)")
    
    # 效率指标
    avg_efficiency: float = Field(0, description="平均效率")
    efficiency_rating: str = Field("良好", description="效率评级: 优秀/良好/一般/较差")
    
    # 负载情况
    avg_load_rate: float = Field(0, description="平均负载率(%)")
    optimal_load_range: str = Field("70%-85%", description="最佳负载区间")
    load_rating: str = Field("正常", description="负载评级")
    
    # 问题统计
    anomaly_count: int = Field(0, description="异常次数")
    anomaly_duration_minutes: float = Field(0, description="异常总时长(分钟)")


class ControlParameterAnalysis(BaseModel):
    """控制参数与效果分析"""
    parameter_id: str = Field(..., description="参数ID")
    parameter_name: str = Field("", description="参数名称")
    
    # 当前状态
    current_avg: float = Field(0, description="当前平均值")
    current_range: str = Field("", description="当前范围")
    
    # 推荐设定
    recommended_value: float = Field(0, description="推荐设定值")
    recommended_range: str = Field("", description="推荐范围")
    
    # 相关性分析
    cop_correlation: float = Field(0, description="与COP的相关系数")
    correlation_direction: str = Field("", description="正相关/负相关")
    
    # 优化建议
    adjustment_suggestion: str = Field("", description="调整建议")
    expected_cop_impact: float = Field(0, description="预期COP影响")


class TimeSeriesPoint(BaseModel):
    """时序数据点"""
    timestamp: str = Field(..., description="时间戳")
    value: float = Field(0, description="数值")
    is_anomaly: bool = Field(False, description="是否异常")


class TimeSeriesData(BaseModel):
    """时序数据"""
    parameter: str = Field(..., description="参数名")
    parameter_name: str = Field("", description="参数中文名")
    data_points: List[TimeSeriesPoint] = Field(default=[], description="数据点")
    baseline_value: float = Field(0, description="基准值")
    upper_limit: float = Field(0, description="上限")
    lower_limit: float = Field(0, description="下限")


class PreSalesAnalysis(BaseModel):
    """售前预测分析（增强版）"""
    
    analysis_id: str = Field(..., description="分析ID")
    total_records: int = Field(0, description="分析数据总量")
    data_period: Dict[str, str] = Field(default={}, description="数据时间范围")
    
    # 基线数据
    baseline_cop: float = Field(0, description="基线COP")
    baseline_energy_kwh: float = Field(0, description="基线能耗")
    best_cop: float = Field(0, description="最佳COP")
    worst_cop: float = Field(0, description="最差COP")
    cop_std: float = Field(0, description="COP标准差")
    
    # 预测数据
    predicted_cop: float = Field(0, description="预测优化后COP")
    predicted_energy_saving_percent: float = Field(0, description="预测节能百分比")
    predicted_annual_saving_kwh: float = Field(0, description="预测年节能量(kWh)")
    predicted_cost_saving_yuan: float = Field(0, description="预测年节省费用(元)")
    
    # 投资回报
    electricity_price: float = Field(0.8, description="电价(元/kWh)")
    payback_period_months: Optional[float] = Field(None, description="投资回报期(月)")
    
    # 设备性能分析
    equipment_performance: List[EquipmentPerformance] = Field(default=[], description="设备性能列表")
    
    # 不良现象识别
    anomalies: List[AnomalyRecord] = Field(default=[], description="不良现象列表")
    anomaly_summary: Dict[str, Any] = Field(default={}, description="异常汇总统计")
    
    # 控制参数分析（设定值与效果关系）
    control_analysis: List[ControlParameterAnalysis] = Field(default=[], description="控制参数分析")
    
    # 时序数据（用于图表）
    time_series: Dict[str, Any] = Field(default={}, description="时序数据")
    
    # 优化潜力分析
    optimization_potential: List[Dict[str, Any]] = Field(default=[], description="优化潜力明细")


class OperationAnalysis(BaseModel):
    """过程运维分析"""
    
    analysis_id: str = Field(..., description="分析ID")
    analysis_period: Dict[str, str] = Field(default={}, description="分析周期")
    
    # 运行状态
    running_hours: float = Field(0, description="运行时长(小时)")
    equipment_status: Dict[str, Any] = Field(default={}, description="设备运行状态")
    
    # 实时指标
    current_cop: float = Field(0, description="当前COP")
    cop_trend: str = Field("stable", description="COP趋势: up/down/stable")
    
    # 异常检测
    anomalies: List[Dict[str, Any]] = Field(default=[], description="异常记录")
    
    # 运维建议
    maintenance_suggestions: List[str] = Field(default=[], description="运维建议")
