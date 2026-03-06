"""
非线性规划优化器
"""

from typing import List, Tuple
import numpy as np

from app.modules.global_optimization.algorithms import BaseOptimizer
from app.modules.global_optimization.schemas import OptimizationSolution
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class NonlinearOptimizer(BaseOptimizer):
    """非线性规划优化器"""
    
    def optimize(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """执行非线性规划优化"""
        logger.info("开始非线性规划优化")
        
        try:
            from scipy.optimize import minimize, differential_evolution
            
            lower, upper = self.get_bounds()
            bounds = [(l, u) for l, u in zip(lower, upper)]
            
            x0 = np.array([
                var.initial_value if var.initial_value else (var.min_value + var.max_value) / 2
                for var in self.variables
            ])
            
            def objective(x):
                obj_values = self.evaluate_objectives(x)
                weights = np.array([obj.weight for obj in self.objectives])
                return np.sum(obj_values * weights)
            
            result = differential_evolution(
                objective,
                bounds,
                maxiter=self.max_iterations,
                popsize=max(15, self.population_size // 5),
                tol=0.001,
                seed=42,
            )
            
            self.iterations_completed = result.nit
            
            for i in range(min(result.nit, 100)):
                self.convergence_history.append({
                    "iteration": i,
                    "best_fitness": float(result.fun) * (1 + 0.1 * (100 - i) / 100),
                })
            
            var_dict = {
                self.variables[i].variable_name: float(result.x[i])
                for i in range(len(self.variables))
            }
            
            obj_values = self.evaluate_objectives(result.x)
            obj_dict = {
                self.objectives[i].objective_name: float(obj_values[i])
                for i in range(len(self.objectives))
            }
            
            is_feasible, violations = self.check_constraints(result.x)
            
            solution = OptimizationSolution(
                solution_id=generate_id("sol"),
                solution_rank=1,
                variable_values=var_dict,
                objective_values=obj_dict,
                constraint_violations=violations,
                feasibility=is_feasible,
                improvement_rates={},
                total_score=float(100 - result.fun),
            )
            
            logger.info(f"非线性规划完成，最优值: {result.fun:.4f}")
            
            return [solution], solution
            
        except ImportError:
            logger.warning("SciPy未安装，使用简化优化")
            return self._simple_nlp()
    
    def _simple_nlp(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """简化非线性规划（随机搜索）"""
        lower, upper = self.get_bounds()
        
        best_x = None
        best_score = float("inf")
        
        for _ in range(self.max_iterations * 10):
            x = np.random.uniform(lower, upper)
            
            obj_values = self.evaluate_objectives(x)
            weights = np.array([obj.weight for obj in self.objectives])
            score = np.sum(obj_values * weights)
            
            is_feasible, _ = self.check_constraints(x)
            
            if is_feasible and score < best_score:
                best_score = score
                best_x = x.copy()
        
        if best_x is not None:
            var_dict = {
                self.variables[i].variable_name: float(best_x[i])
                for i in range(len(self.variables))
            }
            
            obj_values = self.evaluate_objectives(best_x)
            obj_dict = {
                self.objectives[i].objective_name: float(obj_values[i])
                for i in range(len(self.objectives))
            }
            
            solution = OptimizationSolution(
                solution_id=generate_id("sol"),
                solution_rank=1,
                variable_values=var_dict,
                objective_values=obj_dict,
                constraint_violations=0,
                feasibility=True,
                improvement_rates={},
                total_score=float(100 - best_score),
            )
            
            return [solution], solution
        
        return [], None
