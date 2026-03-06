"""
能效诊断模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException

from app.modules.energy_diagnosis.schemas import (
    EnergyDiagnosisOutput,
    DiagnosisTaskCreate,
    DiagnosisEvaluationResult,
)
from app.modules.energy_diagnosis.service import energy_diagnosis_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/energy-diagnosis", tags=["能效诊断模块"])


@router.post("/tasks", response_model=BaseResponse[EnergyDiagnosisOutput])
async def create_diagnosis_task(data: DiagnosisTaskCreate):
    """创建能效诊断任务"""
    try:
        result = await energy_diagnosis_service.create_task(data)
        return BaseResponse.success(result, "诊断任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[EnergyDiagnosisOutput]])
async def list_diagnosis_tasks():
    """获取诊断任务列表"""
    result = await energy_diagnosis_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{diagnosis_id}", response_model=BaseResponse[EnergyDiagnosisOutput])
async def get_diagnosis_task(diagnosis_id: str):
    """获取诊断任务详情"""
    try:
        result = await energy_diagnosis_service.get_task(diagnosis_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{diagnosis_id}", response_model=BaseResponse[bool])
async def delete_diagnosis_task(diagnosis_id: str):
    """删除诊断任务"""
    try:
        result = await energy_diagnosis_service.delete_task(diagnosis_id)
        return BaseResponse.success(result, "诊断任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{diagnosis_id}/execute", response_model=BaseResponse[EnergyDiagnosisOutput])
async def execute_diagnosis(
    diagnosis_id: str,
    energy_data: List[Dict[str, Any]],
    baseline_data: Optional[List[Dict[str, Any]]] = None,
):
    """执行能效诊断"""
    try:
        result = await energy_diagnosis_service.execute_diagnosis(
            diagnosis_id, energy_data, baseline_data
        )
        return BaseResponse.success(result, "诊断执行成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/tasks/{diagnosis_id}/report", response_model=BaseResponse[str])
async def generate_diagnosis_report(
    diagnosis_id: str,
    output_path: Optional[str] = None,
):
    """生成诊断报告"""
    try:
        result = await energy_diagnosis_service.generate_report(diagnosis_id, output_path)
        return BaseResponse.success(result, "报告生成成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.get("/tasks/{diagnosis_id}/evaluate", response_model=BaseResponse[DiagnosisEvaluationResult])
async def evaluate_diagnosis(diagnosis_id: str):
    """评估诊断结果"""
    try:
        result = await energy_diagnosis_service.evaluate_diagnosis(diagnosis_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
