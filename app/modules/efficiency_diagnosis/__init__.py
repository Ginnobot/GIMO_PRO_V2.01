"""
能效诊断模块

功能:
- 能效状况分析诊断
- 能耗问题识别
- 不合理情况检测及持续时间分析
- 基于拓扑物理约束的规则校验
- 优化策略推荐
- COP提升空间评估
"""

from app.modules.efficiency_diagnosis.service import efficiency_diagnosis_service

__all__ = ["efficiency_diagnosis_service"]
