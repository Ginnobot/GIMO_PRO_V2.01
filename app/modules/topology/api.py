"""
拓扑配置模块 - FastAPI路由
"""

from typing import Dict, List
from fastapi import APIRouter

from app.modules.topology.service import topology_service
from app.common.schemas import BaseResponse

router = APIRouter(prefix="/topology", tags=["拓扑配置"])


@router.get("/param-names", response_model=BaseResponse[Dict[str, str]])
async def get_param_names():
    """获取所有参数ID到中文名称的映射"""
    result = topology_service.get_all_param_names()
    return BaseResponse.success(result)


@router.get("/param-name/{param_id}")
async def get_param_name(param_id: str):
    """获取单个参数的中文名称"""
    name = topology_service.get_param_name(param_id)
    return BaseResponse.success({"id": param_id, "name": name})


@router.post("/translate-columns")
async def translate_columns(columns: List[str]):
    """批量翻译列名为中文"""
    translated = topology_service.translate_columns(columns)
    mapping = {col: trans for col, trans in zip(columns, translated)}
    return BaseResponse.success(mapping)


@router.get("/site-info")
async def get_site_info():
    """获取站点信息"""
    info = topology_service.get_site_info()
    return BaseResponse.success(info)


@router.get("/config")
async def get_full_config():
    """获取完整拓扑配置"""
    config = topology_service.get_config()
    return BaseResponse.success(config)


@router.post("/reload")
async def reload_config():
    """重新加载拓扑配置"""
    topology_service._loaded = False
    success = topology_service.load_config()
    if success:
        return BaseResponse.success({"message": "配置重新加载成功", "param_count": len(topology_service.get_all_param_names())})
    else:
        return BaseResponse.error(message="配置加载失败")
