"""
系统配置模块 - FastAPI路由
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException

from app.modules.system_config.schemas import (
    SystemConfig,
    ConfigUpdate,
    User,
    UserCreate,
    LogEntry,
    SystemStatus,
)
from app.modules.system_config.service import system_config_service
from app.common.schemas import BaseResponse
from app.core.exceptions import NotFoundError, ValidationException

router = APIRouter(prefix="/system-config", tags=["系统配置模块"])


@router.get("/configs", response_model=BaseResponse[List[SystemConfig]])
async def list_configs():
    """获取所有系统配置"""
    result = await system_config_service.list_configs()
    return BaseResponse.success(result)


@router.get("/configs/{config_key}", response_model=BaseResponse[SystemConfig])
async def get_config(config_key: str):
    """获取指定配置"""
    try:
        result = await system_config_service.get_config(config_key)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.put("/configs", response_model=BaseResponse[SystemConfig])
async def update_config(update: ConfigUpdate):
    """更新配置"""
    try:
        result = await system_config_service.update_config(update)
        return BaseResponse.success(result, "配置已更新")
    except (NotFoundError, ValidationException) as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.post("/users", response_model=BaseResponse[User])
async def create_user(user_data: UserCreate):
    """创建用户"""
    try:
        result = await system_config_service.create_user(user_data)
        return BaseResponse.success(result, "用户创建成功")
    except ValidationException as e:
        raise HTTPException(status_code=400, detail=e.message)


@router.get("/users", response_model=BaseResponse[List[User]])
async def list_users():
    """获取所有用户"""
    result = await system_config_service.list_users()
    return BaseResponse.success(result)


@router.get("/users/{user_id}", response_model=BaseResponse[User])
async def get_user(user_id: str):
    """获取用户详情"""
    try:
        result = await system_config_service.get_user(user_id)
        return BaseResponse.success(result)
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.delete("/users/{user_id}", response_model=BaseResponse[bool])
async def delete_user(user_id: str):
    """删除用户"""
    try:
        result = await system_config_service.delete_user(user_id)
        return BaseResponse.success(result, "用户已删除")
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)


@router.get("/status", response_model=BaseResponse[SystemStatus])
async def get_system_status():
    """获取系统状态"""
    result = await system_config_service.get_system_status()
    return BaseResponse.success(result)


@router.get("/logs", response_model=BaseResponse[List[LogEntry]])
async def get_recent_logs(
    level: Optional[str] = None,
    module: Optional[str] = None,
    limit: int = 100,
):
    """获取最近日志"""
    result = await system_config_service.get_recent_logs(level, module, limit)
    return BaseResponse.success(result)
