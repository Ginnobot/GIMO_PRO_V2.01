"""
冻水机组 COP 推理模块 - 数据模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime


class ChillerCopReport(BaseModel):
    """冻水机组 COP 推理报告"""
    model_id: str = Field(..., description="模型ID")
    data_source: str = Field(..., description="数据来源: converted/upload/realtime")
    record_id: Optional[str] = Field(None, description="转换记录ID（如适用）")
    sample_count: int = Field(0, description="有效样本数")
    model_info: Dict[str, Any] = Field(default_factory=dict, description="模型信息")
    heatmap_data: Dict[str, Any] = Field(default_factory=dict, description="PLR-T_cw_in 热力图数据")
    contour_data: Dict[str, Any] = Field(default_factory=dict, description="等高线图数据")
    high_efficiency_zones: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="高效区间列表，含变量边界"
    )
    eval_metrics: Dict[str, Any] = Field(default_factory=dict, description="评估指标 R²、MAE、inference_method 等")
    cop_stats: Dict[str, float] = Field(
        default_factory=dict,
        description="COP 统计：最大值、最小值、平均值、波动率(%)"
    )
    current_operating_point: Optional[Dict[str, Any]] = Field(
        None,
        description="最新工况点，用于基于当前环境推荐高效区间"
    )
    valid_data: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="映射过滤后的有效数据列表，供前端展示"
    )
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class HighEfficiencyZone(BaseModel):
    """高效区间定义"""
    plr_min: float = Field(..., description="PLR 下限")
    plr_max: float = Field(..., description="PLR 上限")
    t_cw_in_min: float = Field(..., description="冷却水进水温度下限 °C")
    t_cw_in_max: float = Field(..., description="冷却水进水温度上限 °C")
    avg_cop: float = Field(0, description="区间平均 COP")
    threshold_cop: float = Field(0, description="阈值 COP (如最高95%)")
    description: str = Field("", description="文字描述")
