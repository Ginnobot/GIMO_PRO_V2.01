"""
优化算法实现
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Tuple, Optional
import numpy as np

from app.modules.global_optimization.schemas import (
    OptimizationObjective,
    OptimizationVariable,
    OptimizationConstraint,
    OptimizationSolution,
)


class BaseOptimizer(ABC):
    """优化器基类"""
    
    def __init__(
        self,
        objectives: List[OptimizationObjective],
        variables: List[OptimizationVariable],
        constraints: List[OptimizationConstraint],
        max_iterations: int = 100,
        population_size: int = 50,
    ):
        self.objectives = objectives
        self.variables = variables
        self.constraints = constraints
        self.max_iterations = max_iterations
        self.population_size = population_size
        
        self.convergence_history: List[Dict[str, Any]] = []
        self.iterations_completed = 0
    
    @abstractmethod
    def optimize(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """执行优化
        返回: (帕累托解列表, 最优解)
        """
        pass
    
    def evaluate_objectives(self, x: np.ndarray) -> np.ndarray:
        """评估目标函数"""
        results = []
        for obj in self.objectives:
            value = self._evaluate_single_objective(x, obj)
            results.append(value)
        return np.array(results)
    
    def _evaluate_single_objective(
        self, 
        x: np.ndarray, 
        objective: OptimizationObjective
    ) -> float:
        """评估单个目标"""
        obj_type = objective.objective_type.value
        
        if "energy" in obj_type:
            return np.sum(x)
        elif "cost" in obj_type:
            return np.sum(x) * 0.8
        elif "efficiency" in obj_type:
            return -np.mean(x) / (np.max(x) + 0.001)
        elif "lifetime" in obj_type:
            return -1.0 / (np.std(x) + 0.1)
        else:
            return np.sum(x)
    
    def check_constraints(self, x: np.ndarray) -> Tuple[bool, int]:
        """检查约束
        返回: (是否满足所有约束, 违反约束数)
        """
        violations = 0
        
        for i, var in enumerate(self.variables):
            if x[i] < var.min_value or x[i] > var.max_value:
                violations += 1
        
        return violations == 0, violations
    
    def get_bounds(self) -> Tuple[np.ndarray, np.ndarray]:
        """获取变量边界"""
        lower = np.array([v.min_value for v in self.variables])
        upper = np.array([v.max_value for v in self.variables])
        return lower, upper


from app.modules.global_optimization.algorithms.genetic import GeneticOptimizer
from app.modules.global_optimization.algorithms.pso import PSOOptimizer
from app.modules.global_optimization.algorithms.linear import LinearOptimizer
from app.modules.global_optimization.algorithms.nonlinear import NonlinearOptimizer

__all__ = [
    "BaseOptimizer",
    "GeneticOptimizer",
    "PSOOptimizer",
    "LinearOptimizer",
    "NonlinearOptimizer",
]
