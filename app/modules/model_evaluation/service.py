"""
模型评估模块 - 服务层
"""

from typing import List, Dict, Any, Optional
from datetime import datetime

from app.modules.model_evaluation.schemas import (
    EvaluationMetric,
    ModuleEvaluation,
    EvaluationComparison,
    EvaluationReport,
)
from app.common.utils import generate_id
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)


class ModelEvaluationService:
    """模型评估服务"""
    
    def __init__(self):
        self.evaluations: Dict[str, ModuleEvaluation] = {}
        self.reports: Dict[str, EvaluationReport] = {}
    
    async def evaluate_module(
        self,
        module_name: str,
        task_id: str,
    ) -> ModuleEvaluation:
        """评估指定模块的任务"""
        evaluation_result = None
        
        if module_name == "data_collection":
            from app.modules.data_collection.service import data_collection_service
            evaluation_result = await data_collection_service.evaluate_task(task_id)
        elif module_name == "data_preprocess":
            from app.modules.data_preprocess.service import data_preprocess_service
            evaluation_result = await data_preprocess_service.evaluate_task(task_id)
        elif module_name == "energy_diagnosis":
            from app.modules.energy_diagnosis.service import energy_diagnosis_service
            evaluation_result = await energy_diagnosis_service.evaluate_diagnosis(task_id)
        elif module_name == "load_prediction":
            from app.modules.load_prediction.service import load_prediction_service
            evaluation_result = await load_prediction_service.evaluate_model(task_id)
        elif module_name == "equipment_performance":
            from app.modules.equipment_performance.service import equipment_performance_service
            evaluation_result = await equipment_performance_service.evaluate_task(task_id)
        elif module_name == "equipment_constraint":
            from app.modules.equipment_constraint.service import equipment_constraint_service
            evaluation_result = await equipment_constraint_service.evaluate_task(task_id)
        elif module_name == "global_optimization":
            from app.modules.global_optimization.service import global_optimization_service
            evaluation_result = await global_optimization_service.evaluate_task(task_id)
        else:
            raise ValidationException(f"不支持的模块: {module_name}")
        
        metrics = self._extract_metrics(evaluation_result)
        
        overall_score = self._calculate_overall_score(metrics)
        
        recommendations = self._generate_recommendations(metrics, module_name)
        
        evaluation = ModuleEvaluation(
            module_name=module_name,
            task_id=task_id,
            metrics=metrics,
            overall_score=overall_score,
            recommendations=recommendations,
        )
        
        eval_key = f"{module_name}_{task_id}"
        self.evaluations[eval_key] = evaluation
        
        logger.info(f"模块评估完成: {module_name}, 任务: {task_id}, 评分: {overall_score:.1f}")
        
        return evaluation
    
    async def compare_evaluations(
        self,
        module_name: str,
        task_ids: List[str],
    ) -> EvaluationComparison:
        """对比多个任务的评估结果"""
        evaluations = []
        
        for task_id in task_ids:
            eval_key = f"{module_name}_{task_id}"
            if eval_key in self.evaluations:
                evaluations.append(self.evaluations[eval_key])
            else:
                evaluation = await self.evaluate_module(module_name, task_id)
                evaluations.append(evaluation)
        
        if not evaluations:
            raise ValidationException("没有可对比的评估结果")
        
        best_idx = max(range(len(evaluations)), key=lambda i: evaluations[i].overall_score)
        best_task_id = evaluations[best_idx].task_id
        
        summary = {
            "total_compared": len(evaluations),
            "best_score": evaluations[best_idx].overall_score,
            "worst_score": min(e.overall_score for e in evaluations),
            "avg_score": sum(e.overall_score for e in evaluations) / len(evaluations),
        }
        
        return EvaluationComparison(
            comparison_id=generate_id("cmp"),
            module_name=module_name,
            evaluations=evaluations,
            best_task_id=best_task_id,
            comparison_summary=summary,
        )
    
    async def generate_platform_report(
        self,
        report_name: str,
        module_task_pairs: List[Dict[str, str]],
    ) -> EvaluationReport:
        """生成平台综合评估报告"""
        evaluations = []
        modules_evaluated = set()
        
        for pair in module_task_pairs:
            module_name = pair.get("module_name")
            task_id = pair.get("task_id")
            
            if module_name and task_id:
                try:
                    evaluation = await self.evaluate_module(module_name, task_id)
                    evaluations.append(evaluation)
                    modules_evaluated.add(module_name)
                except Exception as e:
                    logger.warning(f"评估失败 {module_name}/{task_id}: {e}")
        
        if evaluations:
            overall_score = sum(e.overall_score for e in evaluations) / len(evaluations)
        else:
            overall_score = 0
        
        report = EvaluationReport(
            report_id=generate_id("rpt"),
            report_name=report_name,
            modules_evaluated=list(modules_evaluated),
            evaluations=evaluations,
            overall_platform_score=overall_score,
        )
        
        self.reports[report.report_id] = report
        
        logger.info(f"平台评估报告已生成: {report.report_id}")
        
        return report
    
    async def get_report(self, report_id: str) -> EvaluationReport:
        """获取评估报告"""
        if report_id not in self.reports:
            raise NotFoundError(f"报告不存在: {report_id}", resource="EvaluationReport")
        return self.reports[report_id]
    
    async def list_reports(self) -> List[EvaluationReport]:
        """获取所有评估报告"""
        return list(self.reports.values())
    
    def _extract_metrics(self, evaluation_result: Any) -> List[EvaluationMetric]:
        """从评估结果中提取指标"""
        metrics = []
        
        result_dict = evaluation_result.model_dump() if hasattr(evaluation_result, 'model_dump') else {}
        
        for key, value in result_dict.items():
            if isinstance(value, (int, float)) and key not in ['task_id', 'evaluation_time']:
                is_percentage = any(p in key for p in ['rate', 'accuracy', 'coverage', 'completeness'])
                
                if is_percentage:
                    threshold = 80.0
                    is_passed = value >= threshold
                else:
                    threshold = None
                    is_passed = True
                
                metrics.append(EvaluationMetric(
                    metric_name=key,
                    metric_value=value,
                    unit="%" if is_percentage else None,
                    threshold=threshold,
                    is_passed=is_passed,
                ))
        
        return metrics
    
    def _calculate_overall_score(self, metrics: List[EvaluationMetric]) -> float:
        """计算综合评分"""
        if not metrics:
            return 0.0
        
        scores = []
        for metric in metrics:
            if metric.unit == "%":
                scores.append(min(100, metric.metric_value))
            elif metric.threshold:
                scores.append(min(100, (metric.metric_value / metric.threshold) * 100))
            else:
                scores.append(50)
        
        return sum(scores) / len(scores) if scores else 0.0
    
    def _generate_recommendations(
        self, 
        metrics: List[EvaluationMetric],
        module_name: str,
    ) -> List[str]:
        """生成改进建议"""
        recommendations = []
        
        for metric in metrics:
            if not metric.is_passed:
                recommendations.append(
                    f"指标 {metric.metric_name} ({metric.metric_value:.1f}) "
                    f"未达到阈值 ({metric.threshold}), 建议进行优化"
                )
        
        if not recommendations:
            recommendations.append("各项指标表现良好，建议持续监控")
        
        return recommendations


model_evaluation_service = ModelEvaluationService()
