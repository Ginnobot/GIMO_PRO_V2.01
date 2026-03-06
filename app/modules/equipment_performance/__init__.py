"""
设备性能推理模块
基于设备运行数据和能耗数据，推理设备性能状态、识别性能衰减、评估设备健康度
"""

from app.modules.equipment_performance.schemas import (
    EquipmentPerformanceInput,
    EquipmentPerformanceOutput,
)
from app.modules.equipment_performance.service import EquipmentPerformanceService

__all__ = [
    "EquipmentPerformanceInput",
    "EquipmentPerformanceOutput",
    "EquipmentPerformanceService",
]
