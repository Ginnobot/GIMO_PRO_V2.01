"""
设备性能推理模块 - FastAPI路由
"""

from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException

from app.modules.equipment_performance.schemas import (
    EquipmentPerformanceOutput,
    PerformanceTaskCreate,
    PerformanceEvaluationResult,
)
from app.modules.equipment_performance.service import equipment_performance_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/equipment-performance", tags=["设备性能推理模块"])


@router.post("/tasks", response_model=BaseResponse[EquipmentPerformanceOutput])
async def create_performance_task(data: PerformanceTaskCreate):
    """创建设备性能分析任务"""
    try:
        result = await equipment_performance_service.create_task(data)
        return BaseResponse.success(result, "任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[EquipmentPerformanceOutput]])
async def list_performance_tasks():
    """获取性能分析任务列表"""
    result = await equipment_performance_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[EquipmentPerformanceOutput])
async def get_performance_task(task_id: str):
    """获取性能分析任务详情"""
    try:
        result = await equipment_performance_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_performance_task(task_id: str):
    """删除性能分析任务"""
    try:
        result = await equipment_performance_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/analyze", response_model=BaseResponse[EquipmentPerformanceOutput])
async def execute_performance_analysis(
    task_id: str,
    operation_data: List[Dict[str, Any]],
):
    """执行设备性能分析"""
    try:
        result = await equipment_performance_service.execute_analysis(task_id, operation_data)
        return BaseResponse.success(result, "分析完成")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[PerformanceEvaluationResult])
async def evaluate_performance_analysis(task_id: str):
    """评估性能分析结果"""
    try:
        result = await equipment_performance_service.evaluate_task(task_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
