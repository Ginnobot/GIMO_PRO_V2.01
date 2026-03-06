"""
全局优化模块 - 服务层
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
import time

from app.modules.global_optimization.schemas import (
    OptimizationInput,
    OptimizationOutput,
    OptimizationTaskCreate,
    OptimizationObjective,
    OptimizationVariable,
    OptimizationConstraint,
    OptimizationSolution,
    OptimizationEvaluationResult,
)
from app.modules.global_optimization.algorithms import (
    BaseOptimizer,
    GeneticOptimizer,
    PSOOptimizer,
    LinearOptimizer,
    NonlinearOptimizer,
)
from app.common.enums import OptimizationAlgorithm, TaskStatus
from app.common.utils import generate_task_id
from app.core.logging import get_logger
from app.core.exceptions import NotFoundError, ValidationException

logger = get_logger(__name__)


class OptimizationTask:
    """优化任务"""
    
    def __init__(
        self,
        task_id: str,
        task_name: str,
        algorithm: OptimizationAlgorithm,
        time_horizon_hours: int = 24,
        max_iterations: int = 100,
    ):
        self.task_id = task_id
        self.task_name = task_name
        self.algorithm = algorithm
        self.time_horizon_hours = time_horizon_hours
        self.max_iterations = max_iterations
        
        self.status = TaskStatus.PENDING
        self.output: Optional[OptimizationOutput] = None
        self.created_at = datetime.now()


class GlobalOptimizationService:
    """全局优化服务"""
    
    def __init__(self):
        self.tasks: Dict[str, OptimizationTask] = {}
    
    def _create_optimizer(
        self,
        algorithm: OptimizationAlgorithm,
        objectives: List[OptimizationObjective],
        variables: List[OptimizationVariable],
        constraints: List[OptimizationConstraint],
        max_iterations: int,
        population_size: int,
    ) -> BaseOptimizer:
        """创建优化器"""
        if algorithm == OptimizationAlgorithm.GENETIC_ALGORITHM:
            return GeneticOptimizer(
                objectives, variables, constraints,
                max_iterations=max_iterations,
                population_size=population_size,
            )
        elif algorithm == OptimizationAlgorithm.PARTICLE_SWARM:
            return PSOOptimizer(
                objectives, variables, constraints,
                max_iterations=max_iterations,
                population_size=population_size,
            )
        elif algorithm == OptimizationAlgorithm.LINEAR_PROGRAMMING:
            return LinearOptimizer(
                objectives, variables, constraints,
                max_iterations=max_iterations,
                population_size=population_size,
            )
        elif algorithm in [OptimizationAlgorithm.NONLINEAR_PROGRAMMING, OptimizationAlgorithm.MIXED_INTEGER]:
            return NonlinearOptimizer(
                objectives, variables, constraints,
                max_iterations=max_iterations,
                population_size=population_size,
            )
        else:
            return GeneticOptimizer(
                objectives, variables, constraints,
                max_iterations=max_iterations,
                population_size=population_size,
            )
    
    async def create_task(self, data: OptimizationTaskCreate) -> OptimizationOutput:
        """创建优化任务"""
        task_id = generate_task_id()
        
        task = OptimizationTask(
            task_id=task_id,
            task_name=data.task_name,
            algorithm=data.algorithm,
            time_horizon_hours=data.time_horizon_hours,
            max_iterations=data.max_iterations,
        )
        
        self.tasks[task_id] = task
        logger.info(f"优化任务已创建: {task_id}")
        
        return OptimizationOutput(
            task_id=task_id,
            task_name=data.task_name,
            status=TaskStatus.PENDING,
            algorithm=data.algorithm,
            created_at=task.created_at,
        )
    
    async def execute_optimization(
        self,
        task_id: str,
        objectives: List[Dict[str, Any]],
        variables: List[Dict[str, Any]],
        constraints: Optional[List[Dict[str, Any]]] = None,
        population_size: int = 50,
    ) -> OptimizationOutput:
        """执行优化"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="OptimizationTask")
        
        task.status = TaskStatus.RUNNING
        start_time = time.time()
        
        try:
            obj_list = [OptimizationObjective(**obj) for obj in objectives]
            var_list = [OptimizationVariable(**var) for var in variables]
            const_list = [OptimizationConstraint(**c) for c in constraints] if constraints else []
            
            optimizer = self._create_optimizer(
                task.algorithm,
                obj_list,
                var_list,
                const_list,
                task.max_iterations,
                population_size,
            )
            
            pareto_solutions, optimal_solution = optimizer.optimize()
            
            elapsed_time = time.time() - start_time
            
            output = OptimizationOutput(
                task_id=task_id,
                task_name=task.task_name,
                status=TaskStatus.SUCCESS,
                algorithm=task.algorithm,
                pareto_solutions=pareto_solutions,
                optimal_solution=optimal_solution,
                convergence_history=optimizer.convergence_history,
                optimization_time_seconds=elapsed_time,
                iterations_completed=optimizer.iterations_completed,
                created_at=task.created_at,
            )
            
            task.output = output
            task.status = TaskStatus.SUCCESS
            logger.info(f"优化任务完成: {task_id}, 耗时: {elapsed_time:.2f}秒")
            
            return output
            
        except Exception as e:
            task.status = TaskStatus.FAILED
            logger.error(f"优化任务失败: {task_id}, 错误: {e}")
            raise
    
    async def get_task(self, task_id: str) -> OptimizationOutput:
        """获取任务信息"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="OptimizationTask")
        
        if task.output:
            return task.output
        
        return OptimizationOutput(
            task_id=task_id,
            task_name=task.task_name,
            status=task.status,
            algorithm=task.algorithm,
            created_at=task.created_at,
        )
    
    async def list_tasks(self) -> List[OptimizationOutput]:
        """获取任务列表"""
        return [await self.get_task(t.task_id) for t in self.tasks.values()]
    
    async def delete_task(self, task_id: str) -> bool:
        """删除任务"""
        if task_id not in self.tasks:
            raise NotFoundError(f"任务不存在: {task_id}", resource="OptimizationTask")
        
        del self.tasks[task_id]
        logger.info(f"优化任务已删除: {task_id}")
        return True
    
    async def compare_solutions(
        self,
        task_id: str,
        solution_ids: List[str],
    ) -> Dict[str, Any]:
        """比较多个优化方案"""
        task = self.tasks.get(task_id)
        if not task or not task.output:
            raise NotFoundError(f"任务不存在或未执行: {task_id}", resource="OptimizationTask")
        
        solutions = [
            s for s in task.output.pareto_solutions
            if s.solution_id in solution_ids
        ]
        
        comparison = {
            "solutions": [s.model_dump() for s in solutions],
            "best_by_objective": {},
        }
        
        for sol in solutions:
            for obj_name, obj_value in sol.objective_values.items():
                if obj_name not in comparison["best_by_objective"]:
                    comparison["best_by_objective"][obj_name] = {
                        "solution_id": sol.solution_id,
                        "value": obj_value,
                    }
                elif obj_value < comparison["best_by_objective"][obj_name]["value"]:
                    comparison["best_by_objective"][obj_name] = {
                        "solution_id": sol.solution_id,
                        "value": obj_value,
                    }
        
        return comparison
    
    async def evaluate_task(self, task_id: str) -> OptimizationEvaluationResult:
        """评估优化结果"""
        task = self.tasks.get(task_id)
        if not task:
            raise NotFoundError(f"任务不存在: {task_id}", resource="OptimizationTask")
        
        if not task.output:
            raise ValidationException("任务尚未执行")
        
        output = task.output
        
        if output.optimal_solution:
            avg_obj = sum(output.optimal_solution.objective_values.values()) / len(output.optimal_solution.objective_values)
            objective_improvement = max(0, (1 - avg_obj / 100) * 100)
        else:
            objective_improvement = 0
        
        feasible_count = sum(1 for s in output.pareto_solutions if s.feasibility)
        total_count = len(output.pareto_solutions)
        solution_feasibility = (feasible_count / total_count * 100) if total_count > 0 else 0
        
        pareto_coverage = min(100, len(output.pareto_solutions) * 10)
        
        convergence_speed = (output.iterations_completed / task.max_iterations * 100) if task.max_iterations > 0 else 100
        
        return OptimizationEvaluationResult(
            task_id=task_id,
            objective_improvement=objective_improvement,
            solution_feasibility=solution_feasibility,
            pareto_coverage=pareto_coverage,
            convergence_speed=100 - convergence_speed,
        )


global_optimization_service = GlobalOptimizationService()
