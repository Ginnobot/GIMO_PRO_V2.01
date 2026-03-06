"""
遗传算法优化器
"""

from typing import List, Tuple
import numpy as np

from app.modules.global_optimization.algorithms import BaseOptimizer
from app.modules.global_optimization.schemas import OptimizationSolution
from app.common.utils import generate_id
from app.core.logging import get_logger

logger = get_logger(__name__)


class GeneticOptimizer(BaseOptimizer):
    """遗传算法优化器"""
    
    def __init__(self, *args, crossover_rate: float = 0.8, mutation_rate: float = 0.1, **kwargs):
        super().__init__(*args, **kwargs)
        self.crossover_rate = crossover_rate
        self.mutation_rate = mutation_rate
    
    def optimize(self) -> Tuple[List[OptimizationSolution], OptimizationSolution]:
        """执行遗传算法优化"""
        logger.info("开始遗传算法优化")
        
        n_vars = len(self.variables)
        lower, upper = self.get_bounds()
        
        population = self._initialize_population(n_vars, lower, upper)
        
        best_fitness_history = []
        
        for iteration in range(self.max_iterations):
            fitness = self._evaluate_population(population)
            
            best_idx = np.argmin(fitness)
            best_fitness = fitness[best_idx]
            best_fitness_history.append(best_fitness)
            
            self.convergence_history.append({
                "iteration": iteration,
                "best_fitness": float(best_fitness),
                "avg_fitness": float(np.mean(fitness)),
            })
            
            if iteration > 10:
                recent = best_fitness_history[-10:]
                if max(recent) - min(recent) < 0.001:
                    logger.info(f"遗传算法在第{iteration}次迭代收敛")
                    break
            
            parents = self._select_parents(population, fitness)
            
            offspring = self._crossover(parents, lower, upper)
            
            offspring = self._mutate(offspring, lower, upper)
            
            population = offspring
            self.iterations_completed = iteration + 1
        
        pareto_solutions = self._extract_pareto_solutions(population)
        optimal_solution = pareto_solutions[0] if pareto_solutions else None
        
        logger.info(f"遗传算法完成，迭代次数: {self.iterations_completed}")
        
        return pareto_solutions, optimal_solution
    
    def _initialize_population(
        self, 
        n_vars: int, 
        lower: np.ndarray, 
        upper: np.ndarray
    ) -> np.ndarray:
        """初始化种群"""
        population = np.random.uniform(
            low=lower,
            high=upper,
            size=(self.population_size, n_vars),
        )
        return population
    
    def _evaluate_population(self, population: np.ndarray) -> np.ndarray:
        """评估种群适应度"""
        fitness = np.zeros(len(population))
        
        for i, individual in enumerate(population):
            obj_values = self.evaluate_objectives(individual)
            weights = np.array([obj.weight for obj in self.objectives])
            
            weighted_sum = np.sum(obj_values * weights)
            
            is_feasible, violations = self.check_constraints(individual)
            penalty = violations * 1000
            
            fitness[i] = weighted_sum + penalty
        
        return fitness
    
    def _select_parents(
        self, 
        population: np.ndarray, 
        fitness: np.ndarray
    ) -> np.ndarray:
        """锦标赛选择"""
        parents = np.zeros_like(population)
        
        for i in range(len(population)):
            candidates = np.random.choice(len(population), size=3, replace=False)
            winner = candidates[np.argmin(fitness[candidates])]
            parents[i] = population[winner]
        
        return parents
    
    def _crossover(
        self, 
        parents: np.ndarray, 
        lower: np.ndarray, 
        upper: np.ndarray
    ) -> np.ndarray:
        """SBX交叉"""
        offspring = np.zeros_like(parents)
        
        for i in range(0, len(parents) - 1, 2):
            if np.random.random() < self.crossover_rate:
                alpha = np.random.random(parents.shape[1])
                offspring[i] = alpha * parents[i] + (1 - alpha) * parents[i + 1]
                offspring[i + 1] = (1 - alpha) * parents[i] + alpha * parents[i + 1]
            else:
                offspring[i] = parents[i]
                offspring[i + 1] = parents[i + 1]
        
        offspring = np.clip(offspring, lower, upper)
        return offspring
    
    def _mutate(
        self, 
        offspring: np.ndarray, 
        lower: np.ndarray, 
        upper: np.ndarray
    ) -> np.ndarray:
        """多项式变异"""
        for i in range(len(offspring)):
            for j in range(offspring.shape[1]):
                if np.random.random() < self.mutation_rate:
                    delta = (upper[j] - lower[j]) * 0.1
                    offspring[i, j] += np.random.uniform(-delta, delta)
        
        offspring = np.clip(offspring, lower, upper)
        return offspring
    
    def _extract_pareto_solutions(
        self, 
        population: np.ndarray,
        max_solutions: int = 10,
    ) -> List[OptimizationSolution]:
        """提取帕累托解"""
        solutions = []
        
        all_objectives = np.array([self.evaluate_objectives(ind) for ind in population])
        
        fitness = np.sum(all_objectives, axis=1)
        sorted_indices = np.argsort(fitness)
        
        for rank, idx in enumerate(sorted_indices[:max_solutions]):
            individual = population[idx]
            obj_values = all_objectives[idx]
            
            is_feasible, violations = self.check_constraints(individual)
            
            var_dict = {
                self.variables[i].variable_name: float(individual[i])
                for i in range(len(self.variables))
            }
            
            obj_dict = {
                self.objectives[i].objective_name: float(obj_values[i])
                for i in range(len(self.objectives))
            }
            
            improvement = {
                name: (1 - val / (val + 1)) * 100 for name, val in obj_dict.items()
            }
            
            solutions.append(OptimizationSolution(
                solution_id=generate_id("sol"),
                solution_rank=rank + 1,
                variable_values=var_dict,
                objective_values=obj_dict,
                constraint_violations=violations,
                feasibility=is_feasible,
                improvement_rates=improvement,
                total_score=float(100 - fitness[idx]),
            ))
        
        return solutions
