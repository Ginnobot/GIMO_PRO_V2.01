"""
粒子群优化算法
"""

from typing import List, Tuple
import numpy as np

from app.modules.global_optimization.algorithms import BaseOptimizer
from app.modules.global_optimization.schemas import OptimizationSolution
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class PSOOptimizer(BaseOptimizer):
    """粒子群优化器"""
    
    def __init__(
        self, 
        *args, 
        w: float = 0.7,
        c1: float = 1.5,
        c2: float = 1.5,
        **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.w = w      # 惯性权重
        self.c1 = c1    # 认知参数
        self.c2 = c2    # 社会参数
    
    def optimize(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """执行粒子群优化"""
        logger.info("开始粒子群优化")
        
        n_vars = len(self.variables)
        lower, upper = self.get_bounds()
        
        positions = np.random.uniform(
            low=lower,
            high=upper,
            size=(self.population_size, n_vars),
        )
        
        velocities = np.zeros((self.population_size, n_vars))
        v_max = (upper - lower) * 0.2
        
        p_best = positions.copy()
        p_best_fitness = np.array([self._compute_fitness(p) for p in positions])
        
        g_best_idx = np.argmin(p_best_fitness)
        g_best = p_best[g_best_idx].copy()
        g_best_fitness = p_best_fitness[g_best_idx]
        
        for iteration in range(self.max_iterations):
            r1 = np.random.random((self.population_size, n_vars))
            r2 = np.random.random((self.population_size, n_vars))
            
            velocities = (
                self.w * velocities +
                self.c1 * r1 * (p_best - positions) +
                self.c2 * r2 * (g_best - positions)
            )
            
            velocities = np.clip(velocities, -v_max, v_max)
            
            positions = positions + velocities
            positions = np.clip(positions, lower, upper)
            
            fitness = np.array([self._compute_fitness(p) for p in positions])
            
            improved = fitness < p_best_fitness
            p_best[improved] = positions[improved]
            p_best_fitness[improved] = fitness[improved]
            
            if np.min(p_best_fitness) < g_best_fitness:
                g_best_idx = np.argmin(p_best_fitness)
                g_best = p_best[g_best_idx].copy()
                g_best_fitness = p_best_fitness[g_best_idx]
            
            self.convergence_history.append({
                "iteration": iteration,
                "best_fitness": float(g_best_fitness),
                "avg_fitness": float(np.mean(fitness)),
            })
            
            self.iterations_completed = iteration + 1
        
        pareto_solutions = self._extract_solutions(p_best, p_best_fitness)
        optimal_solution = pareto_solutions[0] if pareto_solutions else None
        
        logger.info(f"粒子群优化完成，最优适应度: {g_best_fitness:.4f}")
        
        return pareto_solutions, optimal_solution
    
    def _compute_fitness(self, position: np.ndarray) -> float:
        """计算适应度"""
        obj_values = self.evaluate_objectives(position)
        weights = np.array([obj.weight for obj in self.objectives])
        
        weighted_sum = np.sum(obj_values * weights)
        
        is_feasible, violations = self.check_constraints(position)
        penalty = violations * 1000
        
        return weighted_sum + penalty
    
    def _extract_solutions(
        self,
        positions: np.ndarray,
        fitness: np.ndarray,
        max_solutions: int = 10,
    ) -> List[OptimizationSolution]:
        """提取解"""
        sorted_indices = np.argsort(fitness)[:max_solutions]
        
        solutions = []
        for rank, idx in enumerate(sorted_indices):
            position = positions[idx]
            is_feasible, violations = self.check_constraints(position)
            
            obj_values = self.evaluate_objectives(position)
            
            var_dict = {
                self.variables[i].variable_name: float(position[i])
                for i in range(len(self.variables))
            }
            
            obj_dict = {
                self.objectives[i].objective_name: float(obj_values[i])
                for i in range(len(self.objectives))
            }
            
            solutions.append(OptimizationSolution(
                solution_id=generate_id("sol"),
                solution_rank=rank + 1,
                variable_values=var_dict,
                objective_values=obj_dict,
                constraint_violations=violations,
                feasibility=is_feasible,
                improvement_rates={},
                total_score=float(100 - fitness[idx]),
            ))
        
        return solutions
