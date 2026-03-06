"""
负荷预测模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import ModelType, PredictionHorizon, TaskStatus


class ModelConfig(BaseModel):
    """模型配置"""
    
    model_type: ModelType = Field(default=ModelType.XGBOOST, description="模型类型")
    
    # ARIMA参数
    arima_order: tuple = Field(default=(1, 1, 1), description="ARIMA (p,d,q)")
    arima_seasonal_order: tuple = Field(default=(1, 1, 1, 24), description="季节性参数")
    
    # LSTM参数
    lstm_units: int = Field(default=64, description="LSTM单元数")
    lstm_layers: int = Field(default=2, description="LSTM层数")
    lstm_dropout: float = Field(default=0.2, description="Dropout比例")
    lstm_sequence_length: int = Field(default=24, description="序列长度")
    lstm_epochs: int = Field(default=100, description="训练轮数")
    lstm_batch_size: int = Field(default=32, description="批次大小")
    
    # XGBoost参数
    xgb_n_estimators: int = Field(default=100, description="树的数量")
    xgb_max_depth: int = Field(default=6, description="最大深度")
    xgb_learning_rate: float = Field(default=0.1, description="学习率")
    xgb_subsample: float = Field(default=0.8, description="子采样比例")
    
    # Prophet参数
    prophet_seasonality_mode: str = Field(default="multiplicative", description="季节性模式")
    prophet_daily_seasonality: bool = Field(default=True, description="日季节性")
    prophet_weekly_seasonality: bool = Field(default=True, description="周季节性")
    prophet_yearly_seasonality: bool = Field(default=True, description="年季节性")
    
    # 通用参数
    train_test_split: float = Field(default=0.8, description="训练集比例")
    cross_validation_folds: int = Field(default=5, description="交叉验证折数")
    auto_tune: bool = Field(default=False, description="是否自动调参")


class PredictionInput(BaseModel):
    """预测输入"""
    
    task_name: str = Field(..., description="任务名称")
    config: ModelConfig = Field(default_factory=ModelConfig, description="模型配置")
    prediction_horizon: PredictionHorizon = Field(
        default=PredictionHorizon.SHORT_TERM, 
        description="预测时间跨度"
    )
    prediction_steps: int = Field(default=24, description="预测步数")
    target_column: str = Field(default="load", description="目标列名")
    feature_columns: List[str] = Field(default_factory=list, description="特征列")
    datetime_column: str = Field(default="timestamp", description="时间戳列")
    description: Optional[str] = Field(None, description="任务描述")


class PredictionResult(BaseModel):
    """预测结果"""
    
    timestamp: datetime = Field(..., description="时间戳")
    predicted_value: float = Field(..., description="预测值")
    lower_bound: Optional[float] = Field(None, description="置信下限")
    upper_bound: Optional[float] = Field(None, description="置信上限")
    confidence: float = Field(default=0.95, description="置信度")


class ModelMetrics(BaseModel):
    """模型评估指标"""
    
    mae: float = Field(..., description="平均绝对误差")
    rmse: float = Field(..., description="均方根误差")
    mape: float = Field(..., description="平均绝对百分比误差(%)")
    r2: float = Field(..., description="决定系数")
    training_time: float = Field(..., description="训练耗时(秒)")


class PredictionOutput(BaseModel):
    """预测输出"""
    
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: TaskStatus = Field(..., description="任务状态")
    model_type: ModelType = Field(..., description="模型类型")
    prediction_horizon: PredictionHorizon = Field(..., description="预测时间跨度")
    predictions: List[PredictionResult] = Field(default_factory=list, description="预测结果")
    metrics: Optional[ModelMetrics] = Field(None, description="模型指标")
    model_path: Optional[str] = Field(None, description="模型保存路径")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    trained_at: Optional[datetime] = Field(None, description="训练时间")


class TrainTaskCreate(BaseModel):
    """创建训练任务请求"""
    
    task_name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    model_type: ModelType = Field(default=ModelType.XGBOOST, description="模型类型")
    config: Optional[ModelConfig] = Field(None, description="模型配置")
    target_column: str = Field(default="load", description="目标列")
    description: Optional[str] = Field(None, description="描述")


class PredictRequest(BaseModel):
    """预测请求"""
    
    task_id: str = Field(..., description="训练任务ID")
    prediction_steps: int = Field(default=24, ge=1, le=720, description="预测步数")
    input_data: Optional[List[Dict[str, Any]]] = Field(None, description="输入数据")


class PredictionEvaluationResult(BaseModel):
    """预测评估结果"""
    
    task_id: str = Field(..., description="任务ID")
    mae: float = Field(..., description="MAE")
    rmse: float = Field(..., description="RMSE")
    mape: float = Field(..., description="MAPE(%)")
    r2: float = Field(..., description="R²")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
