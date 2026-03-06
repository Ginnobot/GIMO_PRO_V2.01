"""
设备性能推理模块 - 分析器实现
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import numpy as np
import pandas as pd

from app.modules.equipment_performance.schemas import (
    PerformanceMetrics,
    PerformanceTrendPoint,
    DegradationInfo,
    MaintenanceRecommendation,
)
from app.common.enums import EquipmentHealthLevel
from app.core.logging import get_logger

logger = get_logger(__name__)


class PerformanceAnalyzer:
    """性能分析器"""
    
    def __init__(
        self,
        rated_power: float,
        rated_efficiency: float,
    ):
        self.rated_power = rated_power
        self.rated_efficiency = rated_efficiency
    
    def calculate_metrics(
        self,
        df: pd.DataFrame,
        power_col: str = "power",
        output_col: str = "output",
        runtime_col: str = "runtime_hours",
    ) -> PerformanceMetrics:
        """计算性能指标"""
        avg_power = df[power_col].mean() if power_col in df.columns else self.rated_power
        avg_output = df[output_col].mean() if output_col in df.columns else avg_power * self.rated_efficiency
        
        efficiency = (avg_output / avg_power * 100) if avg_power > 0 else 0
        
        energy_efficiency = avg_output / avg_power if avg_power > 0 else 0
        
        if power_col in df.columns:
            power_std = df[power_col].std()
            power_mean = df[power_col].mean()
            cv = power_std / power_mean if power_mean > 0 else 1
            stability_index = max(0, min(1, 1 - cv))
        else:
            stability_index = 0.8
        
        utilization_rate = (avg_power / self.rated_power * 100) if self.rated_power > 0 else 0
        
        if runtime_col in df.columns:
            total_hours = len(df)
            running_hours = df[runtime_col].sum()
            availability = (running_hours / total_hours * 100) if total_hours > 0 else 100
        else:
            availability = 95.0
        
        max_power = df[power_col].max() if power_col in df.columns else self.rated_power
        load_factor = (avg_power / max_power * 100) if max_power > 0 else 100
        
        return PerformanceMetrics(
            efficiency=float(min(100, efficiency)),
            energy_efficiency=float(energy_efficiency),
            stability_index=float(stability_index),
            utilization_rate=float(min(100, utilization_rate)),
            availability=float(min(100, availability)),
            load_factor=float(min(100, load_factor)),
        )
    
    def analyze_trend(
        self,
        df: pd.DataFrame,
        timestamp_col: str = "timestamp",
        power_col: str = "power",
        output_col: str = "output",
    ) -> List[PerformanceTrendPoint]:
        """分析性能趋势"""
        trend_points = []
        
        df = df.copy()
        df[timestamp_col] = pd.to_datetime(df[timestamp_col])
        
        daily_df = df.groupby(df[timestamp_col].dt.date).agg({
            power_col: "mean" if power_col in df.columns else lambda x: self.rated_power,
            output_col: "mean" if output_col in df.columns else lambda x: self.rated_power * self.rated_efficiency,
        }).reset_index()
        
        for _, row in daily_df.iterrows():
            power = row.get(power_col, self.rated_power)
            output = row.get(output_col, power * self.rated_efficiency)
            efficiency = (output / power * 100) if power > 0 else 0
            
            trend_points.append(PerformanceTrendPoint(
                timestamp=datetime.combine(row[timestamp_col], datetime.min.time()),
                efficiency=float(efficiency),
                energy_consumption=float(power),
                output_power=float(output),
            ))
        
        return trend_points
    
    def detect_degradation(
        self,
        trend_points: List[PerformanceTrendPoint],
    ) -> DegradationInfo:
        """检测性能衰减"""
        if len(trend_points) < 7:
            return DegradationInfo(
                is_degrading=False,
                degradation_rate=0,
                degradation_trend="stable",
                degradation_factors=[],
            )
        
        efficiencies = [p.efficiency for p in trend_points]
        
        x = np.arange(len(efficiencies))
        slope, _ = np.polyfit(x, efficiencies, 1)
        
        monthly_rate = slope * 30
        
        is_degrading = monthly_rate < -0.5
        
        if len(efficiencies) > 14:
            first_half_slope = np.polyfit(x[:len(x)//2], efficiencies[:len(efficiencies)//2], 1)[0]
            second_half_slope = np.polyfit(x[len(x)//2:], efficiencies[len(efficiencies)//2:], 1)[0]
            
            if second_half_slope < first_half_slope - 0.1:
                trend = "accelerating"
            elif second_half_slope > first_half_slope + 0.1:
                trend = "decelerating"
            else:
                trend = "stable"
        else:
            trend = "stable"
        
        remaining_life = None
        if is_degrading and monthly_rate < 0:
            current_efficiency = efficiencies[-1]
            min_acceptable = self.rated_efficiency * 0.7 * 100
            if current_efficiency > min_acceptable:
                remaining_life = (current_efficiency - min_acceptable) / abs(monthly_rate)
        
        degradation_factors = []
        if is_degrading:
            if monthly_rate < -2:
                degradation_factors.append("设备老化严重")
            if trend == "accelerating":
                degradation_factors.append("衰减速度加快")
            degradation_factors.append("定期维护不足")
        
        return DegradationInfo(
            is_degrading=is_degrading,
            degradation_rate=abs(float(monthly_rate)),
            degradation_trend=trend,
            estimated_remaining_life=remaining_life,
            degradation_factors=degradation_factors,
        )
    
    def evaluate_health(
        self,
        metrics: PerformanceMetrics,
        degradation: DegradationInfo,
    ) -> tuple[EquipmentHealthLevel, float]:
        """评估设备健康度"""
        efficiency_score = min(100, metrics.efficiency / self.rated_efficiency)
        stability_score = metrics.stability_index * 100
        availability_score = metrics.availability
        
        degradation_penalty = 0
        if degradation.is_degrading:
            degradation_penalty = min(30, degradation.degradation_rate * 5)
        
        health_score = (
            efficiency_score * 0.4 +
            stability_score * 0.3 +
            availability_score * 0.3 -
            degradation_penalty
        )
        health_score = max(0, min(100, health_score))
        
        if health_score >= 90:
            level = EquipmentHealthLevel.EXCELLENT
        elif health_score >= 75:
            level = EquipmentHealthLevel.GOOD
        elif health_score >= 60:
            level = EquipmentHealthLevel.NORMAL
        elif health_score >= 40:
            level = EquipmentHealthLevel.POOR
        else:
            level = EquipmentHealthLevel.BAD
        
        return level, health_score
    
    def generate_recommendations(
        self,
        metrics: PerformanceMetrics,
        degradation: DegradationInfo,
        health_level: EquipmentHealthLevel,
    ) -> List[MaintenanceRecommendation]:
        """生成维护建议"""
        recommendations = []
        
        if metrics.efficiency < self.rated_efficiency * 0.8 * 100:
            recommendations.append(MaintenanceRecommendation(
                priority="high",
                action="进行设备效率诊断和调优",
                reason=f"当前效率{metrics.efficiency:.1f}%低于额定效率的80%",
                estimated_impact="预计可提升效率10-20%",
            ))
        
        if metrics.stability_index < 0.7:
            recommendations.append(MaintenanceRecommendation(
                priority="medium",
                action="检查设备控制系统和传感器",
                reason=f"运行稳定性指数{metrics.stability_index:.2f}偏低",
                estimated_impact="提高运行稳定性，减少能耗波动",
            ))
        
        if degradation.is_degrading:
            priority = "high" if degradation.degradation_trend == "accelerating" else "medium"
            recommendations.append(MaintenanceRecommendation(
                priority=priority,
                action="安排预防性维护检修",
                reason=f"检测到性能衰减，衰减率{degradation.degradation_rate:.2f}%/月",
                estimated_impact="延缓性能衰减，延长设备寿命",
            ))
        
        if degradation.estimated_remaining_life and degradation.estimated_remaining_life < 6:
            recommendations.append(MaintenanceRecommendation(
                priority="high",
                action="制定设备更换计划",
                reason=f"预计剩余寿命约{degradation.estimated_remaining_life:.1f}个月",
                estimated_impact="避免设备突发故障，保障生产连续性",
            ))
        
        if metrics.utilization_rate < 30:
            recommendations.append(MaintenanceRecommendation(
                priority="low",
                action="优化设备运行策略",
                reason=f"设备利用率{metrics.utilization_rate:.1f}%偏低",
                estimated_impact="提高设备利用率，优化能源成本",
            ))
        
        if not recommendations:
            recommendations.append(MaintenanceRecommendation(
                priority="low",
                action="保持定期维护保养",
                reason="设备运行状态良好",
                estimated_impact="维持设备性能和寿命",
            ))
        
        return recommendations
