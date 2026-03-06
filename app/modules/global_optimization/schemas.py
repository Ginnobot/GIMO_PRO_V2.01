"""
全局优化模块 - 数据模型定义
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from app.common.enums import OptimizationAlgorithm, OptimizationObjectiveType, TaskStatus


class OptimizationObjective(BaseModel):
    """优化目标"""
    
    objective_id: str = Field(..., description="目标ID")
    objective_type: OptimizationObjectiveType = Field(..., description="目标类型")
    objective_name: str = Field(..., description="目标名称")
    weight: float = Field(default=1.0, ge=0, le=1, description="目标权重(0-1)")
    target_value: Optional[float] = Field(None, description="目标值")
    is_minimize: bool = Field(default=True, description="是否最小化")


class OptimizationVariable(BaseModel):
    """优化变量"""
    
    variable_id: str = Field(..., description="变量ID")
    variable_name: str = Field(..., description="变量名称")
    min_value: float = Field(..., description="最小值")
    max_value: float = Field(..., description="最大值")
    initial_value: Optional[float] = Field(None, description="初始值")
    variable_type: str = Field(default="continuous", description="变量类型：continuous/integer/binary")
    unit: Optional[str] = Field(None, description="单位")


class OptimizationConstraint(BaseModel):
    """优化约束"""
    
    constraint_id: str = Field(..., description="约束ID")
    constraint_name: str = Field(..., description="约束名称")
    constraint_type: str = Field(default="le", description="约束类型：le/ge/eq")
    expression: str = Field(..., description="约束表达式")
    rhs_value: float = Field(..., description="右侧值")


class OptimizationInput(BaseModel):
    """优化输入"""
    
    optimization_name: str = Field(..., description="优化任务名称")
    algorithm: OptimizationAlgorithm = Field(
        default=OptimizationAlgorithm.GENETIC_ALGORITHM,
        description="优化算法"
    )
    objectives: List[OptimizationObjective] = Field(..., description="优化目标列表")
    variables: List[OptimizationVariable] = Field(..., description="优化变量列表")
    constraints: List[OptimizationConstraint] = Field(
        default_factory=list, description="约束条件列表"
    )
    time_horizon_hours: int = Field(default=24, description="优化时间范围(小时)")
    max_iterations: int = Field(default=100, description="最大迭代次数")
    population_size: int = Field(default=50, description="种群大小")
    convergence_threshold: float = Field(default=0.001, description="收敛阈值")


class OptimizationTaskCreate(BaseModel):
    """创建优化任务请求"""
    
    task_name: str = Field(..., min_length=1, max_length=100, description="任务名称")
    algorithm: OptimizationAlgorithm = Field(
        default=OptimizationAlgorithm.GENETIC_ALGORITHM,
        description="优化算法"
    )
    time_horizon_hours: int = Field(default=24, ge=1, le=168, description="优化时间范围")
    max_iterations: int = Field(default=100, ge=10, le=1000, description="最大迭代次数")
    description: Optional[str] = Field(None, description="描述")


class OptimizationSolution(BaseModel):
    """优化方案"""
    
    solution_id: str = Field(..., description="方案ID")
    solution_rank: int = Field(..., description="方案排名")
    variable_values: Dict[str, float] = Field(..., description="变量最优值")
    objective_values: Dict[str, float] = Field(..., description="目标函数值")
    constraint_violations: int = Field(default=0, description="约束违反数")
    feasibility: bool = Field(default=True, description="是否可行解")
    improvement_rates: Dict[str, float] = Field(
        default_factory=dict, description="各目标改进率(%)"
    )
    total_score: float = Field(..., description="综合评分")


class OptimizationOutput(BaseModel):
    """优化输出"""
    
    task_id: str = Field(..., description="任务ID")
    task_name: str = Field(..., description="任务名称")
    status: TaskStatus = Field(..., description="任务状态")
    algorithm: OptimizationAlgorithm = Field(..., description="使用的算法")
    pareto_solutions: List[OptimizationSolution] = Field(
        default_factory=list, description="帕累托最优解列表"
    )
    optimal_solution: Optional[OptimizationSolution] = Field(
        None, description="综合最优解"
    )
    convergence_history: List[Dict[str, Any]] = Field(
        default_factory=list, description="收敛历史"
    )
    optimization_time_seconds: float = Field(default=0, description="优化耗时(秒)")
    iterations_completed: int = Field(default=0, description="完成迭代次数")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")


class OptimizationEvaluationResult(BaseModel):
    """优化评估结果"""
    
    task_id: str = Field(..., description="任务ID")
    objective_improvement: float = Field(..., description="目标改进率(%)")
    solution_feasibility: float = Field(..., description="解可行性(%)")
    pareto_coverage: float = Field(..., description="帕累托前沿覆盖(%)")
    convergence_speed: float = Field(..., description="收敛速度(%)")
    evaluation_time: datetime = Field(default_factory=datetime.now, description="评估时间")
