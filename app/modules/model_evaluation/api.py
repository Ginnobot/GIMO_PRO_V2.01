"""
模型评估模块 - FastAPI路由
"""

from typing import List, Dict
from fastapi import APIRouter, HTTPException

from app.modules.model_evaluation.schemas import (
    ModuleEvaluation,
    EvaluationComparison,
    EvaluationReport,
    EvaluationRequest,
)
from app.modules.model_evaluation.service import model_evaluation_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/model-evaluation", tags=["模型评估模块"])


@router.post("/evaluate", response_model=BaseResponse[ModuleEvaluation])
async def evaluate_module(request: EvaluationRequest):
    """评估指定模块的任务"""
    try:
        result = await model_evaluation_service.evaluate_module(
            request.module_name, request.task_id
        )
        return BaseResponse.success(result)
    except ValidationException as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/compare", response_model=BaseResponse[EvaluationComparison])
async def compare_evaluations(
    module_name: str,
    task_ids: List[str],
):
    """对比多个任务的评估结果"""
    try:
        result = await model_evaluation_service.compare_evaluations(module_name, task_ids)
        return BaseResponse.success(result)
    except ValidationException as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.post("/reports", response_model=BaseResponse[EvaluationReport])
async def generate_platform_report(
    report_name: str,
    module_task_pairs: List[Dict[str, str]],
):
    """生成平台综合评估报告"""
    try:
        result = await model_evaluation_service.generate_platform_report(
            report_name, module_task_pairs
        )
        return BaseResponse.success(result, "报告生成成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/reports", response_model=BaseResponse[List[EvaluationReport]])
async def list_reports():
    """获取所有评估报告"""
    result = await model_evaluation_service.list_reports()
    return BaseResponse.success(result)


@router.get("/reports/{report_id}", response_model=BaseResponse[EvaluationReport])
async def get_report(report_id: str):
    """获取评估报告详情"""
    try:
        result = await model_evaluation_service.get_report(report_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
