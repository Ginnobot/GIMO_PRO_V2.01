"""
多目标多变量全局优化模块
基于负荷预测、设备性能、约束条件，构建多目标优化模型
"""

from app.modules.global_optimization.schemas import (
    OptimizationInput,
    OptimizationOutput,
    OptimizationSolution,
)
from app.modules.global_optimization.service import GlobalOptimizationService

__all__ = [
    "OptimizationInput",
    "OptimizationOutput",
    "OptimizationSolution",
    "GlobalOptimizationService",
]
