"""
数据预处理模块 - FastAPI路由
"""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
import json

from app.modules.data_preprocess.schemas import (
    PreprocessOutput,
    PreprocessTaskCreate,
    PreprocessConfig,
    PreprocessEvaluationResult,
)
from app.modules.data_preprocess.service import data_preprocess_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/data-preprocess", tags=["数据预处理模块"])


@router.post("/tasks", response_model=BaseResponse[PreprocessOutput])
async def create_preprocess_task(data: PreprocessTaskCreate):
    """创建预处理任务"""
    try:
        result = await data_preprocess_service.create_task(data)
        return BaseResponse.success(result, "预处理任务创建成功")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks", response_model=BaseResponse[List[PreprocessOutput]])
async def list_preprocess_tasks():
    """获取预处理任务列表"""
    result = await data_preprocess_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[PreprocessOutput])
async def get_preprocess_task(task_id: str):
    """获取预处理任务详情"""
    try:
        result = await data_preprocess_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_preprocess_task(task_id: str):
    """删除预处理任务"""
    try:
        result = await data_preprocess_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/execute", response_model=BaseResponse[PreprocessOutput])
async def execute_preprocess_task(
    task_id: str,
    data: Optional[List[Dict[str, Any]]] = None,
):
    """执行预处理任务（使用JSON数据）"""
    try:
        result = await data_preprocess_service.execute_task(task_id, data=data)
        return BaseResponse.success(result, "预处理任务执行成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/tasks/{task_id}/execute-file", response_model=BaseResponse[PreprocessOutput])
async def execute_preprocess_task_with_file(
    task_id: str,
    file: UploadFile = File(...),
):
    """执行预处理任务（使用上传文件）"""
    try:
        import tempfile
        import os
        
        suffix = os.path.splitext(file.filename)[1] if file.filename else ".csv"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        
        try:
            result = await data_preprocess_service.execute_task(task_id, file_path=tmp_path)
        finally:
            os.unlink(tmp_path)
        
        return BaseResponse.success(result, "预处理任务执行成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks/{task_id}/data", response_model=BaseResponse[List[Dict[str, Any]]])
async def get_processed_data(
    task_id: str,
    data_type: str = "output",
):
    """获取处理后的数据
    data_type: output(处理后数据)/train(训练集)/test(测试集)
    """
    try:
        result = await data_preprocess_service.get_processed_data(task_id, data_type)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/export", response_model=BaseResponse[str])
async def export_processed_data(
    task_id: str,
    output_path: str,
    data_type: str = "output",
):
    """导出处理后的数据"""
    try:
        result = await data_preprocess_service.export_data(task_id, output_path, data_type)
        return BaseResponse.success(result, "数据导出成功")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[PreprocessEvaluationResult])
async def evaluate_preprocess_task(task_id: str):
    """评估预处理任务"""
    try:
        result = await data_preprocess_service.evaluate_task(task_id)
        return BaseResponse.success(result)
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.post("/preview", response_model=BaseResponse[List[Dict[str, Any]]])
async def preview_preprocess(
    data: List[Dict[str, Any]],
    config: Optional[PreprocessConfig] = None,
    limit: int = 10,
):
    """预览预处理结果（不保存任务）"""
    try:
        from app.modules.data_preprocess.processors import (
            DataCleaner,
            DataTransformer,
            FeatureEngineer,
        )
        import pandas as pd
        
        if config is None:
            config = PreprocessConfig()
        
        df = pd.DataFrame(data)
        
        cleaner = DataCleaner(config)
        df = cleaner.clean(df)
        
        feature_engineer = FeatureEngineer(config)
        df = feature_engineer.extract_features(df)
        
        transformer = DataTransformer(config)
        df = transformer.normalize(df)
        
        df = df.fillna(0)
        
        result = df.head(limit).to_dict(orient="records")
        return BaseResponse.success(result)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
