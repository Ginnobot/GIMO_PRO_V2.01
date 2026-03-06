"""
COP能效诊断分析模块 - 数据模型
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class PowerConfig(BaseModel):
    """功率配置"""
    
    chiller_power_fields: List[str] = Field(
        default=[
            "Res_L_CH1_Power", "Res_L_CH2_Power",  # 低温冻水机组
            "Res_M_CH3_Power", "Res_M_CH4_Power",  # 中温冻水机组
        ],
        description="冷机功率字段列表"
    )
    chilled_pump_power_fields: List[str] = Field(
        default=[
            "Res_L_CHP1_Power", "Res_L_CHP2_Power",  # 低温冷冻水泵
            "Res_M_CHP3_Power", "Res_M_CHP4_Power",  # 中温冷冻水泵
        ],
        description="冷冻水泵功率字段列表"
    )
    cooling_pump_power_fields: List[str] = Field(
        default=[
            "Res_CWP1_Power", "Res_CWP2_Power",  # 冷却水泵
            "Res_CWP3_Power", "Res_CWP4_Power",
        ],
        description="冷却水泵功率字段列表"
    )
    tower_power_fields: List[str] = Field(
        default=[
            "Res_CT1_Power", "Res_CT2_Power", "Res_CT3_Power", "Res_CT4_Power",
            "Res_CT5_Power", "Res_CT6_Power", "Res_CT7_Power", "Res_CT8_Power",
        ],
        description="冷却塔功率字段列表"
    )
    cooling_cap_fields: List[str] = Field(
        default=[
            "Res_L_CoolingCap1", "Res_L_CoolingCap2",  # 低温制冷量
            "Res_M_CoolingCap1", "Res_M_CoolingCap2",  # 中温制冷量
        ],
        description="制冷量字段列表"
    )
    time_interval_minutes: float = Field(
        default=5.0,
        description="数据采集时间间隔(分钟)，用于计算用电量: kWh = kW × (分钟/60)"
    )
    
    # 兼容旧配置
    @property
    def pump_power_fields(self) -> List[str]:
        """所有水泵功率字段(冷冻泵+冷却泵)"""
        return self.chilled_pump_power_fields + self.cooling_pump_power_fields


class CopResult(BaseModel):
    """COP计算结果"""
    
    timestamp: str = Field(..., description="时间戳")
    cooling_power: float = Field(..., description="瞬时制冷功率(kW)")
    cooling_energy_kwh: float = Field(..., description="时段制冷量(kWh) = 制冷功率×时间间隔")
    total_power: float = Field(..., description="总功率(kW) = 冷机+冷冻泵+冷却泵+冷却塔")
    chiller_power: float = Field(..., description="冷机功率(kW)")
    chilled_pump_power: float = Field(default=0, description="冷冻水泵功率(kW)")
    cooling_pump_power: float = Field(default=0, description="冷却水泵功率(kW)")
    tower_power: float = Field(default=0, description="冷却塔功率(kW)")
    system_cop: float = Field(..., description="系统COP = 制冷功率/总功率")
    chiller_cop: float = Field(..., description="冷机COP = 制冷功率/冷机功率")
    energy_consumption_kwh: float = Field(..., description="时段用电量(kWh) = 总功率×时间间隔")


class FeatureWeight(BaseModel):
    """特征权重"""
    
    feature_name: str = Field(..., description="特征名称")
    weight: float = Field(..., description="权重系数")
    correlation: float = Field(..., description="与COP的相关系数")
    importance_rank: int = Field(..., description="重要性排名")
    description: Optional[str] = Field(None, description="特征描述")


class FeatureAnalysisResult(BaseModel):
    """特征分析结果"""
    
    analysis_id: str = Field(..., description="分析ID")
    total_features: int = Field(..., description="总特征数")
    selected_features: List[str] = Field(..., description="筛选后的特征")
    feature_weights: List[FeatureWeight] = Field(..., description="特征权重列表")
    cop_stats: Dict[str, float] = Field(..., description="COP统计信息")
    analysis_time: datetime = Field(default_factory=datetime.now)


class CleanedDataOutput(BaseModel):
    """清洗后的数据输出"""
    
    output_id: str = Field(..., description="输出ID")
    total_rows: int = Field(..., description="总行数")
    valid_rows: int = Field(..., description="有效行数")
    columns: List[str] = Field(..., description="输出列名")
    cop_column: str = Field(default="system_cop", description="COP列名")
    feature_columns: List[str] = Field(..., description="特征列名")
    data_path: Optional[str] = Field(None, description="数据文件路径")
    created_at: datetime = Field(default_factory=datetime.now)


class AnalysisConfig(BaseModel):
    """分析配置"""
    
    power_config: PowerConfig = Field(default_factory=PowerConfig)
    min_cop: float = Field(default=1.0, description="最小有效COP")
    max_cop: float = Field(default=10.0, description="最大有效COP")
    min_cooling_cap: float = Field(default=10.0, description="最小制冷量阈值(kW)")
    correlation_threshold: float = Field(default=0.1, description="相关性阈值")
    top_features: int = Field(default=20, description="保留的Top特征数")
