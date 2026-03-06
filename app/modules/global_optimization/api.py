"""
全局优化模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException

from app.modules.global_optimization.schemas import (
    OptimizationOutput,
    OptimizationTaskCreate,
    OptimizationEvaluationResult,
)
from app.modules.global_optimization.service import global_optimization_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/global-optimization", tags=["全局优化模块"])


@router.post("/tasks", response_model=BaseResponse[OptimizationOutput])
async def create_optimization_task(data: OptimizationTaskCreate):
    """创建优化任务"""
    try:
        result = await global_optimization_service.create_task(data)
        return BaseResponse.success(result, "任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[OptimizationOutput]])
async def list_optimization_tasks():
    """获取优化任务列表"""
    result = await global_optimization_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[OptimizationOutput])
async def get_optimization_task(task_id: str):
    """获取优化任务详情"""
    try:
        result = await global_optimization_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_optimization_task(task_id: str):
    """删除优化任务"""
    try:
        result = await global_optimization_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/optimize", response_model=BaseResponse[OptimizationOutput])
async def execute_optimization(
    task_id: str,
    objectives: List[Dict[str, Any]],
    variables: List[Dict[str, Any]],
    constraints: Optional[List[Dict[str, Any]]] = None,
    population_size: int = 50,
):
    """执行优化"""
    try:
        result = await global_optimization_service.execute_optimization(
            task_id, objectives, variables, constraints, population_size
        )
        return BaseResponse.success(result, "优化完成")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/tasks/{task_id}/compare", response_model=BaseResponse[Dict[str, Any]])
async def compare_solutions(
    task_id: str,
    solution_ids: List[str],
):
    """比较优化方案"""
    try:
        result = await global_optimization_service.compare_solutions(task_id, solution_ids)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[OptimizationEvaluationResult])
async def evaluate_optimization(task_id: str):
    """评估优化结果"""
    try:
        result = await global_optimization_service.evaluate_task(task_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
