"""
数据采集模块 - FastAPI路由

提供三个子功能的管理接口:
1. 协议插件管理
2. 解析规则管理
3. 存储数据查询
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException

from app.modules.data_collection.schemas import (
    DataSourceConfig,
    CollectionTaskInput,
    CollectionTaskOutput,
    CollectionStatistics,
    CollectionEvaluationResult,
    StoredRecord,
    ParseRule,
    MqttConfig,
)
from app.modules.data_collection.service import data_collection_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/data-collection", tags=["数据采集模块"])


# ==================== 采集任务管理 ====================

@router.post("/tasks", response_model=BaseResponse[CollectionTaskOutput])
async def create_collection_task(task_input: CollectionTaskInput):
    """
    创建采集任务
    
    整合协议插件、数据解析、数据存储三个子功能
    """
    try:
        result = await data_collection_service.create_task(task_input)
        return BaseResponse.success(result, "采集任务创建成功")
    except ValidationException as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.get("/tasks", response_model=BaseResponse[List[CollectionTaskOutput]])
async def list_collection_tasks():
    """获取所有采集任务"""
    result = await data_collection_service.list_tasks()
    return BaseResponse.success(result)


@router.get("/tasks/{task_id}", response_model=BaseResponse[CollectionTaskOutput])
async def get_collection_task(task_id: str):
    """获取采集任务详情"""
    try:
        result = await data_collection_service.get_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/start", response_model=BaseResponse[CollectionTaskOutput])
async def start_collection_task(task_id: str):
    """启动采集任务"""
    try:
        result = await data_collection_service.start_task(task_id)
        return BaseResponse.success(result, "任务已启动")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/stop", response_model=BaseResponse[CollectionTaskOutput])
async def stop_collection_task(task_id: str):
    """停止采集任务"""
    try:
        result = await data_collection_service.stop_task(task_id)
        return BaseResponse.success(result, "任务已停止")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/pause", response_model=BaseResponse[CollectionTaskOutput])
async def pause_collection_task(task_id: str):
    """暂停采集任务"""
    try:
        result = await data_collection_service.pause_task(task_id)
        return BaseResponse.success(result, "任务已暂停")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_collection_task(task_id: str):
    """删除采集任务"""
    try:
        result = await data_collection_service.delete_task(task_id)
        return BaseResponse.success(result, "任务已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


# ==================== 采集数据查询(存储子功能) ====================

@router.get("/tasks/{task_id}/data/pending", response_model=BaseResponse[List[dict]])
async def get_pending_data(
    task_id: str,
    limit: int = 100,
):
    """
    获取待处理数据
    
    返回已采集但尚未被后续流程处理的数据
    """
    try:
        result = await data_collection_service.get_pending_data(task_id, limit)
        return BaseResponse.success([r.model_dump() for r in result])
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.post("/tasks/{task_id}/data/mark-processed", response_model=BaseResponse[int])
async def mark_data_processed(
    task_id: str,
    record_ids: List[str],
):
    """
    标记数据为已处理
    
    后续流程处理完成后调用此接口标记
    """
    try:
        result = await data_collection_service.mark_processed(task_id, record_ids)
        return BaseResponse.success(result, f"已标记{result}条记录")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


# ==================== 统计和评估 ====================

@router.get("/tasks/{task_id}/statistics", response_model=BaseResponse[CollectionStatistics])
async def get_task_statistics(task_id: str):
    """获取任务统计信息"""
    try:
        result = await data_collection_service.get_statistics(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.get("/tasks/{task_id}/evaluate", response_model=BaseResponse[CollectionEvaluationResult])
async def evaluate_task(task_id: str):
    """评估采集任务"""
    try:
        result = await data_collection_service.evaluate_task(task_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


# ==================== 配置示例 ====================

@router.get("/config/example/mqtt", response_model=MqttConfig)
async def get_mqtt_config_example():
    """获取MQTT配置示例"""
    return MqttConfig(
        broker_host="localhost",
        broker_port=1883,
        topics=["energy/+/data", "device/+/status"],
        qos=1,
    )


@router.get("/config/example/parse-rule", response_model=ParseRule)
async def get_parse_rule_example():
    """获取解析规则示例"""
    from app.modules.data_collection.schemas import DerivedParameter
    
    return ParseRule(
        rule_id="rule_001",
        topic_pattern="energy/+/data",
        json_paths={
            "power": "data.power",
            "voltage": "data.voltage",
            "current": "data.current",
            "temperature": "data.temperature",
        },
        data_types={
            "power": "float",
            "voltage": "float",
            "current": "float",
            "temperature": "float",
        },
        derived_params=[
            DerivedParameter(
                name="apparent_power",
                expression="voltage * current",
                unit="VA",
            ),
            DerivedParameter(
                name="power_factor",
                expression="power / (voltage * current)" if "power" else "0",
                unit="",
            ),
        ],
        timestamp_field="timestamp",
        device_id_field="device_id",
    )
