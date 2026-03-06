"""
设备性能推理模块 - 数据模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from enum import Enum


class DataSourceType(str, Enum):
    """数据源类型"""
    CONVERTED = "converted"      # 转换记录
    REALTIME = "realtime"        # 实时采集
    UPLOAD = "upload"            # 上传文件


class PreprocessStatus(BaseModel):
    """预处理状态"""
    total_rows: int = Field(0, description="原始行数")
    valid_rows: int = Field(0, description="有效行数")
    missing_filled: int = Field(0, description="缺失填充数")
    outliers_removed: int = Field(0, description="异常值剔除数")
    format_fixed: int = Field(0, description="格式修正数")


class FeatureStats(BaseModel):
    """特征统计"""
    feature_name: str = Field("", description="特征名")
    feature_id: str = Field("", description="特征ID")
    min_value: float = Field(0, description="最小值")
    max_value: float = Field(0, description="最大值")
    mean_value: float = Field(0, description="均值")
    std_value: float = Field(0, description="标准差")


class ModelInfo(BaseModel):
    """模型信息"""
    model_id: str = Field("", description="模型ID")
    version: str = Field("", description="版本")
    trained_at: str = Field("", description="训练时间")
    sample_count: int = Field(0, description="样本数")
    feature_count: int = Field(0, description="特征数")
    target: str = Field("system_cop", description="目标变量")
    r2_score: float = Field(0, description="R2评分")


class InferenceResult(BaseModel):
    """推理结果"""
    timestamp: str = Field("", description="时间戳")
    predicted_cop: float = Field(0, description="预测COP")
    actual_cop: Optional[float] = Field(None, description="实际COP")
    is_high_efficiency: bool = Field(False, description="是否高能效区间")
    feature_values: Dict[str, float] = Field(default_factory=dict, description="特征值")


class InferenceReport(BaseModel):
    """推理报告"""
    report_id: str = Field("", description="报告ID")
    data_source: str = Field("", description="数据源")
    record_id: Optional[str] = Field(None, description="记录ID")
    
    preprocess_status: PreprocessStatus = Field(default_factory=PreprocessStatus)
    feature_stats: List[FeatureStats] = Field(default_factory=list)
    
    model_info: ModelInfo = Field(default_factory=ModelInfo)
    
    time_features: List[str] = Field(default_factory=lambda: ["hour", "weekday", "month", "is_workday"])
    run_features: List[str] = Field(default_factory=lambda: ["run_duration", "start_stop_count", "load_change_rate"])
    efficiency_features: List[str] = Field(default_factory=lambda: ["energy_per_cooling", "cop_change_rate"])
    
    collection_vars: List[str] = Field(default_factory=list, description="采集变量")
    control_vars: List[str] = Field(default_factory=list, description="控制变量")
    
    inference_results: List[InferenceResult] = Field(default_factory=list)
    high_efficiency_ranges: List[Dict[str, Any]] = Field(default_factory=list, description="高能效区间")
    
    chart_data: Dict[str, Any] = Field(default_factory=dict, description="图表数据")
