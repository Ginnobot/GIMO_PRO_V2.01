"""
能效诊断模块
负责历史能耗分析、问题识别、节能量计算、诊断报告生成
"""

from app.modules.energy_diagnosis.schemas import (
    EnergyProblem,
    EnergyDiagnosisInput,
    EnergyDiagnosisOutput,
)
from app.modules.energy_diagnosis.service import EnergyDiagnosisService

__all__ = [
    "EnergyProblem",
    "EnergyDiagnosisInput",
    "EnergyDiagnosisOutput",
    "EnergyDiagnosisService",
]
