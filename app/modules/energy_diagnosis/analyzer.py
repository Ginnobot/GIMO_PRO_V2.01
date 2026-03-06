"""
能效诊断模块 - 分析器实现
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

from app.modules.energy_diagnosis.schemas import (
    EnergyProblem,
    EnergyTrendData,
    PeakValleyAnalysis,
    ComparisonAnalysis,
    EnergySavingCalculation,
)
from app.common.enums import EnergyProblemType, SeverityLevel
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class EnergyAnalyzer:
    """能耗分析器"""
    
    def __init__(
        self,
        electricity_price: float = 0.8,
        carbon_factor: float = 0.5,
    ):
        self.electricity_price = electricity_price
        self.carbon_factor = carbon_factor
    
    def analyze_trend(
        self, 
        df: pd.DataFrame,
        timestamp_col: str = "timestamp",
        energy_col: str = "energy",
    ) -> List[EnergyTrendData]:
        """分析能耗趋势"""
        trend_data = []
        
        for _, row in df.iterrows():
            trend_data.append(EnergyTrendData(
                timestamp=row[timestamp_col],
                energy_consumption=float(row[energy_col]),
                power_demand=float(row.get("power", 0)) if "power" in row else None,
                temperature=float(row.get("temperature", 0)) if "temperature" in row else None,
            ))
        
        return trend_data
    
    def analyze_peak_valley(
        self,
        df: pd.DataFrame,
        timestamp_col: str = "timestamp",
        energy_col: str = "energy",
        peak_hours: List[int] = None,
        valley_hours: List[int] = None,
    ) -> PeakValleyAnalysis:
        """峰谷分析"""
        if peak_hours is None:
            peak_hours = [8, 9, 10, 11, 14, 15, 16, 17, 18, 19]
        if valley_hours is None:
            valley_hours = [0, 1, 2, 3, 4, 5, 6, 23]
        
        df = df.copy()
        df["hour"] = pd.to_datetime(df[timestamp_col]).dt.hour
        
        peak_energy = df[df["hour"].isin(peak_hours)][energy_col].sum()
        valley_energy = df[df["hour"].isin(valley_hours)][energy_col].sum()
        total_energy = df[energy_col].sum()
        
        peak_ratio = (peak_energy / total_energy * 100) if total_energy > 0 else 0
        valley_ratio = (valley_energy / total_energy * 100) if total_energy > 0 else 0
        
        peak_shift_potential = max(0, peak_energy * 0.1)
        
        return PeakValleyAnalysis(
            peak_hours=peak_hours,
            valley_hours=valley_hours,
            peak_energy=float(peak_energy),
            valley_energy=float(valley_energy),
            peak_ratio=float(peak_ratio),
            valley_ratio=float(valley_ratio),
            peak_shift_potential=float(peak_shift_potential),
        )
    
    def analyze_comparison(
        self,
        current_df: pd.DataFrame,
        previous_df: pd.DataFrame,
        yoy_df: Optional[pd.DataFrame] = None,
        energy_col: str = "energy",
    ) -> ComparisonAnalysis:
        """同比环比分析"""
        current_energy = current_df[energy_col].sum()
        previous_energy = previous_df[energy_col].sum()
        
        mom_change = ((current_energy - previous_energy) / previous_energy * 100) \
            if previous_energy > 0 else 0
        
        yoy_energy = None
        yoy_change = None
        if yoy_df is not None and len(yoy_df) > 0:
            yoy_energy = yoy_df[energy_col].sum()
            yoy_change = ((current_energy - yoy_energy) / yoy_energy * 100) \
                if yoy_energy > 0 else 0
        
        if abs(mom_change) < 5:
            trend = "stable"
        elif mom_change > 0:
            trend = "increase"
        else:
            trend = "decrease"
        
        return ComparisonAnalysis(
            current_period_energy=float(current_energy),
            previous_period_energy=float(previous_energy),
            yoy_energy=float(yoy_energy) if yoy_energy else None,
            mom_change=float(mom_change),
            yoy_change=float(yoy_change) if yoy_change else None,
            trend=trend,
        )
    
    def calculate_saving(
        self,
        baseline_energy: float,
        actual_energy: float,
        method: str = "baseline_comparison",
    ) -> EnergySavingCalculation:
        """计算节能量"""
        saving_energy = baseline_energy - actual_energy
        saving_rate = (saving_energy / baseline_energy * 100) if baseline_energy > 0 else 0
        saving_cost = saving_energy * self.electricity_price
        carbon_reduction = saving_energy * self.carbon_factor
        
        return EnergySavingCalculation(
            baseline_energy=baseline_energy,
            actual_energy=actual_energy,
            saving_energy=saving_energy,
            saving_rate=saving_rate,
            saving_cost=saving_cost,
            carbon_reduction=carbon_reduction,
            calculation_method=method,
        )


class ProblemDetector:
    """问题检测器"""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.peak_threshold = self.config.get("peak_threshold", 0.9)
        self.idle_threshold = self.config.get("idle_threshold", 0.2)
        self.anomaly_std_factor = self.config.get("anomaly_std_factor", 3.0)
    
    def detect_problems(
        self,
        df: pd.DataFrame,
        timestamp_col: str = "timestamp",
        energy_col: str = "energy",
        power_col: str = "power",
    ) -> List[EnergyProblem]:
        """检测能耗问题"""
        problems = []
        
        peak_problems = self._detect_peak_overload(df, timestamp_col, power_col)
        problems.extend(peak_problems)
        
        idle_problems = self._detect_idle_consumption(df, timestamp_col, energy_col)
        problems.extend(idle_problems)
        
        anomaly_problems = self._detect_anomalies(df, timestamp_col, energy_col)
        problems.extend(anomaly_problems)
        
        inefficiency_problems = self._detect_operation_inefficiency(
            df, timestamp_col, energy_col
        )
        problems.extend(inefficiency_problems)
        
        return problems
    
    def _detect_peak_overload(
        self,
        df: pd.DataFrame,
        timestamp_col: str,
        power_col: str,
    ) -> List[EnergyProblem]:
        """检测峰值过载"""
        problems = []
        
        if power_col not in df.columns:
            return problems
        
        max_power = df[power_col].max()
        threshold = max_power * self.peak_threshold
        
        df = df.copy()
        df["is_peak"] = df[power_col] > threshold
        
        peak_periods = self._find_continuous_periods(df, timestamp_col, "is_peak")
        
        for start, end in peak_periods:
            period_df = df[(df[timestamp_col] >= start) & (df[timestamp_col] <= end)]
            duration = (end - start).total_seconds() / 3600
            
            if duration >= 0.5:
                impact_energy = float(period_df[power_col].sum() * duration / len(period_df))
                
                problems.append(EnergyProblem(
                    problem_id=generate_id("prob"),
                    problem_type=EnergyProblemType.PEAK_OVERLOAD,
                    start_time=start,
                    end_time=end,
                    duration_hours=duration,
                    impact_energy=impact_energy,
                    severity=self._calculate_severity(impact_energy),
                    description=f"检测到持续{duration:.1f}小时的峰值过载，最大功率达到{max_power:.1f}kW",
                    suggestion="建议错峰用电或增加储能设备，平滑负荷曲线",
                ))
        
        return problems
    
    def _detect_idle_consumption(
        self,
        df: pd.DataFrame,
        timestamp_col: str,
        energy_col: str,
    ) -> List[EnergyProblem]:
        """检测空载能耗"""
        problems = []
        
        df = df.copy()
        df["hour"] = pd.to_datetime(df[timestamp_col]).dt.hour
        
        night_hours = [0, 1, 2, 3, 4, 5]
        night_df = df[df["hour"].isin(night_hours)]
        
        if len(night_df) == 0:
            return problems
        
        avg_night_energy = night_df[energy_col].mean()
        avg_day_energy = df[~df["hour"].isin(night_hours)][energy_col].mean()
        
        idle_ratio = avg_night_energy / avg_day_energy if avg_day_energy > 0 else 0
        
        if idle_ratio > self.idle_threshold:
            total_idle_energy = night_df[energy_col].sum()
            
            problems.append(EnergyProblem(
                problem_id=generate_id("prob"),
                problem_type=EnergyProblemType.IDLE_CONSUMPTION,
                start_time=df[timestamp_col].min(),
                end_time=df[timestamp_col].max(),
                duration_hours=len(night_df),
                impact_energy=total_idle_energy * (idle_ratio - self.idle_threshold),
                severity=self._calculate_severity(total_idle_energy),
                description=f"夜间空载能耗占比过高({idle_ratio*100:.1f}%)，平均空载功率{avg_night_energy:.1f}kW",
                suggestion="检查设备待机功率，优化设备启停策略，关闭不必要的设备",
            ))
        
        return problems
    
    def _detect_anomalies(
        self,
        df: pd.DataFrame,
        timestamp_col: str,
        energy_col: str,
    ) -> List[EnergyProblem]:
        """检测异常能耗"""
        problems = []
        
        mean = df[energy_col].mean()
        std = df[energy_col].std()
        threshold = mean + self.anomaly_std_factor * std
        
        df = df.copy()
        df["is_anomaly"] = df[energy_col] > threshold
        
        anomaly_periods = self._find_continuous_periods(df, timestamp_col, "is_anomaly")
        
        for start, end in anomaly_periods:
            period_df = df[(df[timestamp_col] >= start) & (df[timestamp_col] <= end)]
            duration = (end - start).total_seconds() / 3600
            
            max_energy = period_df[energy_col].max()
            impact_energy = float((period_df[energy_col] - mean).sum())
            
            problems.append(EnergyProblem(
                problem_id=generate_id("prob"),
                problem_type=EnergyProblemType.EQUIPMENT_FAULT,
                start_time=start,
                end_time=end,
                duration_hours=max(duration, 1),
                impact_energy=max(impact_energy, 0),
                severity=SeverityLevel.HIGH,
                description=f"检测到异常能耗峰值{max_energy:.1f}kWh，超出正常范围{self.anomaly_std_factor}倍标准差",
                suggestion="立即检查设备运行状态，排查设备故障或异常运行工况",
            ))
        
        return problems
    
    def _detect_operation_inefficiency(
        self,
        df: pd.DataFrame,
        timestamp_col: str,
        energy_col: str,
    ) -> List[EnergyProblem]:
        """检测运行低效"""
        problems = []
        
        df = df.copy()
        df["hour"] = pd.to_datetime(df[timestamp_col]).dt.hour
        
        hourly_avg = df.groupby("hour")[energy_col].mean()
        
        work_hours = [8, 9, 10, 11, 14, 15, 16, 17]
        work_energy = hourly_avg[hourly_avg.index.isin(work_hours)].mean()
        
        if "efficiency" in df.columns:
            low_efficiency_periods = df[df["efficiency"] < 0.6]
            if len(low_efficiency_periods) > len(df) * 0.1:
                problems.append(EnergyProblem(
                    problem_id=generate_id("prob"),
                    problem_type=EnergyProblemType.OPERATION_INEFFICIENCY,
                    start_time=df[timestamp_col].min(),
                    end_time=df[timestamp_col].max(),
                    duration_hours=len(low_efficiency_periods),
                    impact_energy=work_energy * len(low_efficiency_periods) * 0.2,
                    severity=SeverityLevel.MEDIUM,
                    description="设备运行效率偏低，存在能源浪费",
                    suggestion="优化设备运行参数，实施预测性维护，提高设备运行效率",
                ))
        
        return problems
    
    def _find_continuous_periods(
        self,
        df: pd.DataFrame,
        timestamp_col: str,
        flag_col: str,
    ) -> List[Tuple[datetime, datetime]]:
        """查找连续时段"""
        periods = []
        
        df = df.sort_values(timestamp_col)
        in_period = False
        start = None
        
        for _, row in df.iterrows():
            if row[flag_col] and not in_period:
                in_period = True
                start = row[timestamp_col]
            elif not row[flag_col] and in_period:
                in_period = False
                periods.append((start, row[timestamp_col]))
        
        if in_period and start is not None:
            periods.append((start, df[timestamp_col].iloc[-1]))
        
        return periods
    
    def _calculate_severity(self, impact_energy: float) -> SeverityLevel:
        """计算严重程度"""
        if impact_energy > 1000:
            return SeverityLevel.HIGH
        elif impact_energy > 100:
            return SeverityLevel.MEDIUM
        else:
            return SeverityLevel.LOW


class ReportGenerator:
    """报告生成器"""
    
    def __init__(self, output_dir: str = "./reports"):
        self.output_dir = output_dir
    
    def generate_html_report(
        self,
        diagnosis_output: Dict[str, Any],
        output_path: Optional[str] = None,
    ) -> str:
        """生成HTML报告"""
        import os
        from datetime import datetime
        
        os.makedirs(self.output_dir, exist_ok=True)
        
        if output_path is None:
            output_path = os.path.join(
                self.output_dir, 
                f"diagnosis_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            )
        
        html_content = self._build_html_report(diagnosis_output)
        
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        
        logger.info(f"诊断报告已生成: {output_path}")
        return output_path
    
    def _build_html_report(self, data: Dict[str, Any]) -> str:
        """构建HTML报告内容"""
        html = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>能效诊断报告 - {data.get('diagnosis_name', '未命名')}</title>
    <style>
        body {{ font-family: 'Microsoft YaHei', sans-serif; margin: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; }}
        h1 {{ color: #333; border-bottom: 2px solid #007bff; padding-bottom: 10px; }}
        h2 {{ color: #555; margin-top: 30px; }}
        .summary {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px; margin: 20px 0; }}
        .summary-item {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 20px; border-radius: 8px; text-align: center; }}
        .summary-item .value {{ font-size: 28px; font-weight: bold; }}
        .summary-item .label {{ font-size: 14px; margin-top: 5px; }}
        .problem {{ background: #fff3cd; border-left: 4px solid #ffc107; padding: 15px; margin: 10px 0; border-radius: 4px; }}
        .problem.high {{ background: #f8d7da; border-left-color: #dc3545; }}
        .problem.medium {{ background: #fff3cd; border-left-color: #ffc107; }}
        .problem.low {{ background: #d4edda; border-left-color: #28a745; }}
        .recommendation {{ background: #e7f3ff; padding: 15px; margin: 10px 0; border-radius: 4px; border-left: 4px solid #007bff; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #f8f9fa; }}
        .footer {{ text-align: center; color: #888; margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>能效诊断报告</h1>
        <p>诊断名称: {data.get('diagnosis_name', '未命名')}</p>
        <p>诊断时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        
        <h2>诊断摘要</h2>
        <div class="summary">
            <div class="summary-item">
                <div class="value">{data.get('total_energy_consumption', 0):.1f}</div>
                <div class="label">总能耗 (kWh)</div>
            </div>
            <div class="summary-item">
                <div class="value">{data.get('avg_power_demand', 0):.1f}</div>
                <div class="label">平均功率 (kW)</div>
            </div>
            <div class="summary-item">
                <div class="value">{len(data.get('identified_problems', []))}</div>
                <div class="label">发现问题数</div>
            </div>
            <div class="summary-item">
                <div class="value">{data.get('energy_saving_potential', 0):.1f}</div>
                <div class="label">节能潜力 (kWh)</div>
            </div>
        </div>
        
        <h2>发现的问题</h2>
        {''.join([self._format_problem(p) for p in data.get('identified_problems', [])])}
        
        <h2>优化建议</h2>
        {''.join([f'<div class="recommendation">{r}</div>' for r in data.get('recommendations', [])])}
        
        <div class="footer">
            <p>本报告由能源数据分析平台自动生成</p>
        </div>
    </div>
</body>
</html>
"""
        return html
    
    def _format_problem(self, problem: Dict[str, Any]) -> str:
        """格式化问题"""
        severity = problem.get("severity", "medium")
        return f"""
        <div class="problem {severity}">
            <strong>{problem.get('problem_type', '未知问题')}</strong>
            <p>{problem.get('description', '')}</p>
            <p><em>建议: {problem.get('suggestion', '')}</em></p>
            <p>影响能耗: {problem.get('impact_energy', 0):.1f} kWh</p>
        </div>
        """
