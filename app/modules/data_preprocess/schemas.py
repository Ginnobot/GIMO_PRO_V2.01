"""
数据预处理模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import (
    NormalizationType, 
    MissingValueStrategy, 
    OutlierStrategy,
    TaskStatus,
)


class PreprocessConfig(BaseModel):
    """预处理配置"""
    
    missing_value_strategy: MissingValueStrategy = Field(
        default=MissingValueStrategy.FILL, 
        description="缺失值处理策略"
    )
    missing_value_fill: str = Field(
        default="mean", 
        description="缺失值填充方式：mean/median/0/ffill/bfill"
    )
    outlier_strategy: OutlierStrategy = Field(
        default=OutlierStrategy.CLIP, 
        description="异常值处理策略"
    )
    outlier_threshold: float = Field(
        default=3.0, 
        description="异常值阈值（Z-score）"
    )
    outlier_method: str = Field(
        default="zscore",
        description="异常值检测方法：zscore/iqr/isolation_forest"
    )
    normalization_type: NormalizationType = Field(
        default=NormalizationType.MINMAX, 
        description="归一化类型"
    )
    remove_duplicates: bool = Field(
        default=True, 
        description="是否删除重复值"
    )
    feature_extraction: List[str] = Field(
        default_factory=list, 
        description="要提取的特征：hour/weekday/month/season/is_weekend等"
    )
    statistical_features: List[str] = Field(
        default_factory=list,
        description="统计特征：rolling_mean/rolling_std/diff/pct_change等"
    )
    rolling_window: int = Field(
        default=24,
        description="滚动窗口大小"
    )
    target_columns: List[str] = Field(
        default_factory=list,
        description="目标列（用于训练集分割）"
    )
    train_test_split_ratio: float = Field(
        default=0.8, 
        description="训练集占比"
    )
    split_strategy: str = Field(
        default="time", 
        description="分割策略：time/random"
    )
    datetime_column: Optional[str] = Field(
        default=None,
        description="时间戳列名"
    )


class ColumnConfig(BaseModel):
    """列配置"""
    
    column_name: str = Field(..., description="列名")
    data_type: str = Field(default="float", description="数据类型")
    is_target: bool = Field(default=False, description="是否为目标列")
    fill_value: Optional[Any] = Field(default=None, description="自定义填充值")
    normalization: Optional[NormalizationType] = Field(default=None, description="单独的归一化方式")


class PreprocessInput(BaseModel):
    """预处理输入"""
    
    task_name: str = Field(..., description="任务名称")
    data_source: str = Field(..., description="数据源：file/database/memory")
    data_path: Optional[str] = Field(None, description="数据文件路径")
    data_query: Optional[str] = Field(None, description="数据库查询语句")
    data: Optional[List[Dict[str, Any]]] = Field(None, description="内存数据")
    config: PreprocessConfig = Field(default_factory=PreprocessConfig, description="预处理配置")
    column_configs: List[ColumnConfig] = Field(default_factory=list, description="列配置")
    output_format: str = Field(default="memory", description="输出格式：memory/file/database")
    output_path: Optional[str] = Field(None, description="输出文件路径")


class DataStatistics(BaseModel):
    """数据统计信息"""
    
    column_name: str = Field(..., description="列名")
    count: int = Field(..., description="数据量")
    missing_count: int = Field(default=0, description="缺失值数量")
    missing_ratio: float = Field(default=0.0, description="缺失值比例")
    unique_count: int = Field(default=0, description="唯一值数量")
    mean: Optional[float] = Field(None, description="均值")
    std: Optional[float] = Field(None, description="标准差")
    min: Optional[float] = Field(None, description="最小值")
    max: Optional[float] = Field(None, description="最大值")
    median: Optional[float] = Field(None, description="中位数")
    q25: Optional[float] = Field(None, description="25%分位数")
    q75: Optional[float] = Field(None, description="75%分位数")
    outlier_count: int = Field(default=0, description="异常值数量")


class PreprocessOutput(BaseModel):
    """预处理输出"""
    
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: TaskStatus = Field(..., description="任务状态")
    input_rows: int = Field(..., description="输入数据行数")
    output_rows: int = Field(..., description="输出数据行数")
    input_columns: int = Field(..., description="输入列数")
    output_columns: int = Field(..., description="输出列数")
    removed_rows: int = Field(default=0, description="删除的行数")
    filled_values: int = Field(default=0, description="填充的缺失值数量")
    clipped_outliers: int = Field(default=0, description="处理的异常值数量")
    generated_features: List[str] = Field(default_factory=list, description="生成的特征列")
    statistics_before: List[DataStatistics] = Field(default_factory=list, description="处理前统计")
    statistics_after: List[DataStatistics] = Field(default_factory=list, description="处理后统计")
    train_size: Optional[int] = Field(None, description="训练集大小")
    test_size: Optional[int] = Field(None, description="测试集大小")
    processing_time_seconds: float = Field(..., description="处理耗时(秒)")
    output_path: Optional[str] = Field(None, description="输出文件路径")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class PreprocessTaskCreate(BaseModel):
    """创建预处理任务请求"""
    
    task_name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    config: PreprocessConfig = Field(default_factory=PreprocessConfig, description="预处理配置")
    description: Optional[str] = Field(None, description="任务描述")


class PreprocessEvaluationResult(BaseModel):
    """预处理评估结果"""
    
    task_id: str = Field(..., description="任务ID")
    data_cleaning_rate: float = Field(..., description="数据清洗率(%)")
    feature_effectiveness: float = Field(..., description="特征有效性")
    distribution_normality: float = Field(..., description="数据分布合理性")
    processing_efficiency: float = Field(..., description="处理效率(行/秒)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
