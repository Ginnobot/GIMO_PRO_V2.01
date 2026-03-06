"""
优化策略生成器
"""

from typing import List, Dict, Any
from app.modules.efficiency_diagnosis.schemas import (
    DiagnosisProblem, OptimizationStrategy, COPImprovementPotential,
    ProblemCategory, SeverityLevel
)
from app.common.utils import generate_id


class OptimizationStrategyGenerator:
    """优化策略生成器"""
    
    def __init__(self):
        self.strategy_templates = self._init_strategy_templates()
    
    def _init_strategy_templates(self) -> Dict[ProblemCategory, List[Dict]]:
        """初始化策略模板"""
        return {
            ProblemCategory.LOW_COP: [
                {
                    "title": "优化冷机运行台数",
                    "description": "根据实际负荷调整冷机运行台数,确保每台冷机在最佳效率区间(50-85%负载率)运行",
                    "steps": [
                        "统计当前总冷负荷需求",
                        "计算最优运行台数 = 总负荷 / (单机额定容量 × 0.7)",
                        "优先启用高效率机组",
                        "设置合理的加减机时间间隔(建议15分钟)",
                    ],
                    "cop_improvement": 0.5,
                    "energy_saving": 10,
                    "priority": 1,
                    "difficulty": "easy",
                },
                {
                    "title": "优化冷却水系统",
                    "description": "降低冷却水温度,提升冷机冷凝效率",
                    "steps": [
                        "检查冷却塔填料和配水系统",
                        "优化冷却塔风机运行频率",
                        "降低冷却水回水温度设定值",
                        "确保冷却水流量满足设计要求",
                    ],
                    "cop_improvement": 0.4,
                    "energy_saving": 8,
                    "priority": 2,
                    "difficulty": "medium",
                },
            ],
            ProblemCategory.TEMP_ABNORMAL: [
                {
                    "title": "优化冷冻水供水温度",
                    "description": "根据末端需求动态调整冷冻水供水温度设定值",
                    "steps": [
                        "分析末端实际温度需求",
                        "在满足舒适度前提下适当提高供水温度",
                        "每提高1°C供水温度可提升COP约2-3%",
                        "建议设定范围:7-10°C根据季节调整",
                    ],
                    "cop_improvement": 0.3,
                    "energy_saving": 6,
                    "priority": 2,
                    "difficulty": "easy",
                },
                {
                    "title": "增大冷冻水温差",
                    "description": "通过降低水泵频率增大供回水温差,减少水泵能耗",
                    "steps": [
                        "检查末端阀门开度,避免旁通",
                        "逐步降低冷冻水泵频率",
                        "监控供回水温差,目标4-6°C",
                        "确保末端供冷效果不受影响",
                    ],
                    "cop_improvement": 0.35,
                    "energy_saving": 12,
                    "priority": 1,
                    "difficulty": "medium",
                },
            ],
            ProblemCategory.EQUIPMENT_INEFFICIENT: [
                {
                    "title": "提高冷机效率",
                    "description": "通过维护保养和运行优化提升冷机COP",
                    "steps": [
                        "清洗冷凝器和蒸发器换热管",
                        "检查制冷剂充注量",
                        "优化冷却水进水温度",
                        "避免低负载长时间运行",
                    ],
                    "cop_improvement": 0.5,
                    "energy_saving": 10,
                    "priority": 1,
                    "difficulty": "medium",
                },
                {
                    "title": "冷却塔效率优化",
                    "description": "提升冷却塔换热效率,降低逼近度",
                    "steps": [
                        "清洗冷却塔填料",
                        "检查配水系统均匀性",
                        "优化风机运行策略",
                        "目标逼近度控制在3°C以内",
                    ],
                    "cop_improvement": 0.25,
                    "energy_saving": 5,
                    "priority": 3,
                    "difficulty": "easy",
                },
            ],
            ProblemCategory.LOAD_IMBALANCE: [
                {
                    "title": "优化冷机加载顺序",
                    "description": "合理分配各冷机负载,避免能效差异",
                    "steps": [
                        "设置冷机运行优先级",
                        "高效机组优先加载",
                        "采用轮换启停策略均衡运行时间",
                        "监控各机组COP,动态调整优先级",
                    ],
                    "cop_improvement": 0.15,
                    "energy_saving": 3,
                    "priority": 3,
                    "difficulty": "easy",
                },
            ],
            ProblemCategory.HIGH_ENERGY: [
                {
                    "title": "优化水泵变频控制",
                    "description": "采用压差控制策略,降低水泵能耗",
                    "steps": [
                        "采用末端压差控制代替固定频率",
                        "设置合理的压差设定值",
                        "避免压差设定过高造成能耗浪费",
                        "水泵能耗占比目标<20%",
                    ],
                    "cop_improvement": 0.3,
                    "energy_saving": 15,
                    "priority": 1,
                    "difficulty": "medium",
                },
            ],
            ProblemCategory.CONTROL_DEVIATION: [
                {
                    "title": "优化控制参数",
                    "description": "调整PID参数,提升控制精度",
                    "steps": [
                        "分析控制偏差原因",
                        "调整控制器PID参数",
                        "设置合理的控制死区",
                        "目标控制偏差<0.5°C",
                    ],
                    "cop_improvement": 0.1,
                    "energy_saving": 2,
                    "priority": 4,
                    "difficulty": "medium",
                },
            ],
        }
    
    def generate_strategies(self, problems: List[DiagnosisProblem]) -> List[OptimizationStrategy]:
        """
        根据诊断问题生成优化策略
        
        Args:
            problems: 诊断问题列表
        
        Returns:
            优化策略列表
        """
        strategies = []
        used_categories = set()
        
        # 按严重程度排序问题
        sorted_problems = sorted(
            problems, 
            key=lambda p: (
                0 if p.severity == SeverityLevel.CRITICAL else 
                1 if p.severity == SeverityLevel.WARNING else 2
            )
        )
        
        for problem in sorted_problems:
            if problem.category in used_categories:
                continue
            
            templates = self.strategy_templates.get(problem.category, [])
            for template in templates:
                strategy = OptimizationStrategy(
                    strategy_id=generate_id("stg"),
                    title=template["title"],
                    description=template["description"],
                    target_problems=[problem.category.value],
                    implementation_steps=template["steps"],
                    expected_cop_improvement=template["cop_improvement"],
                    expected_energy_saving_percent=template["energy_saving"],
                    priority=template["priority"],
                    difficulty=template["difficulty"],
                    parameters_to_adjust=self._get_related_parameters(problem),
                )
                strategies.append(strategy)
            
            used_categories.add(problem.category)
        
        # 按优先级排序
        strategies.sort(key=lambda s: s.priority)
        
        return strategies
    
    def _get_related_parameters(self, problem: DiagnosisProblem) -> List[Dict[str, Any]]:
        """获取相关参数调整建议"""
        params = []
        
        if problem.category == ProblemCategory.TEMP_ABNORMAL:
            params.append({
                "parameter": "冷冻水供水温度设定",
                "current": problem.current_value,
                "recommended": "7-10°C",
                "action": "根据负荷调整"
            })
        elif problem.category == ProblemCategory.LOW_COP:
            params.append({
                "parameter": "冷机运行台数",
                "action": "根据负荷优化"
            })
        elif problem.category == ProblemCategory.HIGH_ENERGY:
            params.append({
                "parameter": "水泵频率",
                "action": "降低至满足压差需求"
            })
        
        return params
    
    def estimate_cop_improvement(
        self, 
        problems: List[DiagnosisProblem],
        current_cop: float,
        best_cop: float,
    ) -> COPImprovementPotential:
        """
        评估COP提升空间
        
        Args:
            problems: 诊断问题列表
            current_cop: 当前平均COP
            best_cop: 观测到的最佳COP
        """
        # 计算理论可达COP
        total_impact = sum(p.cop_impact for p in problems)
        achievable_cop = min(current_cop + total_impact * 0.7, 6.0)  # 70%实现率
        
        improvement = achievable_cop - current_cop
        improvement_percent = (improvement / current_cop * 100) if current_cop > 0 else 0
        
        # 识别限制因素
        limiting_factors = []
        if any(p.category == ProblemCategory.TEMP_ABNORMAL for p in problems):
            limiting_factors.append("冷却水温度受环境湿球温度限制")
        if any(p.category == ProblemCategory.EQUIPMENT_INEFFICIENT for p in problems):
            limiting_factors.append("设备老化导致效率下降")
        if any(p.category == ProblemCategory.LOAD_IMBALANCE for p in problems):
            limiting_factors.append("负荷波动影响稳定运行")
        
        # 关键改进措施
        key_actions = []
        if improvement > 0.3:
            key_actions.append("优化冷机运行台数,提高单机负载率")
        if improvement > 0.2:
            key_actions.append("降低冷却水温度,改善冷凝效率")
        if improvement > 0.1:
            key_actions.append("增大冷冻水温差,减少水泵能耗")
        key_actions.append("定期维护保养,保持设备最佳状态")
        
        return COPImprovementPotential(
            current_avg_cop=round(current_cop, 3),
            best_observed_cop=round(best_cop, 3),
            theoretical_max_cop=6.0,
            achievable_cop=round(achievable_cop, 3),
            improvement_potential=round(improvement, 3),
            improvement_percent=round(improvement_percent, 1),
            limiting_factors=limiting_factors,
            key_actions=key_actions,
        )
