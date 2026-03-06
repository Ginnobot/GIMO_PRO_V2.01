"""
负荷预测模块
基于历史负荷数据，构建时序预测模型，实现短期/中期/长期负荷预测
"""

from app.modules.load_prediction.schemas import (
    PredictionInput,
    PredictionOutput,
    ModelConfig,
)
from app.modules.load_prediction.service import LoadPredictionService

__all__ = [
    "PredictionInput",
    "PredictionOutput",
    "ModelConfig",
    "LoadPredictionService",
]
