"""
能效诊断服务
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
import statistics

from app.modules.efficiency_diagnosis.schemas import (
    DiagnosisReport, DiagnosisProblem, SeverityLevel, ProblemCategory,
    AIControlStats, AIComparisonResult, PreSalesAnalysis, OperationAnalysis,
    AnalysisMode, ConditionMatchedComparison, ConditionMatchedPair,
    AnomalyRecord, EquipmentPerformance, ControlParameterAnalysis,
    ParameterDifference, ParameterDifferenceAnalysis, AnomalyTimeSegment,
    SegmentInfluenceFactor, AnomalyParamValue, ControlActionSuggestion
)
from app.modules.efficiency_diagnosis.rules import DiagnosisRuleEngine
from app.modules.efficiency_diagnosis.optimizer import OptimizationStrategyGenerator
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class EfficiencyDiagnosisService:
    """能效诊断服务"""
    
    def __init__(self):
        self._reports: Dict[str, DiagnosisReport] = {}
        self._rule_engine = DiagnosisRuleEngine()
        self._optimizer = OptimizationStrategyGenerator()
    
    async def diagnose(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[Dict[str, Any]] = None,
    ) -> DiagnosisReport:
        """
        执行能效诊断分析
        
        Args:
            data: 原始数据或清洗后的数据
            cop_results: COP计算结果(可选)
        
        Returns:
            诊断报告
        """
        report_id = generate_id("diag")
        
        # 1. 执行规则诊断
        problems = self._rule_engine.diagnose(data, cop_results)
        
        # 2. 生成优化策略
        strategies = self._optimizer.generate_strategies(problems)
        
        # 3. 计算COP统计和提升空间
        cop_stats = self._calculate_cop_stats(cop_results or data)
        cop_improvement = None
        
        if cop_stats.get("mean", 0) > 0:
            cop_improvement = self._optimizer.estimate_cop_improvement(
                problems,
                cop_stats["mean"],
                cop_stats["max"]
            )
        
        # 4. 计算评分
        scores = self._calculate_scores(problems, cop_stats)
        
        # 5. 数据周期
        timestamps = [row.get("timestamp") for row in data if row.get("timestamp")]
        data_period = {}
        if timestamps:
            data_period = {
                "start": str(min(timestamps)),
                "end": str(max(timestamps)),
            }
        
        # 6. 问题汇总
        problem_summary = {}
        for p in problems:
            cat = p.category.value
            problem_summary[cat] = problem_summary.get(cat, 0) + 1
        
        # 7. 生成报告
        report = DiagnosisReport(
            report_id=report_id,
            data_period=data_period,
            total_records=len(data),
            overall_score=scores["overall"],
            cop_score=scores["cop"],
            stability_score=scores["stability"],
            efficiency_score=scores["efficiency"],
            problems=problems,
            problem_summary=problem_summary,
            optimization_strategies=strategies,
            cop_improvement=cop_improvement,
            statistics={
                "cop_stats": cop_stats,
                "problem_count": len(problems),
                "critical_count": sum(1 for p in problems if p.severity == SeverityLevel.CRITICAL),
                "warning_count": sum(1 for p in problems if p.severity == SeverityLevel.WARNING),
                "total_energy_loss_kwh": sum(p.energy_loss_kwh for p in problems),
                "total_cop_impact": sum(p.cop_impact for p in problems),
            }
        )
        
        self._reports[report_id] = report
        
        logger.info(f"能效诊断完成: {report_id}, 发现{len(problems)}个问题, 生成{len(strategies)}条优化建议")
        
        return report
    
    def _calculate_cop_stats(self, data: List[Dict]) -> Dict[str, float]:
        """计算COP统计信息"""
        cop_values = []
        
        for item in data:
            if isinstance(item, dict):
                cop = item.get("system_cop", 0)
            else:
                cop = getattr(item, "system_cop", 0)
            
            if cop and isinstance(cop, (int, float)) and cop > 0:
                cop_values.append(cop)
        
        if not cop_values:
            return {"mean": 0, "min": 0, "max": 0, "std": 0, "count": 0}
        
        return {
            "mean": round(statistics.mean(cop_values), 4),
            "min": round(min(cop_values), 4),
            "max": round(max(cop_values), 4),
            "std": round(statistics.stdev(cop_values), 4) if len(cop_values) > 1 else 0,
            "count": len(cop_values),
            "median": round(statistics.median(cop_values), 4),
        }
    
    def _calculate_scores(self, problems: List[DiagnosisProblem], cop_stats: Dict) -> Dict[str, float]:
        """计算评分"""
        # COP评分 (基于平均COP)
        avg_cop = cop_stats.get("mean", 0)
        if avg_cop >= 5.0:
            cop_score = 100
        elif avg_cop >= 4.0:
            cop_score = 80 + (avg_cop - 4.0) * 20
        elif avg_cop >= 3.0:
            cop_score = 60 + (avg_cop - 3.0) * 20
        elif avg_cop >= 2.0:
            cop_score = 40 + (avg_cop - 2.0) * 20
        else:
            cop_score = max(0, avg_cop * 20)
        
        # 稳定性评分 (基于COP标准差)
        std = cop_stats.get("std", 0)
        if std <= 0.2:
            stability_score = 100
        elif std <= 0.5:
            stability_score = 80 + (0.5 - std) * 66.7
        elif std <= 1.0:
            stability_score = 60 + (1.0 - std) * 40
        else:
            stability_score = max(0, 60 - (std - 1.0) * 30)
        
        # 效率评分 (基于问题严重程度)
        critical_penalty = sum(20 for p in problems if p.severity == SeverityLevel.CRITICAL)
        warning_penalty = sum(10 for p in problems if p.severity == SeverityLevel.WARNING)
        info_penalty = sum(3 for p in problems if p.severity == SeverityLevel.INFO)
        
        efficiency_score = max(0, 100 - critical_penalty - warning_penalty - info_penalty)
        
        # 综合评分
        overall_score = cop_score * 0.4 + stability_score * 0.3 + efficiency_score * 0.3
        
        return {
            "overall": round(overall_score, 1),
            "cop": round(cop_score, 1),
            "stability": round(stability_score, 1),
            "efficiency": round(efficiency_score, 1),
        }
    
    async def get_report(self, report_id: str) -> Optional[DiagnosisReport]:
        """获取诊断报告"""
        return self._reports.get(report_id)
    
    async def list_reports(self) -> List[Dict[str, Any]]:
        """列出所有报告"""
        return [
            {
                "report_id": r.report_id,
                "generated_at": r.generated_at.isoformat(),
                "overall_score": r.overall_score,
                "problem_count": len(r.problems),
            }
            for r in self._reports.values()
        ]
    
    async def analyze_ai_comparison(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[Dict[str, Any]] = None,
        filter_options: Dict[str, Any] = None,
    ) -> AIComparisonResult:
        """
        AI控制效果对比分析
        
        基于Sys_CtrlMode字段:
        - 0: 未启用AI控制
        - 1: 已启用AI控制
        
        filter_options:
        - enable_condition_match: 是否启用同工况匹配
        - require_same_topology: 是否要求拓扑方案一致
        - require_same_chiller_status: 是否要求主机启停状态一致
        - similarity_threshold: 相似度阈值
        """
        # 默认筛选选项
        if filter_options is None:
            filter_options = {}
        
        enable_condition_match = filter_options.get("enable_condition_match", True)
        require_same_topology = filter_options.get("require_same_topology", True)
        require_same_chiller_status = filter_options.get("require_same_chiller_status", True)
        similarity_threshold = filter_options.get("similarity_threshold", 70)
        comparison_id = generate_id("aicomp")
        
        # 按控制模式分组数据
        without_ai_data = []
        with_ai_data = []
        without_ai_cop = []
        with_ai_cop = []
        
        cop_map = {}
        if cop_results:
            for r in cop_results:
                ts = r.get("timestamp") if isinstance(r, dict) else r.timestamp
                cop_map[ts] = r
        
        for i, row in enumerate(data):
            ctrl_mode = row.get("Sys_CtrlMode", 0)
            ts = row.get("timestamp", "")
            cop_data = cop_map.get(ts, {})
            
            # 检查COP是否有效
            cop_val = None
            if cop_data:
                cop_val = cop_data.get("system_cop") if isinstance(cop_data, dict) else getattr(cop_data, "system_cop", None)
            
            if ctrl_mode == 0 or ctrl_mode == "0":
                without_ai_data.append(row)
                # 保持索引对应：即使COP无效也添加（用于后续匹配时跳过）
                without_ai_cop.append(cop_data if cop_val and cop_val > 0 else None)
            else:
                with_ai_data.append(row)
                with_ai_cop.append(cop_data if cop_val and cop_val > 0 else None)
        
        # 计算统计数据
        without_ai_stats = self._calculate_control_stats(without_ai_data, without_ai_cop, 0, "未启用AI控制")
        with_ai_stats = self._calculate_control_stats(with_ai_data, with_ai_cop, 1, "已启用AI控制")
        
        # 计算对比结果
        cop_improvement = 0
        cop_improvement_percent = 0
        energy_saving_kwh = 0
        energy_saving_percent = 0
        stability_improvement = 0
        
        if without_ai_stats and with_ai_stats:
            if without_ai_stats.avg_cop > 0:
                cop_improvement = with_ai_stats.avg_cop - without_ai_stats.avg_cop
                cop_improvement_percent = (cop_improvement / without_ai_stats.avg_cop) * 100
            
            # 能耗对比 (同等制冷量下)
            if with_ai_stats.total_cooling_kwh > 0 and without_ai_stats.total_cooling_kwh > 0:
                # 归一化到相同制冷量
                norm_factor = with_ai_stats.total_cooling_kwh / without_ai_stats.total_cooling_kwh
                expected_energy = without_ai_stats.total_energy_kwh * norm_factor
                energy_saving_kwh = expected_energy - with_ai_stats.total_energy_kwh
                if expected_energy > 0:
                    energy_saving_percent = (energy_saving_kwh / expected_energy) * 100
            
            # 稳定性对比
            if without_ai_stats.cop_stability_score > 0:
                stability_improvement = with_ai_stats.cop_stability_score - without_ai_stats.cop_stability_score
        
        # 同工况对比（核心分析）
        condition_matched = None
        if enable_condition_match:
            condition_matched = self._compare_by_condition(
                without_ai_data, with_ai_data, without_ai_cop, with_ai_cop,
                require_same_topology=require_same_topology,
                require_same_chiller_status=require_same_chiller_status,
                similarity_threshold=similarity_threshold
            )
        
        # 参数差异分析
        parameter_difference = self._analyze_parameter_difference(
            without_ai_data, with_ai_data, without_ai_cop, with_ai_cop
        )
        
        # 生成结论（结合同工况对比结果）
        conclusion = self._generate_ai_comparison_conclusion(
            without_ai_stats, with_ai_stats, cop_improvement_percent, energy_saving_percent,
            condition_matched, enable_condition_match
        )
        
        # 改进建议
        recommendations = []
        
        # 基于对比结果的建议
        if enable_condition_match:
            # 启用同工况匹配模式
            if condition_matched and condition_matched.comparable_pairs > 0:
                matched_improvement = condition_matched.avg_cop_improvement_percent
                if matched_improvement > 10:
                    recommendations.append(f"同工况对比显示AI控制效果显著，COP提升{matched_improvement:.1f}%")
                elif matched_improvement > 5:
                    recommendations.append(f"同工况对比显示AI控制效果良好，COP提升{matched_improvement:.1f}%")
                elif matched_improvement > 0:
                    recommendations.append(f"同工况对比显示AI控制有一定效果，COP提升{matched_improvement:.1f}%")
                elif matched_improvement < -5:
                    recommendations.append(f"同工况对比显示AI控制效果不佳，COP下降{-matched_improvement:.1f}%，需检查控制策略")
                
                if condition_matched.avg_similarity < 70:
                    recommendations.append(f"工况相似度为{condition_matched.avg_similarity:.0f}%，建议采集更多相似工况数据以提高对比准确性")
            else:
                recommendations.append("未找到足够的相似工况数据对，建议增加数据采集时间或放宽匹配条件")
        else:
            # 全量数据对比模式（未启用同工况匹配）
            if cop_improvement_percent > 10:
                recommendations.append(f"全量数据对比显示AI控制效果显著，COP提升{cop_improvement_percent:.1f}%")
            elif cop_improvement_percent > 5:
                recommendations.append(f"全量数据对比显示AI控制效果良好，COP提升{cop_improvement_percent:.1f}%")
            elif cop_improvement_percent > 0:
                recommendations.append(f"全量数据对比显示AI控制有一定效果，COP提升{cop_improvement_percent:.1f}%")
            elif cop_improvement_percent < -5:
                recommendations.append(f"全量数据对比显示AI控制效果不佳，COP下降{-cop_improvement_percent:.1f}%")
            recommendations.append("注意：未启用同工况匹配，结果受工况差异影响，建议启用同工况匹配获取更准确对比")
        
        if cop_improvement_percent < 5 and (not condition_matched or condition_matched.avg_cop_improvement_percent < 5):
            recommendations.append("AI控制策略优化空间较大，建议检查控制参数配置")
        
        if energy_saving_percent > 5:
            recommendations.append(f"继续保持AI控制，预计年节能{energy_saving_percent:.1f}%")
        
        if stability_improvement < 0:
            recommendations.append("AI控制下COP波动较大，建议优化控制平滑度")
        
        if not with_ai_stats or with_ai_stats.record_count == 0:
            recommendations.append("AI控制数据不足，建议增加AI控制运行时间")
        
        if not without_ai_stats or without_ai_stats.record_count == 0:
            recommendations.append("未启用AI的基准数据不足，无法准确评估AI控制效果")
        
        # 核心指标：优先使用同工况匹配对的结果（更准确的对比）
        final_cop_improvement = cop_improvement
        final_cop_improvement_percent = cop_improvement_percent
        final_without_ai_cop = without_ai_stats.avg_cop if without_ai_stats else 0
        final_with_ai_cop = with_ai_stats.avg_cop if with_ai_stats else 0
        
        if condition_matched and condition_matched.comparable_pairs > 0:
            # 使用同工况匹配对的结果作为核心指标
            final_cop_improvement = condition_matched.cop_improvement
            final_cop_improvement_percent = condition_matched.avg_cop_improvement_percent
            final_without_ai_cop = condition_matched.without_ai_avg_cop
            final_with_ai_cop = condition_matched.with_ai_avg_cop
        
        # 更新统计对象的平均COP以反映匹配对结果（仅用于显示）
        if condition_matched and condition_matched.comparable_pairs > 0:
            if without_ai_stats:
                without_ai_stats = AIControlStats(
                    mode=without_ai_stats.mode,
                    mode_name=without_ai_stats.mode_name,
                    record_count=condition_matched.comparable_pairs,
                    duration_hours=without_ai_stats.duration_hours,
                    avg_cop=final_without_ai_cop,
                    max_cop=without_ai_stats.max_cop,
                    min_cop=without_ai_stats.min_cop,
                    cop_std=without_ai_stats.cop_std,
                    total_energy_kwh=without_ai_stats.total_energy_kwh,
                    total_cooling_kwh=without_ai_stats.total_cooling_kwh,
                    avg_power_kw=without_ai_stats.avg_power_kw,
                    cop_stability_score=without_ai_stats.cop_stability_score,
                )
            if with_ai_stats:
                with_ai_stats = AIControlStats(
                    mode=with_ai_stats.mode,
                    mode_name=with_ai_stats.mode_name,
                    record_count=condition_matched.comparable_pairs,
                    duration_hours=with_ai_stats.duration_hours,
                    avg_cop=final_with_ai_cop,
                    max_cop=with_ai_stats.max_cop,
                    min_cop=with_ai_stats.min_cop,
                    cop_std=with_ai_stats.cop_std,
                    total_energy_kwh=with_ai_stats.total_energy_kwh,
                    total_cooling_kwh=with_ai_stats.total_cooling_kwh,
                    avg_power_kw=with_ai_stats.avg_power_kw,
                    cop_stability_score=with_ai_stats.cop_stability_score,
                )
        
        return AIComparisonResult(
            comparison_id=comparison_id,
            without_ai=without_ai_stats,
            with_ai=with_ai_stats,
            cop_improvement=round(final_cop_improvement, 4),
            cop_improvement_percent=round(final_cop_improvement_percent, 2),
            energy_saving_kwh=round(energy_saving_kwh, 2),
            energy_saving_percent=round(energy_saving_percent, 2),
            stability_improvement=round(stability_improvement, 2),
            condition_matched=condition_matched,
            parameter_difference=parameter_difference,
            conclusion=conclusion,
            recommendations=recommendations,
        )
    
    def _calculate_control_stats(
        self,
        data: List[Dict],
        cop_results: List[Dict],
        mode: int,
        mode_name: str,
    ) -> Optional[AIControlStats]:
        """计算控制模式统计数据"""
        if not cop_results:
            return AIControlStats(
                mode=mode,
                mode_name=mode_name,
                record_count=len(data),
            )
        
        cop_values = []
        total_energy = 0
        total_cooling = 0
        total_power = 0
        
        for r in cop_results:
            if r is None:
                continue
            if isinstance(r, dict):
                cop = r.get("system_cop", 0)
                energy = r.get("energy_consumption_kwh", 0)
                cooling = r.get("cooling_energy_kwh", 0)
                power = r.get("total_power", 0)
            else:
                cop = getattr(r, "system_cop", 0)
                energy = getattr(r, "energy_consumption_kwh", 0)
                cooling = getattr(r, "cooling_energy_kwh", 0)
                power = getattr(r, "total_power", 0)
            
            if cop and cop > 0:
                cop_values.append(cop)
            total_energy += energy or 0
            total_cooling += cooling or 0
            total_power += power or 0
        
        if not cop_values:
            return AIControlStats(
                mode=mode,
                mode_name=mode_name,
                record_count=len(data),
            )
        
        avg_cop = statistics.mean(cop_values)
        cop_std = statistics.stdev(cop_values) if len(cop_values) > 1 else 0
        
        # 稳定性评分 (标准差越小越稳定)
        stability_score = max(0, 100 - cop_std * 50)
        
        duration_hours = len(cop_results) * 5 / 60  # 假设5分钟间隔
        
        return AIControlStats(
            mode=mode,
            mode_name=mode_name,
            record_count=len(cop_results),
            duration_hours=round(duration_hours, 2),
            avg_cop=round(avg_cop, 4),
            max_cop=round(max(cop_values), 4),
            min_cop=round(min(cop_values), 4),
            cop_std=round(cop_std, 4),
            total_energy_kwh=round(total_energy, 2),
            total_cooling_kwh=round(total_cooling, 2),
            avg_power_kw=round(total_power / len(cop_results), 2) if cop_results else 0,
            cop_stability_score=round(stability_score, 1),
        )
    
    def _generate_ai_comparison_conclusion(
        self,
        without_ai: Optional[AIControlStats],
        with_ai: Optional[AIControlStats],
        cop_improvement_percent: float,
        energy_saving_percent: float,
        condition_matched: Optional[ConditionMatchedComparison] = None,
        enable_condition_match: bool = True,
    ) -> str:
        """生成AI对比分析结论"""
        if not without_ai or without_ai.record_count == 0:
            return "缺少未启用AI控制的数据，无法进行对比分析"
        
        if not with_ai or with_ai.record_count == 0:
            return "缺少已启用AI控制的数据，无法进行对比分析"
        
        parts = []
        
        # 启用同工况匹配且有匹配数据
        if enable_condition_match and condition_matched and condition_matched.comparable_pairs > 0:
            matched_percent = condition_matched.avg_cop_improvement_percent
            parts.append(f"基于{condition_matched.comparable_pairs}组相似工况数据对比（相似度{condition_matched.avg_similarity:.0f}%）")
            parts.append(f"未启用AI时平均COP为{condition_matched.without_ai_avg_cop:.2f}，启用AI后平均COP为{condition_matched.with_ai_avg_cop:.2f}")
            
            if matched_percent > 10:
                parts.append(f"同工况下COP提升{matched_percent:.1f}%，AI控制效果显著")
            elif matched_percent > 5:
                parts.append(f"同工况下COP提升{matched_percent:.1f}%，AI控制效果良好")
            elif matched_percent > 0:
                parts.append(f"同工况下COP提升{matched_percent:.1f}%，AI控制有一定效果")
            elif matched_percent < -5:
                parts.append(f"同工况下COP反而下降{-matched_percent:.1f}%，需检查AI控制策略")
            else:
                parts.append("同工况下COP基本持平")
        else:
            # 全量数据对比
            total_records = without_ai.record_count + with_ai.record_count
            parts.append(f"基于全部{total_records}条数据对比（未启用AI {without_ai.record_count}条，启用AI {with_ai.record_count}条）")
            parts.append(f"未启用AI时平均COP为{without_ai.avg_cop:.2f}，启用AI后平均COP为{with_ai.avg_cop:.2f}")
            
            if cop_improvement_percent > 10:
                parts.append(f"COP提升{cop_improvement_percent:.1f}%，效果显著")
            elif cop_improvement_percent > 5:
                parts.append(f"COP提升{cop_improvement_percent:.1f}%，效果良好")
            elif cop_improvement_percent > 0:
                parts.append(f"COP提升{cop_improvement_percent:.1f}%，有一定效果")
            elif cop_improvement_percent < -5:
                parts.append(f"COP反而下降{-cop_improvement_percent:.1f}%，需检查AI控制策略")
            else:
                parts.append("COP基本持平")
            
            if not enable_condition_match:
                parts.append("（全量对比模式：未启用同工况匹配，结果可能受工况差异影响）")
            else:
                parts.append("（注：未找到足够相似工况数据，此为整体对比结果）")
        
        # 节能效果
        if energy_saving_percent > 5:
            parts.append(f"预计节能{energy_saving_percent:.1f}%")
        
        # 稳定性
        if with_ai.cop_stability_score > without_ai.cop_stability_score + 10:
            parts.append("运行稳定性明显提升")
        elif with_ai.cop_stability_score < without_ai.cop_stability_score - 10:
            parts.append("但运行稳定性有所下降")
        
        return "。".join(parts) + "。"
    
    def _analyze_parameter_difference(
        self,
        without_ai_data: List[Dict],
        with_ai_data: List[Dict],
        without_ai_cop: List[Dict],
        with_ai_cop: List[Dict],
    ) -> ParameterDifferenceAnalysis:
        """
        分析AI控制和非AI控制模式下的参数差异
        
        分类：
        - 环境参数：温度、湿度等
        - 冷负荷：制冷量
        - 控制参数（设定值）：出水温度设定、压差设定等
        - 拓扑方案
        - 设备启停状态
        """
        # 定义参数分类
        env_params = [
            ("Env_DryBulbTemp", "室外干球温度", "℃"),
            ("Env_WetBulbTemp", "室外湿球温度", "℃"),
            ("Env_RelHumidity", "室外相对湿度", "%"),
        ]
        
        cooling_load_params = [
            ("Res_L_CoolingCap1", "低温系统冷负荷1", "kW"),
            ("Res_L_CoolingCap2", "低温系统冷负荷2", "kW"),
            ("Res_M_CoolingCap1", "中温系统冷负荷1", "kW"),
            ("Res_M_CoolingCap2", "中温系统冷负荷2", "kW"),
        ]
        
        # 控制参数（设定值） - 根据用户截图添加
        control_setpoint_params = [
            ("Setpt_L_CH1_LWT", "冷水机组#1出水温度设定值", "℃"),
            ("Setpt_L_CH2_LWT", "冷水机组#2出水温度设定值", "℃"),
            ("Setpt_M_CH1_LWT", "冷水机组#3出水温度设定值", "℃"),
            ("Setpt_M_CH2_LWT", "冷水机组#4出水温度设定值", "℃"),
            ("Setpt_CT_Approach", "冷却水温差设定值", "℃"),
            ("Setpt_CW_EWT", "冷却水回水温度设定值", "℃"),
            ("Setpt_L_CHP_DeltaP", "低温冷冻水泵压差设定值", "bar"),
            ("Setpt_M_CHP_DeltaP", "中温冷冻水泵压差设定值", "bar"),
        ]
        
        # 设备启停状态
        equipment_status_params = [
            ("Equip_L_CH1_RunStatus", "低温主机1运行状态", ""),
            ("Equip_L_CH2_RunStatus", "低温主机2运行状态", ""),
            ("Equip_M_CH1_RunStatus", "中温主机1运行状态", ""),
            ("Equip_M_CH2_RunStatus", "中温主机2运行状态", ""),
            ("Equip_CT1_RunStatus", "冷却塔1运行状态", ""),
            ("Equip_CT2_RunStatus", "冷却塔2运行状态", ""),
            ("Equip_CT3_RunStatus", "冷却塔3运行状态", ""),
            ("Equip_CT4_RunStatus", "冷却塔4运行状态", ""),
        ]
        
        def calc_stats(data_list: List[Dict], param: str) -> tuple:
            """计算参数的平均值和标准差"""
            values = [float(d.get(param, 0) or 0) for d in data_list if d.get(param) is not None]
            if not values:
                return 0, 0
            avg = statistics.mean(values)
            std = statistics.stdev(values) if len(values) > 1 else 0
            return avg, std
        
        def analyze_params(param_list, data1, data2, cop1, cop2):
            results = []
            for param, name, unit in param_list:
                avg1, std1 = calc_stats(data1, param)
                avg2, std2 = calc_stats(data2, param)
                diff = avg2 - avg1
                diff_pct = (diff / avg1 * 100) if avg1 != 0 else 0
                
                # 稳定性分析
                stability_note = ""
                cv1 = (std1 / avg1 * 100) if avg1 != 0 else 0  # 变异系数
                cv2 = (std2 / avg2 * 100) if avg2 != 0 else 0
                
                if cv1 > 30 or cv2 > 30:
                    if cv2 > cv1 + 10:
                        stability_note = "AI控制波动较大"
                    elif cv1 > cv2 + 10:
                        stability_note = "AI控制更稳定"
                    else:
                        stability_note = "两模式波动均较大"
                elif cv1 < 10 and cv2 < 10:
                    stability_note = "两模式均稳定"
                elif cv2 < cv1:
                    stability_note = "AI控制更稳定"
                elif cv1 < cv2:
                    stability_note = "非AI控制更稳定"
                
                # 分析对COP的影响
                impact = ""
                if abs(diff_pct) > 5:
                    if "温度设定" in name or "LWT" in param:
                        if diff > 0:
                            impact = "出水温度设定值升高，可能降低制冷效率"
                        else:
                            impact = "出水温度设定值降低，有助于提高COP但增加能耗"
                    elif "压差" in name:
                        if diff > 0:
                            impact = "压差设定值升高，水泵功耗增加"
                        else:
                            impact = "压差设定值降低，可能影响系统流量"
                    elif "DryBulb" in param or "WetBulb" in param:
                        if diff > 0:
                            impact = "环境温度较高，系统负荷增大"
                        else:
                            impact = "环境温度较低，有利于系统效率"
                    elif "Cooling" in param:
                        if diff > 0:
                            impact = "冷负荷增大，系统运行压力增加"
                        else:
                            impact = "冷负荷减小"
                
                results.append(ParameterDifference(
                    parameter=param,
                    parameter_name=name,
                    without_ai_avg=round(avg1, 3),
                    without_ai_std=round(std1, 3),
                    with_ai_avg=round(avg2, 3),
                    with_ai_std=round(std2, 3),
                    difference=round(diff, 3),
                    difference_percent=round(diff_pct, 2),
                    stability_note=stability_note,
                    impact_on_cop=impact,
                    unit=unit
                ))
            return results
        
        # 分析各类参数
        env_diff = analyze_params(env_params, without_ai_data, with_ai_data, without_ai_cop, with_ai_cop)
        cooling_diff = analyze_params(cooling_load_params, without_ai_data, with_ai_data, without_ai_cop, with_ai_cop)
        setpoint_diff = analyze_params(control_setpoint_params, without_ai_data, with_ai_data, without_ai_cop, with_ai_cop)
        equip_diff = analyze_params(equipment_status_params, without_ai_data, with_ai_data, without_ai_cop, with_ai_cop)
        
        # 拓扑方案分析
        topo_without = {}
        topo_with = {}
        for d in without_ai_data:
            t = d.get("Sys_Topology", "unknown")
            topo_without[t] = topo_without.get(t, 0) + 1
        for d in with_ai_data:
            t = d.get("Sys_Topology", "unknown")
            topo_with[t] = topo_with.get(t, 0) + 1
        
        topology_analysis = {
            "without_ai_distribution": topo_without,
            "with_ai_distribution": topo_with,
            "is_different": set(topo_without.keys()) != set(topo_with.keys()),
            "message": ""
        }
        if topology_analysis["is_different"]:
            topology_analysis["message"] = "两种控制模式下使用的拓扑方案不同，可能影响COP对比准确性"
        
        # 确定主要原因
        primary_cause = ""
        secondary_causes = []
        
        # 找出差异最大的参数
        all_diffs = []
        for d in env_diff + cooling_diff + setpoint_diff:
            if abs(d.difference_percent) > 5:
                all_diffs.append((abs(d.difference_percent), d.parameter_name, d.difference, d.unit, d.impact_on_cop))
        
        all_diffs.sort(reverse=True)
        
        if all_diffs:
            top = all_diffs[0]
            direction = "升高" if all_diffs[0][2] > 0 else "降低"
            primary_cause = f"{top[1]}{direction}{abs(top[2]):.2f}{top[3]}（差异{top[0]:.1f}%）"
            if top[4]:
                primary_cause += f"，{top[4]}"
            
            for i, item in enumerate(all_diffs[1:4], 1):
                direction = "升高" if item[2] > 0 else "降低"
                cause = f"{item[1]}{direction}{abs(item[2]):.2f}{item[3]}（差异{item[0]:.1f}%）"
                if item[4]:
                    cause += f"，{item[4]}"
                secondary_causes.append(cause)
        
        # 检查设备启停差异
        equip_running_diff = []
        for ed in equip_diff:
            if abs(ed.difference) > 0.1:  # 运行状态有差异
                direction = "开启率增加" if ed.difference > 0 else "开启率减少"
                equip_running_diff.append(f"{ed.parameter_name}{direction}")
        
        if equip_running_diff:
            secondary_causes.append("设备启停差异：" + "、".join(equip_running_diff[:3]))
        
        if topology_analysis["is_different"]:
            secondary_causes.append("拓扑方案不同")
        
        if not primary_cause:
            primary_cause = "参数差异较小，需进一步分析控制策略逻辑"
        
        return ParameterDifferenceAnalysis(
            environment_params=env_diff,
            cooling_load_params=cooling_diff,
            control_setpoint_params=setpoint_diff,
            topology_analysis=topology_analysis,
            equipment_status_params=equip_diff,
            primary_cause=primary_cause,
            secondary_causes=secondary_causes
        )
    
    def _compare_by_condition(
        self,
        without_ai_data: List[Dict],
        with_ai_data: List[Dict],
        without_ai_cop: List[Dict],
        with_ai_cop: List[Dict],
        require_same_topology: bool = True,
        require_same_chiller_status: bool = True,
        similarity_threshold: int = 70,
    ) -> ConditionMatchedComparison:
        """
        同工况对比分析
        
        核心逻辑：在环境参数（温度、湿度）和负荷需求等不可控参数近似的情况下，
        对比AI开启和关闭时的COP效果差异
        
        筛选条件:
        - require_same_topology: 拓扑方案(Sys_Topology)必须一致
        - require_same_chiller_status: 主机启停状态必须一致
        - similarity_threshold: 工况相似度阈值
        """
        if not without_ai_data or not with_ai_data:
            return ConditionMatchedComparison(
                comparable_pairs=0,
                message="数据不足，无法进行同工况对比"
            )
        
        # 提取工况参数（包括拓扑和主机状态）
        without_ai_conditions = self._extract_conditions(
            without_ai_data, 
            include_topology=require_same_topology,
            include_chiller_status=require_same_chiller_status
        )
        with_ai_conditions = self._extract_conditions(
            with_ai_data,
            include_topology=require_same_topology,
            include_chiller_status=require_same_chiller_status
        )
        
        # 寻找相似工况的数据对
        raw_matched = []
        used_with_ai_indices = set()  # 避免重复匹配
        
        for i, cond1 in enumerate(without_ai_conditions):
            best_match = None
            best_similarity = 0
            
            for j, cond2 in enumerate(with_ai_conditions):
                if j in used_with_ai_indices:
                    continue
                
                # 拓扑方案必须一致（如果启用）
                if require_same_topology:
                    topo1 = cond1.get("topology")
                    topo2 = cond2.get("topology")
                    if topo1 is not None and topo2 is not None and topo1 != topo2:
                        continue
                
                # 主机启停状态必须一致（如果启用）
                if require_same_chiller_status:
                    status1 = cond1.get("chiller_status_key")
                    status2 = cond2.get("chiller_status_key")
                    if status1 is not None and status2 is not None and status1 != status2:
                        continue
                
                similarity = self._calculate_condition_similarity(cond1, cond2)
                if similarity > best_similarity and similarity >= similarity_threshold:
                    best_similarity = similarity
                    best_match = j
            
            if best_match is not None:
                used_with_ai_indices.add(best_match)
                raw_matched.append({
                    "without_ai_idx": i,
                    "with_ai_idx": best_match,
                    "similarity": best_similarity,
                    "without_ai_cond": cond1,
                    "with_ai_cond": with_ai_conditions[best_match],
                    "without_ai_cop_data": without_ai_cop[i] if i < len(without_ai_cop) else None,
                    "with_ai_cop_data": with_ai_cop[best_match] if best_match < len(with_ai_cop) else None,
                })
        
        if not raw_matched:
            return ConditionMatchedComparison(
                comparable_pairs=0,
                message="未找到相似工况的数据对（相似度阈值60%），可能两组数据的工况差异较大",
            )
        
        # 计算匹配数据的COP对比和工况差异
        valid_pairs = []
        without_ai_cops = []
        with_ai_cops = []
        pair_id = 0
        
        # 收集所有匹配对的工况差异统计
        diff_collectors = {
            "outdoor_temp": [],
            "outdoor_humidity": [],
            "wet_bulb_temp": [],
            "l_cooling_cap": [],
            "m_cooling_cap": [],
            "total_cooling_cap": [],
        }
        
        for pair in raw_matched:
            wc = pair["without_ai_cop_data"]
            ac = pair["with_ai_cop_data"]
            if not wc or not ac:
                continue
                
            w_cop = wc.get("system_cop") if isinstance(wc, dict) else getattr(wc, "system_cop", 0)
            a_cop = ac.get("system_cop") if isinstance(ac, dict) else getattr(ac, "system_cop", 0)
            
            if w_cop and a_cop and w_cop > 0 and a_cop > 0:
                pair_id += 1
                without_ai_cops.append(w_cop)
                with_ai_cops.append(a_cop)
                
                cop_imp = a_cop - w_cop
                cop_imp_pct = (cop_imp / w_cop * 100) if w_cop > 0 else 0
                
                # 提取双方工况参数
                w_cond = pair["without_ai_cond"]
                a_cond = pair["with_ai_cond"]
                
                # 计算各工况参数差异
                condition_diff = {}
                for key in diff_collectors.keys():
                    if w_cond.get(key) is not None and a_cond.get(key) is not None:
                        diff = abs(w_cond[key] - a_cond[key])
                        condition_diff[key] = round(diff, 2)
                        diff_collectors[key].append(diff)
                
                # 提取原始数据中的关键字段
                w_raw = w_cond.get("_raw_data", {})
                a_raw = a_cond.get("_raw_data", {})
                
                # 构建简化的原始数据（只保留工况和COP相关字段）
                without_ai_data = {
                    "timestamp": w_cond.get("timestamp"),
                    "system_cop": round(w_cop, 4),
                    "outdoor_temp": round(w_cond.get("outdoor_temp"), 2) if w_cond.get("outdoor_temp") else None,
                    "outdoor_humidity": round(w_cond.get("outdoor_humidity"), 1) if w_cond.get("outdoor_humidity") else None,
                    "wet_bulb_temp": round(w_cond.get("wet_bulb_temp"), 2) if w_cond.get("wet_bulb_temp") else None,
                    "l_cooling_cap": round(w_cond.get("l_cooling_cap"), 1) if w_cond.get("l_cooling_cap") else None,
                    "m_cooling_cap": round(w_cond.get("m_cooling_cap"), 1) if w_cond.get("m_cooling_cap") else None,
                    "total_cooling_cap": round(w_cond.get("total_cooling_cap"), 1) if w_cond.get("total_cooling_cap") else None,
                    "ctrl_mode": w_raw.get("Sys_CtrlMode", 0),
                }
                
                with_ai_data = {
                    "timestamp": a_cond.get("timestamp"),
                    "system_cop": round(a_cop, 4),
                    "outdoor_temp": round(a_cond.get("outdoor_temp"), 2) if a_cond.get("outdoor_temp") else None,
                    "outdoor_humidity": round(a_cond.get("outdoor_humidity"), 1) if a_cond.get("outdoor_humidity") else None,
                    "wet_bulb_temp": round(a_cond.get("wet_bulb_temp"), 2) if a_cond.get("wet_bulb_temp") else None,
                    "l_cooling_cap": round(a_cond.get("l_cooling_cap"), 1) if a_cond.get("l_cooling_cap") else None,
                    "m_cooling_cap": round(a_cond.get("m_cooling_cap"), 1) if a_cond.get("m_cooling_cap") else None,
                    "total_cooling_cap": round(a_cond.get("total_cooling_cap"), 1) if a_cond.get("total_cooling_cap") else None,
                    "ctrl_mode": a_raw.get("Sys_CtrlMode", 1),
                }
                
                valid_pairs.append(ConditionMatchedPair(
                    pair_id=pair_id,
                    without_ai_timestamp=str(w_cond.get("timestamp", "")),
                    with_ai_timestamp=str(a_cond.get("timestamp", "")),
                    without_ai_cop=round(w_cop, 4),
                    with_ai_cop=round(a_cop, 4),
                    cop_improvement=round(cop_imp, 4),
                    cop_improvement_percent=round(cop_imp_pct, 2),
                    similarity=round(pair["similarity"], 1),
                    without_ai_data=without_ai_data,
                    with_ai_data=with_ai_data,
                    condition_diff=condition_diff,
                ))
        
        if not without_ai_cops:
            return ConditionMatchedComparison(
                comparable_pairs=len(raw_matched),
                message="匹配的数据缺少有效COP值",
            )
        
        avg_without = statistics.mean(without_ai_cops)
        avg_with = statistics.mean(with_ai_cops)
        improvement = avg_with - avg_without
        improvement_percent = (improvement / avg_without * 100) if avg_without > 0 else 0
        avg_similarity = statistics.mean([p.similarity for p in valid_pairs])
        
        # 统计匹配工况的差异（证明相似性）
        condition_diff_stats = {}
        param_config = {
            "outdoor_temp": {"name": "室外干球温度", "unit": "°C", "threshold": "±3°C"},
            "outdoor_humidity": {"name": "室外湿度", "unit": "%", "threshold": "±10%"},
            "wet_bulb_temp": {"name": "湿球温度", "unit": "°C", "threshold": "±2°C"},
            "l_cooling_cap": {"name": "低温系统冷负荷", "unit": "kW", "threshold": "±20%"},
            "m_cooling_cap": {"name": "中温系统冷负荷", "unit": "kW", "threshold": "±20%"},
            "total_cooling_cap": {"name": "总冷负荷", "unit": "kW", "threshold": "±15%"},
        }
        
        for key, diffs in diff_collectors.items():
            if diffs:
                cfg = param_config.get(key, {})
                condition_diff_stats[key] = {
                    "name": cfg.get("name", key),
                    "avg_diff": round(statistics.mean(diffs), 2),
                    "max_diff": round(max(diffs), 2),
                    "min_diff": round(min(diffs), 2),
                    "unit": cfg.get("unit", ""),
                    "threshold": cfg.get("threshold", ""),
                }
        
        # 返回全部匹配对详情（按序号排序，保持原始顺序）
        all_pairs = sorted(valid_pairs, key=lambda x: x.pair_id)
        
        return ConditionMatchedComparison(
            comparable_pairs=len(valid_pairs),
            avg_similarity=round(avg_similarity, 1),
            without_ai_avg_cop=round(avg_without, 4),
            with_ai_avg_cop=round(avg_with, 4),
            cop_improvement=round(improvement, 4),
            avg_cop_improvement_percent=round(improvement_percent, 2),
            message=f"基于{len(valid_pairs)}组相似工况数据对比（平均相似度{avg_similarity:.0f}%）",
            condition_diff_stats=condition_diff_stats,
            matched_pairs=all_pairs,
        )
    
    def _extract_conditions(
        self, 
        data: List[Dict],
        include_topology: bool = True,
        include_chiller_status: bool = True
    ) -> List[Dict]:
        """
        提取工况参数
        
        参数包括：
        - 室外干球温度 (Env_DryBulbTemp)
        - 室外湿度 (Env_RelHumidity)
        - 湿球温度 (Env_WetBulbTemp)
        - 低温系统冷负荷 (Res_L_CoolingCap1 + Res_L_CoolingCap2)
        - 中温系统冷负荷 (Res_M_CoolingCap1 + Res_M_CoolingCap2)
        - 总冷负荷
        - 拓扑方案 (Sys_Topology) - 可选
        - 主机启停状态 - 可选
        """
        conditions = []
        for row in data:
            # 低温系统冷负荷
            l_cooling = (row.get("Res_L_CoolingCap1") or 0) + (row.get("Res_L_CoolingCap2") or 0)
            # 中温系统冷负荷
            m_cooling = (row.get("Res_M_CoolingCap1") or 0) + (row.get("Res_M_CoolingCap2") or 0)
            # 总冷负荷
            total_cooling = l_cooling + m_cooling
            
            cond = {
                "outdoor_temp": row.get("Env_DryBulbTemp"),
                "outdoor_humidity": row.get("Env_RelHumidity") or row.get("Env_Humidity"),
                "wet_bulb_temp": row.get("Env_WetBulbTemp"),
                "l_cooling_cap": l_cooling if l_cooling > 0 else None,
                "m_cooling_cap": m_cooling if m_cooling > 0 else None,
                "total_cooling_cap": total_cooling if total_cooling > 0 else None,
                "timestamp": row.get("timestamp"),
                "_raw_data": row,  # 保留原始数据引用
            }
            
            # 拓扑方案
            if include_topology:
                cond["topology"] = row.get("Sys_Topology")
            
            # 主机启停状态 - 生成状态特征键
            if include_chiller_status:
                chiller_status = []
                # 低温冻水机组
                for key in ["Equip_L_CH1_RunStatus", "Equip_L_CH2_RunStatus", 
                           "Equip_M_CH3_RunStatus", "Equip_M_CH4_RunStatus"]:
                    status = row.get(key)
                    if status is not None:
                        chiller_status.append(f"{key}:{int(status)}")
                cond["chiller_status_key"] = "|".join(sorted(chiller_status)) if chiller_status else None
            
            conditions.append(cond)
        return conditions
    
    def _calculate_condition_similarity(self, cond1: Dict, cond2: Dict) -> float:
        """
        计算两个工况的相似度(0-100)
        
        判断依据：
        - 室外干球温度: ±3°C
        - 室外湿度: ±10%
        - 湿球温度: ±2°C
        - 低温系统冷负荷: ±20%
        - 中温系统冷负荷: ±20%
        - 总冷负荷: ±15%
        """
        scores = []
        weights = []
        
        # 室外干球温度相似度 (±3°C内为100分) - 权重高
        if cond1.get("outdoor_temp") and cond2.get("outdoor_temp"):
            temp_diff = abs(cond1["outdoor_temp"] - cond2["outdoor_temp"])
            temp_score = max(0, 100 - temp_diff * 33.3)  # 3°C时为0分
            scores.append(temp_score)
            weights.append(2.0)  # 高权重
        
        # 室外湿度相似度 (±10%内为100分)
        if cond1.get("outdoor_humidity") and cond2.get("outdoor_humidity"):
            hum_diff = abs(cond1["outdoor_humidity"] - cond2["outdoor_humidity"])
            hum_score = max(0, 100 - hum_diff * 10)  # 10%时为0分
            scores.append(hum_score)
            weights.append(1.5)
        
        # 湿球温度相似度 (±2°C内为100分) - 权重高
        if cond1.get("wet_bulb_temp") and cond2.get("wet_bulb_temp"):
            wb_diff = abs(cond1["wet_bulb_temp"] - cond2["wet_bulb_temp"])
            wb_score = max(0, 100 - wb_diff * 50)  # 2°C时为0分
            scores.append(wb_score)
            weights.append(2.0)  # 高权重
        
        # 低温系统冷负荷相似度 (±20%内为100分)
        if cond1.get("l_cooling_cap") and cond2.get("l_cooling_cap"):
            c1, c2 = cond1["l_cooling_cap"], cond2["l_cooling_cap"]
            if c1 > 0 and c2 > 0:
                load_ratio = min(c1, c2) / max(c1, c2)
                l_score = max(0, (load_ratio - 0.8) / 0.2 * 100)  # 80%以下为0分
                scores.append(l_score)
                weights.append(1.5)
        
        # 中温系统冷负荷相似度 (±20%内为100分)
        if cond1.get("m_cooling_cap") and cond2.get("m_cooling_cap"):
            c1, c2 = cond1["m_cooling_cap"], cond2["m_cooling_cap"]
            if c1 > 0 and c2 > 0:
                load_ratio = min(c1, c2) / max(c1, c2)
                m_score = max(0, (load_ratio - 0.8) / 0.2 * 100)  # 80%以下为0分
                scores.append(m_score)
                weights.append(1.5)
        
        # 总冷负荷相似度 (±15%内为100分) - 权重最高
        if cond1.get("total_cooling_cap") and cond2.get("total_cooling_cap"):
            c1, c2 = cond1["total_cooling_cap"], cond2["total_cooling_cap"]
            if c1 > 0 and c2 > 0:
                load_ratio = min(c1, c2) / max(c1, c2)
                total_score = max(0, (load_ratio - 0.85) / 0.15 * 100)  # 85%以下为0分
                scores.append(total_score)
                weights.append(2.5)  # 最高权重
        
        if not scores:
            return 0
        
        # 加权平均
        weighted_sum = sum(s * w for s, w in zip(scores, weights))
        total_weight = sum(weights)
        return weighted_sum / total_weight if total_weight > 0 else 0
    
    def _summarize_conditions(self, conditions: List[Dict]) -> Dict[str, Any]:
        """汇总工况统计"""
        result = {}
        
        for key in ["outdoor_temp", "outdoor_humidity", "load_rate", "cooling_load"]:
            values = [c.get(key) for c in conditions if c.get(key) is not None]
            if values:
                result[key] = {
                    "min": round(min(values), 2),
                    "max": round(max(values), 2),
                    "avg": round(statistics.mean(values), 2),
                    "std": round(statistics.stdev(values), 2) if len(values) > 1 else 0,
                }
        
        return result
    
    
    async def analyze_pre_sales(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[Dict[str, Any]] = None,
        electricity_price: float = 0.8,
    ) -> PreSalesAnalysis:
        """
        售前预测分析（增强版）- 设备性能推理、不良现象识别、时序分析
        """
        from app.modules.topology.service import topology_service
        
        analysis_id = generate_id("presales")
        
        # 计算基线COP数据
        cop_stats = self._calculate_cop_stats(cop_results or data)
        baseline_cop = cop_stats.get("mean", 3.0)
        best_cop = cop_stats.get("max", baseline_cop * 1.2)
        worst_cop = cop_stats.get("min", baseline_cop * 0.8)
        cop_std = cop_stats.get("std", 0)
        
        # 计算基线能耗
        total_energy = 0
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    total_energy += r.get("energy_consumption_kwh", 0)
                else:
                    total_energy += getattr(r, "energy_consumption_kwh", 0)
        
        # 数据时间范围
        data_period = self._extract_data_period(data)
        
        # ========== 设备性能分析 ==========
        equipment_performance = self._analyze_equipment_performance(data, topology_service, cop_results)
        
        # ========== 不良现象识别 ==========
        anomalies, anomaly_summary = self._identify_anomalies(data, cop_results, topology_service)
        
        # ========== 控制参数分析（设定值与效果关系）==========
        control_analysis = self._analyze_control_parameters(data, cop_results, topology_service)
        
        # ========== 时序数据（用于图表）==========
        time_series = self._build_time_series_data(data, cop_results, topology_service)
        
        # ========== 预测优化效果（多维度推理）==========
        optimization_result = self._calculate_optimization_potential_advanced(
            data, cop_results, baseline_cop, best_cop, worst_cop,
            control_analysis, anomalies, equipment_performance
        )
        
        predicted_cop = optimization_result["predicted_cop"]
        cop_improvement = optimization_result["cop_improvement_percent"] / 100
        predicted_energy_saving_percent = optimization_result["energy_saving_percent"]
        
        data_hours = len(cop_results or data) * 5 / 60 if (cop_results or data) else 1
        annual_hours = 8760
        scale_factor = annual_hours / max(data_hours, 1)
        
        predicted_annual_saving_kwh = total_energy * predicted_energy_saving_percent / 100 * scale_factor
        predicted_cost_saving_yuan = predicted_annual_saving_kwh * electricity_price
        
        # ========== 优化潜力明细（基于实际数据推理）==========
        optimization_potential = optimization_result["optimization_details"]
        
        return PreSalesAnalysis(
            analysis_id=analysis_id,
            total_records=len(data),
            data_period=data_period,
            baseline_cop=round(baseline_cop, 3),
            baseline_energy_kwh=round(total_energy, 2),
            best_cop=round(best_cop, 3),
            worst_cop=round(worst_cop, 3),
            cop_std=round(cop_std, 3),
            predicted_cop=round(predicted_cop, 3),
            predicted_energy_saving_percent=round(predicted_energy_saving_percent, 1),
            predicted_annual_saving_kwh=round(predicted_annual_saving_kwh, 0),
            predicted_cost_saving_yuan=round(predicted_cost_saving_yuan, 0),
            electricity_price=electricity_price,
            equipment_performance=equipment_performance,
            anomalies=anomalies,
            anomaly_summary=anomaly_summary,
            control_analysis=control_analysis,
            time_series=time_series,
            optimization_potential=optimization_potential,
        )
    
    def _extract_data_period(self, data: List[Dict[str, Any]]) -> Dict[str, str]:
        """提取数据时间范围"""
        timestamps = []
        for d in data:
            ts = d.get("timestamp") or d.get("_receive_time")
            if ts:
                timestamps.append(ts)
        
        if timestamps:
            timestamps.sort()
            return {"start": timestamps[0], "end": timestamps[-1]}
        return {}
    
    def _analyze_equipment_performance(
        self, data: List[Dict[str, Any]], topology_service, cop_results: List[Dict[str, Any]] = None
    ) -> List[EquipmentPerformance]:
        """分析设备性能 - 支持人工设定区间和基于实际数据推理的最佳区间"""
        equipments = []
        
        # 人工设定的最佳负载区间（基准值）
        PRESET_OPTIMAL_LOAD = {"min": 70, "max": 85}
        
        # 获取COP列表用于推理最佳区间
        cop_list = []
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    cop = r.get("system_cop", 0)
                else:
                    cop = getattr(r, "system_cop", 0)
                cop_list.append(cop if cop else 0)
        
        # 计算高COP阈值
        valid_cops = [c for c in cop_list if c > 0]
        high_cop_threshold = statistics.mean(valid_cops) * 1.05 if valid_cops else 0
        
        # 冷水机组分析
        chiller_configs = [
            ("CHLR01", "Equip_L_CH1_RunStatus", "Equip_L_CH1_LoadRate", "Res_L_CH1_Power"),
            ("CHLR02", "Equip_L_CH2_RunStatus", "Equip_L_CH2_LoadRate", "Res_L_CH2_Power"),
            ("CHLR03", "Equip_M_CH3_RunStatus", "Equip_M_CH3_LoadRate", "Res_M_CH3_Power"),
            ("CHLR04", "Equip_M_CH4_RunStatus", "Equip_M_CH4_LoadRate", "Res_M_CH4_Power"),
        ]
        
        for equip_id, run_key, load_key, power_key in chiller_configs:
            run_values = [d.get(run_key, 0) for d in data if run_key in d]
            load_values = [d.get(load_key, 0) for d in data if load_key in d and d.get(run_key, 0) == 1]
            power_values = [d.get(power_key, 0) for d in data if power_key in d and d.get(run_key, 0) == 1]
            
            if not run_values:
                continue
            
            running_count = sum(1 for v in run_values if v == 1)
            running_rate = running_count / len(run_values) * 100 if run_values else 0
            running_hours = running_count * 5 / 60  # 假设5分钟间隔
            
            avg_load = statistics.mean(load_values) if load_values else 0
            avg_power = statistics.mean(power_values) if power_values else 0
            
            # ========== 基于实际数据推理最佳区间 ==========
            inferred_optimal_min = PRESET_OPTIMAL_LOAD["min"]
            inferred_optimal_max = PRESET_OPTIMAL_LOAD["max"]
            has_inferred_range = False
            
            if cop_list and len(cop_list) == len(data):
                # 收集高COP时的负载率
                high_cop_loads = []
                for i, d in enumerate(data):
                    if i < len(cop_list) and cop_list[i] >= high_cop_threshold:
                        if d.get(run_key, 0) == 1 and load_key in d:
                            load_val = d.get(load_key, 0)
                            if load_val > 0:
                                high_cop_loads.append(load_val)
                
                if len(high_cop_loads) >= 5:
                    # 使用高COP时的负载分布推理最佳区间
                    high_cop_loads.sort()
                    # 取25%-75%分位数作为最佳区间
                    q1_idx = int(len(high_cop_loads) * 0.25)
                    q3_idx = int(len(high_cop_loads) * 0.75)
                    inferred_optimal_min = round(high_cop_loads[q1_idx], 1)
                    inferred_optimal_max = round(high_cop_loads[q3_idx], 1)
                    has_inferred_range = True
            
            # 构建最佳区间字符串
            if has_inferred_range:
                optimal_load_range = f"推理: {inferred_optimal_min}%-{inferred_optimal_max}% (基准: {PRESET_OPTIMAL_LOAD['min']}%-{PRESET_OPTIMAL_LOAD['max']}%)"
            else:
                optimal_load_range = f"{PRESET_OPTIMAL_LOAD['min']}%-{PRESET_OPTIMAL_LOAD['max']}% (人工设定)"
            
            # 评级（使用推理区间或基准区间）
            eval_min = inferred_optimal_min if has_inferred_range else PRESET_OPTIMAL_LOAD["min"]
            eval_max = inferred_optimal_max if has_inferred_range else PRESET_OPTIMAL_LOAD["max"]
            
            if avg_load >= eval_min and avg_load <= eval_max:
                load_rating = "最佳"
            elif avg_load >= eval_min * 0.7 and avg_load <= eval_max * 1.1:
                load_rating = "正常"
            elif avg_load < eval_min * 0.7:
                load_rating = "偏低"
            else:
                load_rating = "过高"
            
            efficiency_rating = "良好"
            if avg_power > 0 and avg_load > 0:
                efficiency_score = avg_load / (avg_power / 100)
                if efficiency_score > 1.2:
                    efficiency_rating = "优秀"
                elif efficiency_score < 0.8:
                    efficiency_rating = "较差"
            
            equipments.append(EquipmentPerformance(
                equipment_id=equip_id,
                equipment_name=topology_service.get_device_name(equip_id),
                equipment_type="chiller",
                running_hours=round(running_hours, 1),
                running_rate=round(running_rate, 1),
                avg_efficiency=round(avg_power, 1) if avg_power else 0,
                efficiency_rating=efficiency_rating,
                avg_load_rate=round(avg_load, 1),
                optimal_load_range=optimal_load_range,
                load_rating=load_rating,
            ))
        
        return equipments
    
    def _identify_anomalies(
        self, data: List[Dict[str, Any]], cop_results: List[Dict[str, Any]], topology_service
    ) -> tuple:
        """识别不良现象 - 基于实际数据动态推理高效区间"""
        anomalies = []
        anomaly_id = 0
        
        # 构建COP列表用于推理高效区间
        cop_list = []
        cop_by_timestamp = {}  # 时间戳到COP的映射
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    cop = r.get("system_cop", 0)
                    ts = r.get("timestamp", "")
                else:
                    cop = getattr(r, "system_cop", 0)
                    ts = getattr(r, "timestamp", "")
                cop_list.append(cop if cop else 0)
                if ts and cop:
                    cop_by_timestamp[ts] = cop
        
        # 计算基线COP（平均值）
        valid_cops = [c for c in cop_list if c > 0]
        avg_cop = statistics.mean(valid_cops) if valid_cops else 0
        baseline_cop = avg_cop  # 基线COP
        high_cop_threshold = avg_cop * 1.05 if avg_cop > 0 else 0
        
        # 定义检测规则 (参数ID, 参数名, 默认下限, 默认上限, 异常类型, 影响描述, 单位)
        rules = [
            ("Ctrl_L_CHP_PressDiffSet", "低温冷冻水泵压差设定值", 0.8, 1.8, "pressure_abnormal", "压差过高增加水泵能耗，过低影响冷量输送", "bar"),
            ("Ctrl_M_CHP_PressDiffSet", "中温冷冻水泵压差设定值", 0.8, 1.8, "pressure_abnormal", "压差过高增加水泵能耗，过低影响冷量输送", "bar"),
            ("Ctrl_CH1_OutletTempSet", "冷水机组#1出水温度设定值", 5, 12, "temp_abnormal", "出水温度过低增加能耗，过高影响制冷效果", "°C"),
            ("Ctrl_CH2_OutletTempSet", "冷水机组#2出水温度设定值", 5, 12, "temp_abnormal", "出水温度过低增加能耗，过高影响制冷效果", "°C"),
            ("Ctrl_CH3_OutletTempSet", "冷水机组#3出水温度设定值", 5, 12, "temp_abnormal", "出水温度过低增加能耗，过高影响制冷效果", "°C"),
            ("Ctrl_CH4_OutletTempSet", "冷水机组#4出水温度设定值", 5, 12, "temp_abnormal", "出水温度过低增加能耗，过高影响制冷效果", "°C"),
            ("Sys_CW_InletTemp", "冷却水出水温度", 26, 35, "temp_abnormal", "冷却水温度过高导致冷机效率下降", "°C"),
            ("Sys_CW_TempDiff", "冷却水温差", 3, 7, "temp_abnormal", "温差过小说明冷却效率低，过大可能流量不足", "°C"),
        ]
        
        for param_id, param_name, default_lower, default_upper, anomaly_type, impact, unit in rules:
            values_with_time = []
            values_with_index = []
            for i, d in enumerate(data):
                if param_id in d and d.get(param_id) is not None:
                    ts = d.get("timestamp") or d.get("_receive_time") or ""
                    values_with_time.append((ts, d[param_id]))
                    values_with_index.append((i, d[param_id]))
            
            if not values_with_time:
                continue
            
            # ========== 基于实际数据动态推理高效区间 ==========
            lower = default_lower
            upper = default_upper
            is_inferred = False
            infer_source = ""
            
            # 收集所有参数值用于统计
            all_param_values = [val for _, val in values_with_index if val is not None]
            
            if cop_list and len(cop_list) == len(data):
                # 方法1: 优先使用高COP时的参数分布
                high_cop_values = []
                for idx, val in values_with_index:
                    if idx < len(cop_list) and cop_list[idx] >= high_cop_threshold:
                        high_cop_values.append(val)
                
                if len(high_cop_values) >= 5:
                    # 使用高COP时的10%-90%分位数作为高效区间
                    high_cop_values.sort()
                    q10_idx = max(0, int(len(high_cop_values) * 0.1))
                    q90_idx = min(len(high_cop_values) - 1, int(len(high_cop_values) * 0.9))
                    lower = round(high_cop_values[q10_idx], 2)
                    upper = round(high_cop_values[q90_idx], 2)
                    is_inferred = True
                    infer_source = "高COP"
            
            # 方法2: 如果高COP数据不足，使用整体数据分布（中位数±1.5倍IQR）
            if not is_inferred and len(all_param_values) >= 10:
                all_param_values.sort()
                n = len(all_param_values)
                q25_idx = int(n * 0.25)
                q50_idx = int(n * 0.5)
                q75_idx = int(n * 0.75)
                
                q25 = all_param_values[q25_idx]
                q75 = all_param_values[q75_idx]
                iqr = q75 - q25
                
                # 使用 Q25 - 0.5*IQR 到 Q75 + 0.5*IQR 作为正常范围
                lower = round(max(0, q25 - 0.5 * iqr), 2)
                upper = round(q75 + 0.5 * iqr, 2)
                is_inferred = True
                infer_source = "数据分布"
            
            # 确保区间有意义
            if is_inferred and (upper <= lower or (upper - lower) < 0.01):
                # 使用均值±标准差
                if all_param_values:
                    mean_val = statistics.mean(all_param_values)
                    std_val = statistics.stdev(all_param_values) if len(all_param_values) > 1 else mean_val * 0.1
                    lower = round(max(0, mean_val - std_val), 2)
                    upper = round(mean_val + std_val, 2)
                    infer_source = "均值±标准差"
                else:
                    lower = default_lower
                    upper = default_upper
                    is_inferred = False
            
            # 构建显示的范围字符串
            if is_inferred:
                expected_range_str = f"{lower} - {upper} {unit} ({infer_source}推理)"
            else:
                expected_range_str = f"{default_lower} - {default_upper} {unit} (默认基准)"
            
            # 检测异常区间
            anomaly_periods = []
            current_start = None
            current_values = []
            current_timestamps = []  # 记录时间戳用于查找COP
            
            for ts, val in values_with_time:
                is_anomaly = val < lower or val > upper
                if is_anomaly:
                    if current_start is None:
                        current_start = ts
                    current_values.append(val)
                    current_timestamps.append(ts)
                else:
                    if current_start is not None:
                        anomaly_periods.append({
                            "start": current_start,
                            "end": ts,
                            "values": current_values,
                            "timestamps": current_timestamps,
                        })
                        current_start = None
                        current_values = []
                        current_timestamps = []
            
            if current_start is not None and current_values:
                anomaly_periods.append({
                    "start": current_start,
                    "end": values_with_time[-1][0] if values_with_time else "",
                    "values": current_values,
                    "timestamps": current_timestamps,
                })
            
            # 汇总异常 - 将同一参数的多个异常时段合并为一条记录
            if anomaly_periods:
                anomaly_id += 1
                
                # 生成时间分段列表
                time_segments = []
                total_duration = 0
                all_values = []
                max_severity = "warning"
                
                for seg_idx, period in enumerate(anomaly_periods, 1):
                    duration = len(period["values"]) * 5  # 假设5分钟间隔
                    total_duration += duration
                    all_values.extend(period["values"])
                    
                    seg_avg = statistics.mean(period["values"]) if period["values"] else 0
                    seg_min = min(period["values"]) if period["values"] else 0
                    seg_max = max(period["values"]) if period["values"] else 0
                    
                    # 计算该分段时间内的系统COP均值
                    segment_cops = []
                    for ts in period.get("timestamps", []):
                        if ts in cop_by_timestamp:
                            segment_cops.append(cop_by_timestamp[ts])
                    segment_cop_avg = statistics.mean(segment_cops) if segment_cops else 0
                    
                    # 计算与基线COP的差异百分比
                    cop_diff_percent = 0
                    if baseline_cop > 0 and segment_cop_avg > 0:
                        cop_diff_percent = round((segment_cop_avg - baseline_cop) / baseline_cop * 100, 2)
                    
                    # 检查是否是严重异常
                    if seg_avg < lower * 0.8 or seg_avg > upper * 1.2:
                        max_severity = "critical"
                    
                    time_segments.append(AnomalyTimeSegment(
                        segment_id=seg_idx,
                        start_time=period["start"],
                        end_time=period["end"],
                        duration_minutes=duration,
                        avg_value=round(seg_avg, 2),
                        min_value=round(seg_min, 2),
                        max_value=round(seg_max, 2),
                        data_points=len(period["values"]),
                        segment_cop_avg=round(segment_cop_avg, 3),
                        baseline_cop=round(baseline_cop, 3),
                        cop_diff_from_baseline=cop_diff_percent,
                    ))
                
                overall_avg = statistics.mean(all_values) if all_values else 0
                
                anomalies.append(AnomalyRecord(
                    anomaly_id=f"ANO-{anomaly_id:03d}",
                    anomaly_type=anomaly_type,
                    parameter=param_id,
                    parameter_name=param_name,
                    severity=max_severity,
                    start_time=anomaly_periods[0]["start"] if anomaly_periods else "",
                    end_time=anomaly_periods[-1]["end"] if anomaly_periods else "",
                    duration_minutes=total_duration,
                    occurrence_count=len(anomaly_periods),
                    avg_value=round(overall_avg, 2),
                    expected_range=expected_range_str,
                    impact_description=impact,
                    time_segments=time_segments,
                ))
        
        # COP异常检测
        if cop_results:
            cop_values = []
            for r in cop_results:
                if isinstance(r, dict):
                    cop = r.get("system_cop", 0)
                    ts = r.get("timestamp", "")
                else:
                    cop = getattr(r, "system_cop", 0)
                    ts = getattr(r, "timestamp", "")
                if cop and cop > 0:
                    cop_values.append((ts, cop))
            
            if cop_values:
                avg_cop = statistics.mean([v for _, v in cop_values])
                low_cop_threshold = avg_cop * 0.7
                
                low_cop_periods = []
                current_start = None
                current_values = []
                
                for ts, cop in cop_values:
                    if cop < low_cop_threshold:
                        if current_start is None:
                            current_start = ts
                        current_values.append(cop)
                    else:
                        if current_start is not None:
                            low_cop_periods.append({
                                "start": current_start,
                                "end": ts,
                                "values": current_values,
                            })
                            current_start = None
                            current_values = []
                
                if current_start and current_values:
                    low_cop_periods.append({
                        "start": current_start,
                        "end": cop_values[-1][0] if cop_values else "",
                        "values": current_values,
                    })
                
                # 合并所有低COP时段为一条记录，包含时间分段
                if low_cop_periods:
                    anomaly_id += 1
                    cop_time_segments = []
                    total_cop_duration = 0
                    all_cop_values = []
                    max_cop_severity = "warning"
                    
                    for seg_idx, period in enumerate(low_cop_periods, 1):
                        duration = len(period["values"]) * 5
                        total_cop_duration += duration
                        all_cop_values.extend(period["values"])
                        
                        seg_avg = statistics.mean(period["values"]) if period["values"] else 0
                        seg_min = min(period["values"]) if period["values"] else 0
                        seg_max = max(period["values"]) if period["values"] else 0
                        
                        # COP异常时，segment_cop_avg 就是 seg_avg（本身就是COP值）
                        cop_diff_percent = 0
                        if baseline_cop > 0 and seg_avg > 0:
                            cop_diff_percent = round((seg_avg - baseline_cop) / baseline_cop * 100, 2)
                        
                        if seg_avg < avg_cop * 0.5:
                            max_cop_severity = "critical"
                        
                        cop_time_segments.append(AnomalyTimeSegment(
                            segment_id=seg_idx,
                            start_time=period["start"],
                            end_time=period["end"],
                            duration_minutes=duration,
                            avg_value=round(seg_avg, 3),
                            min_value=round(seg_min, 3),
                            max_value=round(seg_max, 3),
                            data_points=len(period["values"]),
                            segment_cop_avg=round(seg_avg, 3),
                            baseline_cop=round(baseline_cop, 3),
                            cop_diff_from_baseline=cop_diff_percent,
                        ))
                    
                    overall_cop_avg = statistics.mean(all_cop_values) if all_cop_values else 0
                    
                    anomalies.append(AnomalyRecord(
                        anomaly_id=f"ANO-{anomaly_id:03d}",
                        anomaly_type="low_cop",
                        parameter="system_cop",
                        parameter_name="系统COP",
                        severity=max_cop_severity,
                        start_time=low_cop_periods[0]["start"] if low_cop_periods else "",
                        end_time=low_cop_periods[-1]["end"] if low_cop_periods else "",
                        duration_minutes=total_cop_duration,
                        occurrence_count=len(low_cop_periods),
                        avg_value=round(overall_cop_avg, 3),
                        expected_range=f">{round(low_cop_threshold, 2)}",
                        impact_description="COP过低表示系统能效不佳，需检查设备运行状态和控制参数",
                        time_segments=cop_time_segments,
                    ))
        
        # ========== 能耗类不良现象检测 ==========
        
        # 辅助函数：分析分段内的关键影响因素
        def analyze_segment_factors(data_indices: List[int], data: List[Dict], cop_by_ts: Dict) -> List[SegmentInfluenceFactor]:
            """分析某个时段内的关键影响因素变化"""
            factors = []
            if not data_indices or len(data_indices) < 2:
                return factors
            
            # 关键影响因素列表 (id, name, impact_desc)
            factor_params = [
                ("Env_WetBulbTemp", "湿球温度", "湿球温度升高会降低冷却塔效率，导致COP下降"),
                ("Env_DryBulbTemp", "室外干球温度", "室外温度升高增加冷负荷和制冷难度"),
                ("Env_RelHumidity", "室外相对湿度", "湿度变化影响蒸发冷却效果"),
                ("Res_L_CoolingCap1", "低温冷负荷1", "冷负荷变化影响设备运行状态"),
                ("Res_M_CoolingCap1", "中温冷负荷1", "冷负荷变化影响设备运行状态"),
                ("Sys_CW_InletTemp", "冷却水进水温度", "冷却水温度影响冷机效率"),
                ("Sys_CW_TempDiff", "冷却水温差", "温差过小说明换热效率低"),
            ]
            
            first_idx = data_indices[0]
            last_idx = data_indices[-1]
            
            for param_id, param_name, impact_desc in factor_params:
                values = []
                for idx in data_indices:
                    if idx < len(data) and param_id in data[idx]:
                        val = data[idx].get(param_id)
                        if val is not None:
                            values.append(val)
                
                if len(values) >= 2:
                    start_val = values[0]
                    end_val = values[-1]
                    avg_val = statistics.mean(values)
                    change = end_val - start_val
                    change_pct = (change / start_val * 100) if start_val != 0 else 0
                    
                    # 只记录有明显变化的因素
                    if abs(change_pct) > 5 or abs(change) > 1:
                        direction = "上升" if change > 0 else ("下降" if change < 0 else "稳定")
                        factors.append(SegmentInfluenceFactor(
                            factor_name=param_name,
                            factor_id=param_id,
                            start_value=round(start_val, 2),
                            end_value=round(end_val, 2),
                            avg_value=round(avg_val, 2),
                            change_amount=round(change, 2),
                            change_percent=round(change_pct, 1),
                            change_direction=direction,
                            impact_note=impact_desc if abs(change_pct) > 10 else "",
                        ))
            
            # 按变化幅度排序，取前5个
            factors.sort(key=lambda x: abs(x.change_percent), reverse=True)
            return factors[:5]
        
        # 1. COP剧烈波动检测
        if cop_results and len(cop_list) > 10:
            # 计算滑动窗口内的COP标准差
            window_size = 6  # 30分钟窗口
            cop_volatility_periods = []
            current_start = None
            current_indices = []
            
            for i in range(len(cop_list) - window_size + 1):
                window = cop_list[i:i + window_size]
                valid_window = [c for c in window if c > 0]
                if len(valid_window) >= 3:
                    window_std = statistics.stdev(valid_window)
                    window_mean = statistics.mean(valid_window)
                    cv = window_std / window_mean if window_mean > 0 else 0  # 变异系数
                    
                    if cv > 0.15:  # 变异系数超过15%视为剧烈波动
                        if current_start is None:
                            current_start = i
                        current_indices.append(i)
                    else:
                        if current_start is not None and len(current_indices) >= 2:
                            cop_volatility_periods.append({
                                "start_idx": current_start,
                                "end_idx": current_indices[-1] + window_size - 1,
                                "indices": list(range(current_start, current_indices[-1] + window_size)),
                            })
                        current_start = None
                        current_indices = []
            
            if current_start is not None and len(current_indices) >= 2:
                cop_volatility_periods.append({
                    "start_idx": current_start,
                    "end_idx": current_indices[-1] + window_size - 1,
                    "indices": list(range(current_start, min(current_indices[-1] + window_size, len(data)))),
                })
            
            if cop_volatility_periods:
                anomaly_id += 1
                volatility_segments = []
                total_vol_duration = 0
                
                for seg_idx, period in enumerate(cop_volatility_periods, 1):
                    indices = period["indices"]
                    duration = len(indices) * 5
                    total_vol_duration += duration
                    
                    seg_cops = [cop_list[i] for i in indices if i < len(cop_list) and cop_list[i] > 0]
                    seg_avg = statistics.mean(seg_cops) if seg_cops else 0
                    seg_std = statistics.stdev(seg_cops) if len(seg_cops) > 1 else 0
                    seg_min = min(seg_cops) if seg_cops else 0
                    seg_max = max(seg_cops) if seg_cops else 0
                    
                    start_ts = data[indices[0]].get("timestamp", "") if indices[0] < len(data) else ""
                    end_ts = data[indices[-1]].get("timestamp", "") if indices[-1] < len(data) else ""
                    
                    cop_diff_pct = round((seg_avg - baseline_cop) / baseline_cop * 100, 2) if baseline_cop > 0 else 0
                    
                    # 分析关键影响因素
                    factors = analyze_segment_factors(indices, data, cop_by_timestamp)
                    
                    # 计算该分段的 CV 值（变异系数 = 标准差/均值）
                    seg_cv = (seg_std / seg_avg * 100) if seg_avg > 0 else 0
                    
                    volatility_segments.append(AnomalyTimeSegment(
                        segment_id=seg_idx,
                        start_time=start_ts,
                        end_time=end_ts,
                        duration_minutes=duration,
                        avg_value=round(seg_cv, 1),  # 波动系数CV (%)
                        min_value=round(seg_min, 3),
                        max_value=round(seg_max, 3),
                        data_points=len(indices),
                        segment_cop_avg=round(seg_avg, 3),
                        baseline_cop=round(baseline_cop, 3),
                        cop_diff_from_baseline=cop_diff_pct,
                        influence_factors=factors,
                    ))
                
                # 计算所有波动分段的平均 CV 值
                all_cv_values = [s.avg_value for s in volatility_segments if s.avg_value > 0]
                overall_cv = statistics.mean(all_cv_values) if all_cv_values else 0
                
                anomalies.append(AnomalyRecord(
                    anomaly_id=f"ANO-{anomaly_id:03d}",
                    anomaly_type="cop_volatility",
                    parameter="system_cop",
                    parameter_name="系统COP波动",
                    severity="warning",
                    start_time=volatility_segments[0].start_time if volatility_segments else "",
                    end_time=volatility_segments[-1].end_time if volatility_segments else "",
                    duration_minutes=total_vol_duration,
                    occurrence_count=len(volatility_segments),
                    avg_value=round(overall_cv, 1),  # 平均变异系数CV (%)
                    expected_range="CV < 15%",
                    impact_description="COP剧烈波动说明系统运行不稳定，可能存在控制参数频繁调整或负荷突变",
                    time_segments=volatility_segments,
                ))
        
        # 2. 大马拉小车检测（设备开多负载低）
        chiller_run_fields = [
            "Equip_L_CH1_RunStatus", "Equip_L_CH2_RunStatus",
            "Equip_M_CH1_RunStatus", "Equip_M_CH2_RunStatus"
        ]
        load_fields = [
            ("Equip_L_CH1_LoadRate", "Equip_L_CH1_RunStatus"),
            ("Equip_L_CH2_LoadRate", "Equip_L_CH2_RunStatus"),
            ("Equip_M_CH1_LoadRate", "Equip_M_CH1_RunStatus"),
            ("Equip_M_CH2_LoadRate", "Equip_M_CH2_RunStatus"),
        ]
        
        oversize_periods = []
        current_start = None
        current_indices = []
        
        for i, d in enumerate(data):
            running_count = sum(1 for f in chiller_run_fields if d.get(f, 0) == 1)
            avg_load = 0
            load_count = 0
            for load_f, run_f in load_fields:
                if d.get(run_f, 0) == 1 and load_f in d:
                    load_val = d.get(load_f, 0)
                    if load_val and load_val > 0:
                        avg_load += load_val
                        load_count += 1
            
            if load_count > 0:
                avg_load = avg_load / load_count
            
            # 大马拉小车：开机>=2台且平均负载<40%
            is_oversize = running_count >= 2 and avg_load < 40 and avg_load > 0
            
            if is_oversize:
                if current_start is None:
                    current_start = i
                current_indices.append(i)
            else:
                if current_start is not None and len(current_indices) >= 3:
                    oversize_periods.append({"indices": current_indices[:]})
                current_start = None
                current_indices = []
        
        if current_start is not None and len(current_indices) >= 3:
            oversize_periods.append({"indices": current_indices[:]})
        
        if oversize_periods:
            anomaly_id += 1
            oversize_segments = []
            total_os_duration = 0
            
            # 收集所有分段的采集参数
            all_loads = []
            all_cooling_loads = []
            all_running_counts = []
            
            for seg_idx, period in enumerate(oversize_periods, 1):
                indices = period["indices"]
                duration = len(indices) * 5
                total_os_duration += duration
                
                # 计算该时段平均负载率
                loads = []
                for idx in indices:
                    d = data[idx]
                    running_count = sum(1 for f in chiller_run_fields if d.get(f, 0) == 1)
                    all_running_counts.append(running_count)
                    
                    cooling = (d.get("Res_L_CoolingCap1", 0) or 0) + (d.get("Res_M_CoolingCap1", 0) or 0)
                    if cooling: all_cooling_loads.append(cooling)
                    
                    for load_f, run_f in load_fields:
                        if d.get(run_f, 0) == 1 and load_f in d:
                            load_val = d.get(load_f, 0)
                            if load_val and load_val > 0:
                                loads.append(load_val)
                                all_loads.append(load_val)
                
                seg_avg_load = statistics.mean(loads) if loads else 0
                start_ts = data[indices[0]].get("timestamp", "") if indices else ""
                end_ts = data[indices[-1]].get("timestamp", "") if indices else ""
                
                seg_cops = [cop_list[i] for i in indices if i < len(cop_list) and cop_list[i] > 0]
                seg_cop_avg = statistics.mean(seg_cops) if seg_cops else 0
                cop_diff_pct = round((seg_cop_avg - baseline_cop) / baseline_cop * 100, 2) if baseline_cop > 0 else 0
                
                factors = analyze_segment_factors(indices, data, cop_by_timestamp)
                
                oversize_segments.append(AnomalyTimeSegment(
                    segment_id=seg_idx,
                    start_time=start_ts,
                    end_time=end_ts,
                    duration_minutes=duration,
                    avg_value=round(seg_avg_load, 1),  # 平均负载率
                    min_value=round(min(loads) if loads else 0, 1),
                    max_value=round(max(loads) if loads else 0, 1),
                    data_points=len(indices),
                    segment_cop_avg=round(seg_cop_avg, 3),
                    baseline_cop=round(baseline_cop, 3),
                    cop_diff_from_baseline=cop_diff_pct,
                    influence_factors=factors,
                ))
            
            # 构建相关采集参数
            os_related_params = []
            if all_loads:
                os_related_params.append(AnomalyParamValue(
                    param_id="chiller_load_rate", param_name="冷水机组负载率",
                    avg_value=round(statistics.mean(all_loads), 1),
                    min_value=round(min(all_loads), 1), max_value=round(max(all_loads), 1), unit="%"
                ))
            if all_running_counts:
                os_related_params.append(AnomalyParamValue(
                    param_id="running_count", param_name="运行机组数量",
                    avg_value=round(statistics.mean(all_running_counts), 1),
                    min_value=min(all_running_counts), max_value=max(all_running_counts), unit="台"
                ))
            if all_cooling_loads:
                os_related_params.append(AnomalyParamValue(
                    param_id="total_cooling", param_name="总冷负荷",
                    avg_value=round(statistics.mean(all_cooling_loads), 1),
                    min_value=round(min(all_cooling_loads), 1), max_value=round(max(all_cooling_loads), 1), unit="kW"
                ))
            
            # 控制建议：减少开机台数
            os_control_suggestions = [
                ControlActionSuggestion(
                    control_param_id="chiller_count", control_param_name="运行冷水机组台数",
                    current_value=round(statistics.mean(all_running_counts) if all_running_counts else 2, 0),
                    suggested_value=max(1, round(statistics.mean(all_running_counts) - 1 if all_running_counts else 1, 0)),
                    adjustment_direction="下调", adjustment_amount=1, unit="台",
                    reason="减少开机台数，提高单机负载率至60-80%最佳区间"
                )
            ]
            
            anomalies.append(AnomalyRecord(
                anomaly_id=f"ANO-{anomaly_id:03d}",
                anomaly_type="oversize_operation",
                parameter="chiller_load_rate",
                parameter_name="大马拉小车",
                severity="warning",
                start_time=oversize_segments[0].start_time if oversize_segments else "",
                end_time=oversize_segments[-1].end_time if oversize_segments else "",
                duration_minutes=total_os_duration,
                occurrence_count=len(oversize_segments),
                avg_value=round(statistics.mean([s.avg_value for s in oversize_segments]) if oversize_segments else 0, 1),
                expected_range="单机负载率 > 50%",
                impact_description="多台设备低负载运行，能效低下，建议减少开机台数提高单机负载率",
                time_segments=oversize_segments,
                related_params=os_related_params,
                control_suggestions=os_control_suggestions,
            ))
        
        # 3. 小马拉大车检测（设备开少负载过高）
        undersize_periods = []
        current_start = None
        current_indices = []
        
        for i, d in enumerate(data):
            running_count = sum(1 for f in chiller_run_fields if d.get(f, 0) == 1)
            avg_load = 0
            load_count = 0
            for load_f, run_f in load_fields:
                if d.get(run_f, 0) == 1 and load_f in d:
                    load_val = d.get(load_f, 0)
                    if load_val and load_val > 0:
                        avg_load += load_val
                        load_count += 1
            
            if load_count > 0:
                avg_load = avg_load / load_count
            
            # 小马拉大车：开机1台且平均负载>90%
            is_undersize = running_count == 1 and avg_load > 90
            
            if is_undersize:
                if current_start is None:
                    current_start = i
                current_indices.append(i)
            else:
                if current_start is not None and len(current_indices) >= 3:
                    undersize_periods.append({"indices": current_indices[:]})
                current_start = None
                current_indices = []
        
        if current_start is not None and len(current_indices) >= 3:
            undersize_periods.append({"indices": current_indices[:]})
        
        if undersize_periods:
            anomaly_id += 1
            undersize_segments = []
            total_us_duration = 0
            
            # 收集采集参数
            us_all_loads = []
            us_all_cooling = []
            us_running_counts = []
            
            for seg_idx, period in enumerate(undersize_periods, 1):
                indices = period["indices"]
                duration = len(indices) * 5
                total_us_duration += duration
                
                loads = []
                for idx in indices:
                    d = data[idx]
                    running_count = sum(1 for f in chiller_run_fields if d.get(f, 0) == 1)
                    us_running_counts.append(running_count)
                    
                    cooling = (d.get("Res_L_CoolingCap1", 0) or 0) + (d.get("Res_M_CoolingCap1", 0) or 0)
                    if cooling: us_all_cooling.append(cooling)
                    
                    for load_f, run_f in load_fields:
                        if d.get(run_f, 0) == 1 and load_f in d:
                            load_val = d.get(load_f, 0)
                            if load_val and load_val > 0:
                                loads.append(load_val)
                                us_all_loads.append(load_val)
                
                seg_avg_load = statistics.mean(loads) if loads else 0
                start_ts = data[indices[0]].get("timestamp", "") if indices else ""
                end_ts = data[indices[-1]].get("timestamp", "") if indices else ""
                
                seg_cops = [cop_list[i] for i in indices if i < len(cop_list) and cop_list[i] > 0]
                seg_cop_avg = statistics.mean(seg_cops) if seg_cops else 0
                cop_diff_pct = round((seg_cop_avg - baseline_cop) / baseline_cop * 100, 2) if baseline_cop > 0 else 0
                
                factors = analyze_segment_factors(indices, data, cop_by_timestamp)
                
                undersize_segments.append(AnomalyTimeSegment(
                    segment_id=seg_idx,
                    start_time=start_ts,
                    end_time=end_ts,
                    duration_minutes=duration,
                    avg_value=round(seg_avg_load, 1),
                    min_value=round(min(loads) if loads else 0, 1),
                    max_value=round(max(loads) if loads else 0, 1),
                    data_points=len(indices),
                    segment_cop_avg=round(seg_cop_avg, 3),
                    baseline_cop=round(baseline_cop, 3),
                    cop_diff_from_baseline=cop_diff_pct,
                    influence_factors=factors,
                ))
            
            # 相关采集参数
            us_related_params = []
            if us_all_loads:
                us_related_params.append(AnomalyParamValue(
                    param_id="chiller_load_rate", param_name="冷水机组负载率",
                    avg_value=round(statistics.mean(us_all_loads), 1),
                    min_value=round(min(us_all_loads), 1), max_value=round(max(us_all_loads), 1), unit="%"
                ))
            if us_running_counts:
                us_related_params.append(AnomalyParamValue(
                    param_id="running_count", param_name="运行机组数量",
                    avg_value=round(statistics.mean(us_running_counts), 1),
                    min_value=min(us_running_counts), max_value=max(us_running_counts), unit="台"
                ))
            if us_all_cooling:
                us_related_params.append(AnomalyParamValue(
                    param_id="total_cooling", param_name="总冷负荷",
                    avg_value=round(statistics.mean(us_all_cooling), 1),
                    min_value=round(min(us_all_cooling), 1), max_value=round(max(us_all_cooling), 1), unit="kW"
                ))
            
            # 控制建议：增加开机台数
            us_control_suggestions = [
                ControlActionSuggestion(
                    control_param_id="chiller_count", control_param_name="运行冷水机组台数",
                    current_value=round(statistics.mean(us_running_counts) if us_running_counts else 1, 0),
                    suggested_value=round(statistics.mean(us_running_counts) + 1 if us_running_counts else 2, 0),
                    adjustment_direction="上调", adjustment_amount=1, unit="台",
                    reason="增加开机台数，分担负荷，避免单机过载降低效率"
                )
            ]
            
            anomalies.append(AnomalyRecord(
                anomaly_id=f"ANO-{anomaly_id:03d}",
                anomaly_type="undersize_operation",
                parameter="chiller_load_rate",
                parameter_name="小马拉大车",
                severity="critical",
                start_time=undersize_segments[0].start_time if undersize_segments else "",
                end_time=undersize_segments[-1].end_time if undersize_segments else "",
                duration_minutes=total_us_duration,
                occurrence_count=len(undersize_segments),
                avg_value=round(statistics.mean([s.avg_value for s in undersize_segments]) if undersize_segments else 0, 1),
                expected_range="单机负载率 < 90%",
                impact_description="设备过载运行，能效下降且有设备损坏风险，建议增加开机台数",
                time_segments=undersize_segments,
                related_params=us_related_params,
                control_suggestions=us_control_suggestions,
            ))
        
        # 4. 大流量小温差检测（换热效率低，流量过大）
        large_flow_periods = []
        current_start = None
        current_indices = []
        
        for i, d in enumerate(data):
            # 冷却水温差
            cw_temp_diff = d.get("Sys_CW_TempDiff", 0) or 0
            # 冷冻水温差（可以用供回水温度差计算）
            chw_supply = d.get("Sys_CHW_SupplyTemp", 0) or 0
            chw_return = d.get("Sys_CHW_ReturnTemp", 0) or 0
            chw_temp_diff = abs(chw_return - chw_supply) if chw_supply and chw_return else 0
            
            # 大流量小温差：温差<3°C且有负荷（流量大但换热效率低）
            total_cooling = (d.get("Res_L_CoolingCap1", 0) or 0) + (d.get("Res_M_CoolingCap1", 0) or 0)
            is_large_flow_small_diff = (cw_temp_diff > 0 and cw_temp_diff < 3) and total_cooling > 100
            
            if is_large_flow_small_diff:
                if current_start is None:
                    current_start = i
                current_indices.append(i)
            else:
                if current_start is not None and len(current_indices) >= 3:
                    large_flow_periods.append({"indices": current_indices[:]})
                current_start = None
                current_indices = []
        
        if current_start is not None and len(current_indices) >= 3:
            large_flow_periods.append({"indices": current_indices[:]})
        
        if large_flow_periods:
            anomaly_id += 1
            large_flow_segments = []
            total_lf_duration = 0
            
            # 收集所有分段的采集参数
            all_cw_temp_diffs = []
            all_cw_inlet_temps = []
            all_cw_outlet_temps = []
            all_chw_temp_diffs = []
            all_cooling_loads = []
            all_press_diffs = []
            
            for seg_idx, period in enumerate(large_flow_periods, 1):
                indices = period["indices"]
                duration = len(indices) * 5
                total_lf_duration += duration
                
                temp_diffs = []
                for idx in indices:
                    d = data[idx]
                    td = d.get("Sys_CW_TempDiff", 0)
                    if td and td > 0:
                        temp_diffs.append(td)
                        all_cw_temp_diffs.append(td)
                    
                    # 收集其他参数
                    cw_in = d.get("Sys_CW_InletTemp", 0)
                    if cw_in: all_cw_inlet_temps.append(cw_in)
                    cw_out = d.get("Sys_CW_OutletTemp", 0)
                    if cw_out: all_cw_outlet_temps.append(cw_out)
                    
                    cooling = (d.get("Res_L_CoolingCap1", 0) or 0) + (d.get("Res_M_CoolingCap1", 0) or 0)
                    if cooling: all_cooling_loads.append(cooling)
                    
                    press_l = d.get("Ctrl_L_CHP_PressDiffSet", 0)
                    press_m = d.get("Ctrl_M_CHP_PressDiffSet", 0)
                    if press_l: all_press_diffs.append(press_l)
                    if press_m: all_press_diffs.append(press_m)
                
                seg_avg_diff = statistics.mean(temp_diffs) if temp_diffs else 0
                start_ts = data[indices[0]].get("timestamp", "") if indices else ""
                end_ts = data[indices[-1]].get("timestamp", "") if indices else ""
                
                seg_cops = [cop_list[i] for i in indices if i < len(cop_list) and cop_list[i] > 0]
                seg_cop_avg = statistics.mean(seg_cops) if seg_cops else 0
                cop_diff_pct = round((seg_cop_avg - baseline_cop) / baseline_cop * 100, 2) if baseline_cop > 0 else 0
                
                factors = analyze_segment_factors(indices, data, cop_by_timestamp)
                
                large_flow_segments.append(AnomalyTimeSegment(
                    segment_id=seg_idx,
                    start_time=start_ts,
                    end_time=end_ts,
                    duration_minutes=duration,
                    avg_value=round(seg_avg_diff, 2),  # 平均温差
                    min_value=round(min(temp_diffs) if temp_diffs else 0, 2),
                    max_value=round(max(temp_diffs) if temp_diffs else 0, 2),
                    data_points=len(indices),
                    segment_cop_avg=round(seg_cop_avg, 3),
                    baseline_cop=round(baseline_cop, 3),
                    cop_diff_from_baseline=cop_diff_pct,
                    influence_factors=factors,
                ))
            
            # 构建相关采集参数值
            related_params = []
            if all_cw_temp_diffs:
                related_params.append(AnomalyParamValue(
                    param_id="Sys_CW_TempDiff",
                    param_name="冷却水温差",
                    avg_value=round(statistics.mean(all_cw_temp_diffs), 2),
                    min_value=round(min(all_cw_temp_diffs), 2),
                    max_value=round(max(all_cw_temp_diffs), 2),
                    unit="°C"
                ))
            if all_cw_inlet_temps:
                related_params.append(AnomalyParamValue(
                    param_id="Sys_CW_InletTemp",
                    param_name="冷却水进水温度",
                    avg_value=round(statistics.mean(all_cw_inlet_temps), 2),
                    min_value=round(min(all_cw_inlet_temps), 2),
                    max_value=round(max(all_cw_inlet_temps), 2),
                    unit="°C"
                ))
            if all_cooling_loads:
                related_params.append(AnomalyParamValue(
                    param_id="total_cooling_load",
                    param_name="总冷负荷",
                    avg_value=round(statistics.mean(all_cooling_loads), 1),
                    min_value=round(min(all_cooling_loads), 1),
                    max_value=round(max(all_cooling_loads), 1),
                    unit="kW"
                ))
            if all_press_diffs:
                related_params.append(AnomalyParamValue(
                    param_id="CHP_PressDiffSet",
                    param_name="冷冻水泵压差设定值",
                    avg_value=round(statistics.mean(all_press_diffs), 2),
                    min_value=round(min(all_press_diffs), 2),
                    max_value=round(max(all_press_diffs), 2),
                    unit="bar"
                ))
            
            # 构建控制动作建议
            control_suggestions = []
            
            # 压差设定建议：大流量小温差通常需要降低压差（减小流量）
            if all_press_diffs:
                current_press = statistics.mean(all_press_diffs)
                suggested_press = max(0.4, current_press * 0.8)  # 建议降低20%
                control_suggestions.append(ControlActionSuggestion(
                    control_param_id="Ctrl_L_CHP_PressDiffSet",
                    control_param_name="低温冷冻水泵压差设定值",
                    current_value=round(current_press, 2),
                    suggested_value=round(suggested_press, 2),
                    adjustment_direction="下调",
                    adjustment_amount=round(current_press - suggested_press, 2),
                    unit="bar",
                    reason="降低压差以减小流量，提高温差，改善换热效率"
                ))
                control_suggestions.append(ControlActionSuggestion(
                    control_param_id="Ctrl_M_CHP_PressDiffSet",
                    control_param_name="中温冷冻水泵压差设定值",
                    current_value=round(current_press, 2),
                    suggested_value=round(suggested_press, 2),
                    adjustment_direction="下调",
                    adjustment_amount=round(current_press - suggested_press, 2),
                    unit="bar",
                    reason="降低压差以减小流量，提高温差，改善换热效率"
                ))
            
            # 冷却水温差设定建议
            if all_cw_temp_diffs:
                current_cw_diff = statistics.mean(all_cw_temp_diffs)
                suggested_cw_diff = 4.5  # 建议温差4-5°C
                control_suggestions.append(ControlActionSuggestion(
                    control_param_id="Ctrl_CW_DeltaTSet",
                    control_param_name="冷却水温差设定值",
                    current_value=round(current_cw_diff, 2),
                    suggested_value=suggested_cw_diff,
                    adjustment_direction="上调",
                    adjustment_amount=round(suggested_cw_diff - current_cw_diff, 2),
                    unit="°C",
                    reason="提高温差设定值，减小冷却水流量，降低水泵能耗"
                ))
            
            anomalies.append(AnomalyRecord(
                anomaly_id=f"ANO-{anomaly_id:03d}",
                anomaly_type="large_flow_small_diff",
                parameter="temp_diff",
                parameter_name="大流量小温差",
                severity="warning",
                start_time=large_flow_segments[0].start_time if large_flow_segments else "",
                end_time=large_flow_segments[-1].end_time if large_flow_segments else "",
                duration_minutes=total_lf_duration,
                occurrence_count=len(large_flow_segments),
                avg_value=round(statistics.mean([s.avg_value for s in large_flow_segments]) if large_flow_segments else 0, 2),
                expected_range="温差 > 3°C",
                impact_description="温差过小说明流量过大，水泵输配能耗增加，应降低压差设定减小流量",
                time_segments=large_flow_segments,
                related_params=related_params,
                control_suggestions=control_suggestions,
            ))
        
        # 汇总统计
        anomaly_summary = {
            "total_count": len(anomalies),
            "critical_count": sum(1 for a in anomalies if a.severity == "critical"),
            "warning_count": sum(1 for a in anomalies if a.severity == "warning"),
            "total_duration_minutes": sum(a.duration_minutes for a in anomalies),
            "by_type": {},
        }
        
        for a in anomalies:
            if a.anomaly_type not in anomaly_summary["by_type"]:
                anomaly_summary["by_type"][a.anomaly_type] = {"count": 0, "duration": 0}
            anomaly_summary["by_type"][a.anomaly_type]["count"] += 1
            anomaly_summary["by_type"][a.anomaly_type]["duration"] += a.duration_minutes
        
        return anomalies, anomaly_summary
    
    def _analyze_control_parameters(
        self, data: List[Dict[str, Any]], cop_results: List[Dict[str, Any]], topology_service
    ) -> List[ControlParameterAnalysis]:
        """分析控制参数与COP的关系 - 基于实际数据推理最佳设定值"""
        analyses = []
        
        # 关键控制参数 (param_id, param_name, unit)
        control_params = [
            ("Ctrl_L_CHP_PressDiffSet", "低温冷冻水泵压差设定值", "bar"),
            ("Ctrl_M_CHP_PressDiffSet", "中温冷冻水泵压差设定值", "bar"),
            ("Ctrl_CH1_OutletTempSet", "冷水机组#1出水温度设定值", "°C"),
            ("Ctrl_CH2_OutletTempSet", "冷水机组#2出水温度设定值", "°C"),
            ("Ctrl_CH3_OutletTempSet", "冷水机组#3出水温度设定值", "°C"),
            ("Ctrl_CH4_OutletTempSet", "冷水机组#4出水温度设定值", "°C"),
            ("Ctrl_CW_ReturnTempSet", "冷却水回水温度设定值", "°C"),
            ("Ctrl_CW_DeltaTSet", "冷却水温差设定值", "°C"),
        ]
        
        # 构建COP列表和时间戳
        cop_list = []
        cop_timestamps = []
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    cop = r.get("system_cop", 0)
                    ts = r.get("timestamp", "")
                else:
                    cop = getattr(r, "system_cop", 0)
                    ts = getattr(r, "timestamp", "")
                cop_list.append(cop if cop else 0)
                cop_timestamps.append(ts)
        
        # 计算COP基准
        valid_cops = [c for c in cop_list if c > 0]
        avg_cop = statistics.mean(valid_cops) if valid_cops else 3.0
        cop_threshold = avg_cop * 0.7  # COP过低阈值
        
        for param_id, param_name, unit in control_params:
            # 收集参数值与对应索引
            param_values = []
            param_indices = []
            for i, d in enumerate(data):
                if param_id in d and d.get(param_id) is not None:
                    param_values.append(d[param_id])
                    param_indices.append(i)
            
            if not param_values:
                continue
            
            current_avg = statistics.mean(param_values)
            current_min = min(param_values)
            current_max = max(param_values)
            
            # 基于实际数据分析：找到COP高时对应的参数范围
            high_cop_values = []
            low_cop_values = []
            
            for i, idx in enumerate(param_indices):
                if idx < len(cop_list):
                    cop = cop_list[idx]
                    val = param_values[i]
                    if cop >= avg_cop * 1.05:  # COP较高时
                        high_cop_values.append(val)
                    elif cop < cop_threshold:  # COP过低时
                        low_cop_values.append(val)
            
            # 推理最佳设定范围（基于高COP时的参数分布）
            if high_cop_values:
                rec_low = round(min(high_cop_values), 2)
                rec_high = round(max(high_cop_values), 2)
                rec_avg = round(statistics.mean(high_cop_values), 2)
            else:
                # 无高COP数据，使用整体平均值附近
                rec_low = round(current_avg * 0.95, 2)
                rec_high = round(current_avg * 1.05, 2)
                rec_avg = round(current_avg, 2)
            
            # 计算与COP的相关性
            correlation = 0
            correlation_direction = "无显著相关"
            
            if len(param_values) == len(cop_list) and len(param_values) > 5:
                try:
                    aligned_values = [data[i].get(param_id, 0) for i in range(len(cop_list)) if param_id in data[i]]
                    if len(aligned_values) == len(cop_list):
                        n = len(aligned_values)
                        mean_x = sum(aligned_values) / n
                        mean_y = sum(cop_list) / n
                        
                        numerator = sum((aligned_values[i] - mean_x) * (cop_list[i] - mean_y) for i in range(n))
                        denom_x = sum((x - mean_x) ** 2 for x in aligned_values) ** 0.5
                        denom_y = sum((y - mean_y) ** 2 for y in cop_list) ** 0.5
                        
                        if denom_x > 0 and denom_y > 0:
                            correlation = numerator / (denom_x * denom_y)
                            if correlation > 0.3:
                                correlation_direction = "正相关(值越高COP越高)"
                            elif correlation < -0.3:
                                correlation_direction = "负相关(值越高COP越低)"
                except:
                    pass
            
            # 生成调整建议（基于实际数据推理）- 明确向上/向下方向
            adjustment = ""
            expected_impact = 0
            adjustment_direction = ""  # "up" / "down" / "none"
            target_value = current_avg
            
            # 计算高COP和低COP区间的COP平均值
            high_cop_cop_values = []
            low_cop_cop_values = []
            for i, idx in enumerate(param_indices):
                if idx < len(cop_list):
                    cop = cop_list[idx]
                    if cop >= avg_cop * 1.05:
                        high_cop_cop_values.append(cop)
                    elif cop < cop_threshold:
                        low_cop_cop_values.append(cop)
            
            avg_high_cop = statistics.mean(high_cop_cop_values) if high_cop_cop_values else avg_cop
            avg_low_cop = statistics.mean(low_cop_cop_values) if low_cop_cop_values else avg_cop * 0.7
            cop_diff = avg_high_cop - avg_low_cop
            
            if low_cop_values and high_cop_values:
                low_cop_avg = statistics.mean(low_cop_values)
                high_cop_avg = statistics.mean(high_cop_values)
                param_diff = abs(high_cop_avg - low_cop_avg)
                
                if param_diff > 0.01:
                    # 计算预期COP影响：基于参数调整幅度和COP差异的比例
                    adjustment_amount = abs(rec_avg - current_avg)
                    if param_diff > 0:
                        # 预期影响 = (调整量/参数差异) * COP差异
                        expected_impact = min(0.2, (adjustment_amount / param_diff) * cop_diff / avg_cop) if avg_cop > 0 else 0.05
                    
                    if high_cop_avg > low_cop_avg:
                        # 高COP时参数值更高 -> 建议向上调整
                        adjustment_direction = "up"
                        target_value = rec_avg
                        delta = rec_avg - current_avg
                        if delta > 0:
                            adjustment = f"建议向上调整 +{delta:.2f}{unit}，从当前{current_avg:.2f}提高至{rec_avg:.2f}{unit}"
                        else:
                            adjustment = f"当前值{current_avg:.2f}已接近最佳，维持即可"
                            expected_impact = 0.01
                    else:
                        # 高COP时参数值更低 -> 建议向下调整
                        adjustment_direction = "down"
                        target_value = rec_avg
                        delta = current_avg - rec_avg
                        if delta > 0:
                            adjustment = f"建议向下调整 -{delta:.2f}{unit}，从当前{current_avg:.2f}降低至{rec_avg:.2f}{unit}"
                        else:
                            adjustment = f"当前值{current_avg:.2f}已接近最佳，维持即可"
                            expected_impact = 0.01
                else:
                    adjustment = f"该参数对COP影响较小(差异仅{param_diff:.3f})，当前{current_avg:.2f}{unit}可维持"
                    expected_impact = 0.01
            elif high_cop_values:
                # 只有高COP数据
                high_cop_avg = statistics.mean(high_cop_values)
                if abs(high_cop_avg - current_avg) > 0.01:
                    if high_cop_avg > current_avg:
                        adjustment = f"高COP时平均{high_cop_avg:.2f}{unit}，建议向上调整 +{(high_cop_avg - current_avg):.2f}{unit}"
                        adjustment_direction = "up"
                    else:
                        adjustment = f"高COP时平均{high_cop_avg:.2f}{unit}，建议向下调整 -{(current_avg - high_cop_avg):.2f}{unit}"
                        adjustment_direction = "down"
                    expected_impact = 0.03
                else:
                    adjustment = f"当前设定{current_avg:.2f}{unit}与高COP时一致，维持即可"
                    expected_impact = 0.01
            elif low_cop_values:
                # 只有低COP数据，说明当前设定可能有问题
                low_cop_avg = statistics.mean(low_cop_values)
                adjustment = f"数据中COP普遍偏低，参数平均{low_cop_avg:.2f}{unit}，建议优化调整"
                expected_impact = 0.05
            else:
                adjustment = f"当前设定{current_avg:.2f}{unit}，暂无足够数据推理"
                expected_impact = 0
            
            # 确保预期影响有值且合理
            expected_impact = max(0.01, min(0.25, expected_impact)) if (low_cop_values or high_cop_values) else 0
            
            analyses.append(ControlParameterAnalysis(
                parameter_id=param_id,
                parameter_name=param_name,
                current_avg=round(current_avg, 2),
                current_range=f"{current_min:.2f} - {current_max:.2f}",
                recommended_value=rec_avg,
                recommended_range=f"{rec_low} - {rec_high}",
                cop_correlation=round(correlation, 3),
                correlation_direction=correlation_direction,
                adjustment_suggestion=adjustment,
                expected_cop_impact=round(expected_impact, 2),
            ))
        
        return analyses
    
    def _build_time_series_data(
        self, data: List[Dict[str, Any]], cop_results: List[Dict[str, Any]], topology_service
    ) -> Dict[str, Any]:
        """构建时序数据用于图表，包含COP过低场景分段分析"""
        time_series = {}
        
        # COP时序
        cop_data = []
        cop_values = []
        cop_timestamps = []
        
        if cop_results:
            for r in cop_results:
                if isinstance(r, dict):
                    cop = r.get("system_cop", 0)
                    ts = r.get("timestamp", "")
                else:
                    cop = getattr(r, "system_cop", 0)
                    ts = getattr(r, "timestamp", "")
                if cop and cop > 0:
                    cop_values.append(cop)
                    cop_timestamps.append(ts)
                    cop_data.append({"timestamp": ts, "value": round(cop, 3), "is_anomaly": False})
        
        if cop_values:
            avg_cop = statistics.mean(cop_values)
            threshold = avg_cop * 0.7
            for item in cop_data:
                if item["value"] < threshold:
                    item["is_anomaly"] = True
            
            time_series["cop"] = {
                "data": cop_data,
                "baseline": round(avg_cop, 3),
                "lower_limit": round(threshold, 3),
            }
        
        # 关键控制参数时序（用于叠加显示）
        key_params = [
            ("Ctrl_L_CHP_PressDiffSet", "低温压差设定", "bar"),
            ("Ctrl_M_CHP_PressDiffSet", "中温压差设定", "bar"),
            ("Ctrl_CH1_OutletTempSet", "1#主机出水温度设定", "°C"),
            ("Ctrl_CH2_OutletTempSet", "2#主机出水温度设定", "°C"),
            ("Sys_CW_InletTemp", "冷却水出水温度", "°C"),
            ("Sys_CW_TempDiff", "冷却水温差", "°C"),
        ]
        
        for param_id, name, unit in key_params:
            param_data = []
            for d in data:
                if param_id in d and d.get(param_id) is not None:
                    ts = d.get("timestamp") or d.get("_receive_time") or ""
                    val = d[param_id]
                    param_data.append({
                        "timestamp": ts,
                        "value": round(val, 2) if isinstance(val, float) else val,
                    })
            
            if param_data:
                time_series[param_id] = {
                    "name": name,
                    "unit": unit,
                    "data": param_data,
                }
        
        # === COP过低场景分段分析 ===
        low_cop_segments = []
        if cop_values and len(cop_values) > 5:
            avg_cop = statistics.mean(cop_values)
            threshold = avg_cop * 0.7
            
            # 识别COP过低区间
            segment_start = None
            segment_indices = []
            
            for i, cop in enumerate(cop_values):
                if cop < threshold:
                    if segment_start is None:
                        segment_start = i
                    segment_indices.append(i)
                else:
                    if segment_start is not None and len(segment_indices) >= 2:
                        # 分析这段COP过低的原因
                        segment = self._analyze_low_cop_segment(
                            data, cop_values, cop_timestamps, segment_indices, key_params
                        )
                        if segment:
                            low_cop_segments.append(segment)
                    segment_start = None
                    segment_indices = []
            
            # 处理最后一个区间
            if segment_start is not None and len(segment_indices) >= 2:
                segment = self._analyze_low_cop_segment(
                    data, cop_values, cop_timestamps, segment_indices, key_params
                )
                if segment:
                    low_cop_segments.append(segment)
        
        time_series["low_cop_segments"] = low_cop_segments
        
        # === 分组对比数据 ===
        # 1. 日夜COP对比
        day_cop_data = []
        night_cop_data = []
        for i, d in enumerate(cop_data):
            ts = d.get("timestamp", "")
            if ts:
                try:
                    hour = int(ts[11:13]) if len(ts) >= 13 else 12
                    if 6 <= hour < 18:
                        day_cop_data.append(d)
                    else:
                        night_cop_data.append(d)
                except:
                    day_cop_data.append(d)
        
        day_avg = statistics.mean([d["value"] for d in day_cop_data]) if day_cop_data else 0
        night_avg = statistics.mean([d["value"] for d in night_cop_data]) if night_cop_data else 0
        
        time_series["day_night_comparison"] = {
            "day": {"data": day_cop_data, "avg": round(day_avg, 3), "count": len(day_cop_data)},
            "night": {"data": night_cop_data, "avg": round(night_avg, 3), "count": len(night_cop_data)},
        }
        
        # 2. 拓扑结构COP对比
        topology_groups = {}
        for i, d in enumerate(data):
            topo = d.get("Sys_Topology", "未知")
            if i < len(cop_values) and cop_values[i] > 0:
                ts = d.get("timestamp") or d.get("_receive_time") or ""
                if topo not in topology_groups:
                    topology_groups[topo] = []
                topology_groups[topo].append({
                    "timestamp": ts,
                    "value": round(cop_values[i], 3)
                })
        
        topology_comparison = {}
        for topo, points in topology_groups.items():
            if points:
                avg_cop = statistics.mean([p["value"] for p in points])
                topology_comparison[str(topo)] = {
                    "data": points,
                    "avg": round(avg_cop, 3),
                    "count": len(points)
                }
        time_series["topology_comparison"] = topology_comparison
        
        # 3. 控制模式COP对比
        ctrl_mode_groups = {"AI控制(1)": [], "非AI控制(0)": []}
        for i, d in enumerate(data):
            ctrl_mode = d.get("Sys_CtrlMode", 0)
            if i < len(cop_values) and cop_values[i] > 0:
                ts = d.get("timestamp") or d.get("_receive_time") or ""
                key = "AI控制(1)" if ctrl_mode == 1 else "非AI控制(0)"
                ctrl_mode_groups[key].append({
                    "timestamp": ts,
                    "value": round(cop_values[i], 3)
                })
        
        ctrl_mode_comparison = {}
        for mode, points in ctrl_mode_groups.items():
            if points:
                avg_cop = statistics.mean([p["value"] for p in points])
                ctrl_mode_comparison[mode] = {
                    "data": points,
                    "avg": round(avg_cop, 3),
                    "count": len(points)
                }
        time_series["ctrl_mode_comparison"] = ctrl_mode_comparison
        
        return time_series
    
    def _analyze_low_cop_segment(
        self,
        data: List[Dict[str, Any]],
        cop_values: List[float],
        cop_timestamps: List[str],
        indices: List[int],
        key_params: List[tuple],
    ) -> Dict[str, Any]:
        """分析单个COP过低区间的原因"""
        if not indices:
            return None
        
        start_idx = indices[0]
        end_idx = indices[-1]
        
        # 区间COP数据
        segment_cops = [cop_values[i] for i in indices]
        avg_cop = statistics.mean(segment_cops)
        min_cop = min(segment_cops)
        
        # 时间范围
        start_time = cop_timestamps[start_idx] if start_idx < len(cop_timestamps) else ""
        end_time = cop_timestamps[end_idx] if end_idx < len(cop_timestamps) else ""
        duration_minutes = len(indices) * 5  # 假设5分钟间隔
        
        # 分析各控制参数在此区间的表现
        param_analysis = []
        potential_causes = []
        
        # 获取正常COP时的参数平均值作为对比
        normal_indices = [i for i in range(len(cop_values)) if i not in indices and cop_values[i] >= statistics.mean(cop_values)]
        
        for param_id, name, unit in key_params:
            # 异常区间参数值
            segment_values = []
            for idx in indices:
                if idx < len(data) and param_id in data[idx]:
                    segment_values.append(data[idx][param_id])
            
            # 正常区间参数值
            normal_values = []
            for idx in normal_indices:
                if idx < len(data) and param_id in data[idx]:
                    normal_values.append(data[idx][param_id])
            
            if segment_values:
                seg_avg = statistics.mean(segment_values)
                seg_min = min(segment_values)
                seg_max = max(segment_values)
                
                normal_avg = statistics.mean(normal_values) if normal_values else seg_avg
                deviation = seg_avg - normal_avg
                deviation_pct = (deviation / normal_avg * 100) if normal_avg != 0 else 0
                
                param_info = {
                    "param_id": param_id,
                    "name": name,
                    "unit": unit,
                    "segment_avg": round(seg_avg, 2),
                    "segment_range": f"{seg_min:.2f} - {seg_max:.2f}",
                    "normal_avg": round(normal_avg, 2),
                    "deviation": round(deviation, 2),
                    "deviation_pct": round(deviation_pct, 1),
                    "data": [{"timestamp": cop_timestamps[i] if i < len(cop_timestamps) else "", 
                              "value": data[i].get(param_id, 0)} for i in indices if i < len(data)]
                }
                param_analysis.append(param_info)
                
                # 判断是否为潜在原因
                if abs(deviation_pct) > 10:
                    direction = "偏高" if deviation > 0 else "偏低"
                    potential_causes.append({
                        "param": name,
                        "description": f"{name}{direction}{abs(deviation_pct):.1f}%（{seg_avg:.2f} vs 正常{normal_avg:.2f} {unit}）",
                        "suggestion": f"将{name}调整至{normal_avg:.2f}{unit}附近",
                    })
        
        # 判断主要原因
        primary_cause = "未识别明确原因"
        if potential_causes:
            primary_cause = potential_causes[0]["description"]
        
        return {
            "segment_id": f"SEG-{start_idx:03d}",
            "start_time": start_time,
            "end_time": end_time,
            "duration_minutes": duration_minutes,
            "avg_cop": round(avg_cop, 3),
            "min_cop": round(min_cop, 3),
            "cop_data": [{"timestamp": cop_timestamps[i] if i < len(cop_timestamps) else "", 
                          "value": round(cop_values[i], 3)} for i in indices],
            "primary_cause": primary_cause,
            "potential_causes": potential_causes[:3],  # 最多3个原因
            "param_analysis": param_analysis,
        }
    
    def _calculate_optimization_potential_advanced(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[Dict[str, Any]],
        baseline_cop: float,
        best_cop: float,
        worst_cop: float,
        control_analysis: List[ControlParameterAnalysis],
        anomalies: List[AnomalyRecord],
        equipment_performance: List[EquipmentPerformance],
    ) -> Dict[str, Any]:
        """
        高级优化潜力计算 - 多维度推理
        
        三大推理维度：
        1. 控制参数优化潜力累加
        2. 同工况AI vs 非AI对比的实际提升
        3. 不良现象修复后的预期改善
        """
        optimization_details = []
        
        # ========== 维度1：控制参数优化潜力累加 ==========
        control_param_improvement = 0
        control_param_details = []
        
        for ctrl in control_analysis:
            if ctrl.expected_cop_impact > 0.01:
                # 累加各参数的优化潜力（考虑叠加效应，不能简单相加）
                # 使用递减系数：第一个100%，第二个70%，第三个50%...
                impact = ctrl.expected_cop_impact
                control_param_details.append({
                    "parameter": ctrl.parameter_name,
                    "current_value": f"{ctrl.current_avg}",
                    "recommended_value": f"{ctrl.recommended_range}",
                    "adjustment": ctrl.adjustment_suggestion,
                    "cop_impact_percent": round(impact * 100, 2),
                })
        
        # 排序并计算累加效果（递减系数）
        control_param_details.sort(key=lambda x: x["cop_impact_percent"], reverse=True)
        diminishing_factors = [1.0, 0.7, 0.5, 0.35, 0.25]
        
        for i, detail in enumerate(control_param_details[:5]):
            factor = diminishing_factors[i] if i < len(diminishing_factors) else 0.2
            control_param_improvement += detail["cop_impact_percent"] * factor / 100
            detail["effective_contribution"] = round(detail["cop_impact_percent"] * factor, 2)
        
        if control_param_details:
            optimization_details.append({
                "category": "控制参数优化",
                "icon": "⚙️",
                "total_improvement_percent": round(control_param_improvement * 100, 2),
                "description": f"通过优化{len(control_param_details)}项控制参数设定值",
                "details": control_param_details[:5],
                "inference_method": "基于高COP时段的参数分布推理最佳设定值",
            })
        
        # ========== 维度2：不良现象修复潜力 ==========
        anomaly_improvement = 0
        anomaly_details = []
        
        # 统计不良现象的影响
        total_anomaly_duration = sum(a.duration_minutes for a in anomalies)
        total_data_duration = len(data) * 5  # 假设5分钟间隔
        anomaly_ratio = total_anomaly_duration / total_data_duration if total_data_duration > 0 else 0
        
        # 按类型分析
        anomaly_by_type = {}
        for a in anomalies:
            if a.anomaly_type not in anomaly_by_type:
                anomaly_by_type[a.anomaly_type] = {
                    "count": 0,
                    "duration": 0,
                    "avg_severity": 0,
                }
            anomaly_by_type[a.anomaly_type]["count"] += 1
            anomaly_by_type[a.anomaly_type]["duration"] += a.duration_minutes
        
        type_names = {
            "low_cop": ("COP过低", 0.08),  # 修复后预期提升8%
            "pressure_abnormal": ("压力异常", 0.03),
            "temp_abnormal": ("温度异常", 0.04),
            "high_energy": ("能耗过高", 0.05),
        }
        
        for atype, stats in anomaly_by_type.items():
            name, base_impact = type_names.get(atype, (atype, 0.02))
            # 根据异常持续时间占比调整影响
            duration_ratio = stats["duration"] / total_data_duration if total_data_duration > 0 else 0
            actual_impact = base_impact * min(duration_ratio * 5, 1)  # 最多取基础影响的100%
            
            anomaly_improvement += actual_impact
            anomaly_details.append({
                "anomaly_type": name,
                "occurrence_count": stats["count"],
                "total_duration_minutes": stats["duration"],
                "duration_ratio": f"{round(duration_ratio * 100, 1)}%",
                "fix_impact_percent": round(actual_impact * 100, 2),
            })
        
        if anomaly_details:
            optimization_details.append({
                "category": "不良现象修复",
                "icon": "⚠️",
                "total_improvement_percent": round(anomaly_improvement * 100, 2),
                "description": f"修复{len(anomalies)}项不良现象，累计{round(total_anomaly_duration)}分钟",
                "details": anomaly_details,
                "inference_method": "基于异常持续时间占比和类型严重度推理",
            })
        
        # ========== 汇总计算 ==========
        # 各维度的总提升（考虑叠加递减效应）
        # 注：设备负载率优化需要调整启停策略，不是控制参数能直接实现的，故不计入
        # 注：AI控制策略对比已移除（当前数据显示AI控制效果不明显）
        improvements = [
            control_param_improvement,
            anomaly_improvement,
        ]
        improvements.sort(reverse=True)
        
        # 叠加效应：第一个100%，后续依次×0.7
        total_improvement = 0
        diminishing = [1.0, 0.7]
        for i, imp in enumerate(improvements):
            factor = diminishing[i] if i < len(diminishing) else 0.3
            total_improvement += imp * factor
        
        # 上限约束：不超过(best_cop - baseline_cop) / baseline_cop
        max_possible = (best_cop - baseline_cop) / baseline_cop if baseline_cop > 0 else 0.2
        total_improvement = min(total_improvement, max_possible * 0.95)  # 保守估计
        
        predicted_cop = baseline_cop * (1 + total_improvement)
        energy_saving_percent = total_improvement * 100 * 0.85  # COP提升到能耗节省的转换系数
        
        # 添加汇总信息
        dimension_details = [
            {"dimension": "控制参数优化", "contribution": round(control_param_improvement * 100, 2)},
            {"dimension": "不良现象修复", "contribution": round(anomaly_improvement * 100, 2)},
        ]
        # 过滤掉贡献为0的维度
        dimension_details = [d for d in dimension_details if d["contribution"] > 0]
        
        summary = {
            "category": "综合评估",
            "icon": "📊",
            "total_improvement_percent": round(total_improvement * 100, 2),
            "description": "综合可控维度的优化潜力（考虑叠加递减效应）",
            "details": dimension_details,
            "inference_method": "多维度叠加递减模型",
            "baseline_cop": round(baseline_cop, 3),
            "predicted_cop": round(predicted_cop, 3),
            "max_possible_cop": round(best_cop, 3),
        }
        optimization_details.insert(0, summary)
        
        return {
            "predicted_cop": predicted_cop,
            "cop_improvement_percent": round(total_improvement * 100, 2),
            "energy_saving_percent": round(energy_saving_percent, 2),
            "optimization_details": optimization_details,
        }
    
    def _generate_optimization_potential(
        self,
        data: List[Dict[str, Any]],
        control_analysis: List[ControlParameterAnalysis],
        anomalies: List[AnomalyRecord],
        equipment_performance: List[EquipmentPerformance],
    ) -> List[Dict[str, Any]]:
        """基于实际数据生成优化潜力明细"""
        potentials = []
        
        # 基于控制参数分析
        for ctrl in control_analysis:
            if ctrl.expected_cop_impact > 0.05:
                potentials.append({
                    "item": ctrl.parameter_name,
                    "current": f"当前平均 {ctrl.current_avg}",
                    "potential": ctrl.adjustment_suggestion,
                    "saving_percent": round(ctrl.expected_cop_impact * 100, 1),
                    "priority": 1 if ctrl.expected_cop_impact > 0.1 else 2,
                })
        
        # 基于设备性能分析
        for equip in equipment_performance:
            if equip.load_rating == "偏低" and equip.running_rate > 30:
                potentials.append({
                    "item": f"{equip.equipment_name}负载优化",
                    "current": f"平均负载率 {equip.avg_load_rate:.0f}%",
                    "potential": f"提升负载率至{equip.optimal_load_range}，或减少设备开启台数",
                    "saving_percent": 5,
                    "priority": 2,
                })
            elif equip.load_rating == "过高":
                potentials.append({
                    "item": f"{equip.equipment_name}过载预警",
                    "current": f"平均负载率 {equip.avg_load_rate:.0f}%",
                    "potential": "增加设备投入或检查制冷需求",
                    "saving_percent": 3,
                    "priority": 1,
                })
        
        # 基于异常统计
        anomaly_types = {}
        for a in anomalies:
            if a.anomaly_type not in anomaly_types:
                anomaly_types[a.anomaly_type] = {"count": 0, "duration": 0}
            anomaly_types[a.anomaly_type]["count"] += 1
            anomaly_types[a.anomaly_type]["duration"] += a.duration_minutes
        
        if anomaly_types.get("low_cop", {}).get("duration", 0) > 60:
            potentials.append({
                "item": "COP低效运行优化",
                "current": f"低COP运行累计 {anomaly_types['low_cop']['duration']:.0f} 分钟",
                "potential": "优化控制策略，避免低效运行工况",
                "saving_percent": 8,
                "priority": 1,
            })
        
        if anomaly_types.get("temp_abnormal", {}).get("count", 0) > 5:
            potentials.append({
                "item": "温度控制优化",
                "current": f"温度异常发生 {anomaly_types['temp_abnormal']['count']} 次",
                "potential": "优化温度设定值和控制响应",
                "saving_percent": 4,
                "priority": 2,
            })
        
        # 按优先级和节能潜力排序
        potentials.sort(key=lambda x: (-x.get("priority", 3), -x.get("saving_percent", 0)))
        
        return potentials[:8]  # 最多返回8项
    
    async def analyze_operation(
        self,
        data: List[Dict[str, Any]],
        cop_results: List[Dict[str, Any]] = None,
    ) -> OperationAnalysis:
        """
        过程运维分析 - 实时运行状态分析
        """
        analysis_id = generate_id("oper")
        
        # 分析周期
        timestamps = [row.get("timestamp") for row in data if row.get("timestamp")]
        analysis_period = {}
        if timestamps:
            analysis_period = {
                "start": str(min(timestamps)),
                "end": str(max(timestamps)),
            }
        
        # 运行时长
        running_hours = len(data) * 5 / 60  # 假设5分钟间隔
        
        # 设备运行状态统计
        equipment_status = {
            "chillers": self._analyze_equipment_status(data, ["Equip_L_CH1_RunStatus", "Equip_L_CH2_RunStatus", "Equip_M_CH3_RunStatus", "Equip_M_CH4_RunStatus"]),
            "pumps": self._analyze_equipment_status(data, ["Equip_L_CHP1_RunStatus", "Equip_L_CHP2_RunStatus", "Equip_M_CHP3_RunStatus", "Equip_M_CHP4_RunStatus"]),
            "towers": self._analyze_equipment_status(data, ["Equip_CT1_RunStatus", "Equip_CT2_RunStatus", "Equip_CT3_RunStatus", "Equip_CT4_RunStatus"]),
        }
        
        # 当前COP和趋势
        cop_stats = self._calculate_cop_stats(cop_results or data)
        current_cop = cop_stats.get("mean", 0)
        
        # 分析COP趋势 (最近数据vs之前数据)
        cop_trend = "stable"
        if cop_results and len(cop_results) > 20:
            recent_cops = [r.get("system_cop") if isinstance(r, dict) else r.system_cop for r in cop_results[-10:]]
            earlier_cops = [r.get("system_cop") if isinstance(r, dict) else r.system_cop for r in cop_results[-20:-10]]
            recent_avg = sum(c for c in recent_cops if c) / max(len([c for c in recent_cops if c]), 1)
            earlier_avg = sum(c for c in earlier_cops if c) / max(len([c for c in earlier_cops if c]), 1)
            if recent_avg > earlier_avg * 1.05:
                cop_trend = "up"
            elif recent_avg < earlier_avg * 0.95:
                cop_trend = "down"
        
        # 异常检测
        anomalies = self._detect_anomalies(data, cop_results)
        
        # 运维建议
        maintenance_suggestions = []
        if current_cop < 3.5:
            maintenance_suggestions.append("COP偏低，建议检查冷机运行状态和冷凝器清洁度")
        if cop_trend == "down":
            maintenance_suggestions.append("COP呈下降趋势，建议检查是否有设备故障或负荷变化")
        if anomalies:
            maintenance_suggestions.append(f"检测到{len(anomalies)}个异常，请及时处理")
        if not maintenance_suggestions:
            maintenance_suggestions.append("系统运行正常，继续保持定期巡检")
        
        return OperationAnalysis(
            analysis_id=analysis_id,
            analysis_period=analysis_period,
            running_hours=round(running_hours, 2),
            equipment_status=equipment_status,
            current_cop=round(current_cop, 3),
            cop_trend=cop_trend,
            anomalies=anomalies,
            maintenance_suggestions=maintenance_suggestions,
        )
    
    def _analyze_equipment_status(self, data: List[Dict], status_fields: List[str]) -> Dict[str, Any]:
        """分析设备运行状态"""
        result = {}
        for field in status_fields:
            running_count = sum(1 for row in data if row.get(field) == 1 or row.get(field) == "1")
            total = len([row for row in data if row.get(field) is not None])
            result[field] = {
                "running_percent": round(running_count / max(total, 1) * 100, 1),
                "running_records": running_count,
            }
        return result
    
    def _detect_anomalies(self, data: List[Dict], cop_results: List[Dict] = None) -> List[Dict[str, Any]]:
        """检测异常"""
        anomalies = []
        
        # COP异常
        if cop_results:
            for i, r in enumerate(cop_results):
                cop = r.get("system_cop") if isinstance(r, dict) else r.system_cop
                ts = r.get("timestamp") if isinstance(r, dict) else r.timestamp
                if cop and cop < 2.0:
                    anomalies.append({
                        "type": "low_cop",
                        "timestamp": ts,
                        "value": cop,
                        "description": f"COP异常低: {cop:.2f}"
                    })
                if cop and cop > 8.0:
                    anomalies.append({
                        "type": "high_cop",
                        "timestamp": ts,
                        "value": cop,
                        "description": f"COP异常高(可能数据错误): {cop:.2f}"
                    })
        
        # 温度异常
        for row in data[-50:]:  # 只检查最近数据
            supply_temp = row.get("Sys_L_CHWS_Temp1") or row.get("Sys_M_CHWS_Temp1")
            if supply_temp and isinstance(supply_temp, (int, float)) and supply_temp > 12:
                anomalies.append({
                    "type": "high_supply_temp",
                    "timestamp": row.get("timestamp"),
                    "value": supply_temp,
                    "description": f"供水温度过高: {supply_temp:.1f}°C"
                })
        
        return anomalies[:20]  # 限制返回数量


# 单例
efficiency_diagnosis_service = EfficiencyDiagnosisService()
