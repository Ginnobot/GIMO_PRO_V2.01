"""
负荷预测模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException

from app.modules.load_prediction.schemas import (
    PredictionOutput,
    TrainTaskCreate,
    PredictRequest,
    PredictionEvaluationResult,
)
from app.modules.load_prediction.service import load_prediction_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException, ModelError

router = APIRouter(prefix="/load-prediction", tags=["负荷预测模块"])


@router.post("/tasks", response_model=BaseResponse[PredictionOutput])
async def create_prediction_task(data: TrainTaskCreate):
    """创建预测任务"""
    try:
        result = await load_prediction_service.create_task(data)
        return BaseResponse.success(result, "预测任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[PredictionOutput]])
async def list_prediction_tasks():
    """获取预测任务列表"""
    result = await load_prediction_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[PredictionOutput])
async def get_prediction_task(task_id: str):
    """获取预测任务详情"""
    try:
        result = await load_prediction_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_prediction_task(task_id: str):
    """删除预测任务"""
    try:
        result = await load_prediction_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/train", response_model=BaseResponse[PredictionOutput])
async def train_model(
    task_id: str,
    training_data: List[Dict[str, Any]],
    target_column: str = "load",
):
    """训练预测模型"""
    try:
        result = await load_prediction_service.train_model(task_id, training_data, target_column)
        return BaseResponse.success(result, "模型训练成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except ModelError as e:
        raise HTTPException(status_code=500, detail=e.message)


@router.post("/tasks/{task_id}/predict", response_model=BaseResponse[PredictionOutput])
async def make_prediction(
    task_id: str,
    prediction_steps: int = 24,
    input_data: Optional[List[Dict[str, Any]]] = None,
):
    """执行预测"""
    try:
        result = await load_prediction_service.predict(task_id, prediction_steps, input_data)
        return BaseResponse.success(result, "预测完成")
    except (NotFoundError, ModelError) as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.post("/tasks/{task_id}/load", response_model=BaseResponse[PredictionOutput])
async def load_model(task_id: str, model_path: str):
    """加载已有模型"""
    try:
        result = await load_prediction_service.load_model(task_id, model_path)
        return BaseResponse.success(result, "模型加载成功")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[PredictionEvaluationResult])
async def evaluate_model(task_id: str):
    """评估预测模型"""
    try:
        result = await load_prediction_service.evaluate_model(task_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
