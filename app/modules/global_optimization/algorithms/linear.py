"""
线性规划优化器
"""

from typing import List, Tuple
import numpy as np

from app.modules.global_optimization.algorithms import BaseOptimizer
from app.modules.global_optimization.schemas import OptimizationSolution
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class LinearOptimizer(BaseOptimizer):
    """线性规划优化器"""
    
    def optimize(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """执行线性规划优化"""
        logger.info("开始线性规划优化")
        
        try:
            from pulp import LpProblem, LpVariable, LpMinimize, lpSum, LpStatus
            
            problem = LpProblem("EnergyOptimization", LpMinimize)
            
            lp_vars = {}
            for var in self.variables:
                if var.variable_type == "integer":
                    lp_vars[var.variable_name] = LpVariable(
                        var.variable_name,
                        lowBound=var.min_value,
                        upBound=var.max_value,
                        cat="Integer",
                    )
                elif var.variable_type == "binary":
                    lp_vars[var.variable_name] = LpVariable(
                        var.variable_name,
                        cat="Binary",
                    )
                else:
                    lp_vars[var.variable_name] = LpVariable(
                        var.variable_name,
                        lowBound=var.min_value,
                        upBound=var.max_value,
                    )
            
            obj_expr = lpSum([
                obj.weight * lp_vars[self.variables[i].variable_name]
                for i, obj in enumerate(self.objectives)
                if i < len(self.variables)
            ])
            problem += obj_expr
            
            problem.solve()
            
            self.iterations_completed = 1
            
            if LpStatus[problem.status] == "Optimal":
                var_values = {
                    name: var.varValue for name, var in lp_vars.items()
                }
                
                obj_values = {}
                for i, obj in enumerate(self.objectives):
                    if i < len(self.variables):
                        var_name = self.variables[i].variable_name
                        obj_values[obj.objective_name] = var_values.get(var_name, 0)
                    else:
                        obj_values[obj.objective_name] = 0
                
                solution = OptimizationSolution(
                    solution_id=generate_id("sol"),
                    solution_rank=1,
                    variable_values=var_values,
                    objective_values=obj_values,
                    constraint_violations=0,
                    feasibility=True,
                    improvement_rates={},
                    total_score=100.0,
                )
                
                logger.info("线性规划找到最优解")
                return [solution], solution
            else:
                logger.warning(f"线性规划未找到最优解: {LpStatus[problem.status]}")
                return [], None
                
        except ImportError:
            logger.warning("PuLP未安装，使用简化线性规划")
            return self._simple_lp()
    
    def _simple_lp(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """简化线性规划（边界解）"""
        lower, upper = self.get_bounds()
        
        best_solution = None
        best_score = float("inf")
        
        for i in range(2 ** len(self.variables)):
            x = np.zeros(len(self.variables))
            for j in range(len(self.variables)):
                if (i >> j) & 1:
                    x[j] = upper[j]
                else:
                    x[j] = lower[j]
            
            obj_values = self.evaluate_objectives(x)
            weights = np.array([obj.weight for obj in self.objectives])
            score = np.sum(obj_values * weights)
            
            is_feasible, _ = self.check_constraints(x)
            
            if is_feasible and score < best_score:
                best_score = score
                best_solution = x
        
        if best_solution is not None:
            var_dict = {
                self.variables[i].variable_name: float(best_solution[i])
                for i in range(len(self.variables))
            }
            
            obj_values = self.evaluate_objectives(best_solution)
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
