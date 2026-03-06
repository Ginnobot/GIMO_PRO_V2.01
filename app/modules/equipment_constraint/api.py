"""
设备约束推理模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException

from app.modules.equipment_constraint.schemas import (
    ConstraintInferenceOutput,
    ConstraintTaskCreate,
    ConstraintViolation,
    ConstraintEvaluationResult,
)
from app.modules.equipment_constraint.service import equipment_constraint_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/equipment-constraint", tags=["设备约束推理模块"])


@router.post("/tasks", response_model=BaseResponse[ConstraintInferenceOutput])
async def create_constraint_task(data: ConstraintTaskCreate):
    """创建约束推理任务"""
    try:
        result = await equipment_constraint_service.create_task(data)
        return BaseResponse.success(result, "任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[ConstraintInferenceOutput]])
async def list_constraint_tasks():
    """获取约束推理任务列表"""
    result = await equipment_constraint_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[ConstraintInferenceOutput])
async def get_constraint_task(task_id: str):
    """获取约束推理任务详情"""
    try:
        result = await equipment_constraint_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_constraint_task(task_id: str):
    """删除约束推理任务"""
    try:
        result = await equipment_constraint_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/infer", response_model=BaseResponse[ConstraintInferenceOutput])
async def execute_constraint_inference(
    task_id: str,
    operation_data: List[Dict[str, Any]],
    design_specs: Optional[Dict[str, Any]] = None,
):
    """执行约束推理"""
    try:
        result = await equipment_constraint_service.execute_inference(
            task_id, operation_data, design_specs
        )
        return BaseResponse.success(result, "推理完成")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/tasks/{task_id}/validate", response_model=BaseResponse[List[ConstraintViolation]])
async def validate_constraints(
    task_id: str,
    current_data: Dict[str, Any],
):
    """验证当前数据是否符合约束"""
    try:
        result = await equipment_constraint_service.validate_constraints(task_id, current_data)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[ConstraintEvaluationResult])
async def evaluate_constraint_inference(task_id: str):
    """评估约束推理结果"""
    try:
        result = await equipment_constraint_service.evaluate_task(task_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
