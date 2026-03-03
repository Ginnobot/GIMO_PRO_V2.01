"""
拓扑配置管理 - 数据模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class TopologyItemBase(BaseModel):
    """拓扑对象基类"""
    enabled: bool = Field(True, description="是否启用")


class ConfigListItem(BaseModel):
    """配置列表项（带启用状态）"""
    index: int = Field(0, description="索引")
    enabled: bool = Field(True, description="是否启用")
    data: Dict[str, Any] = Field(default_factory=dict, description="对象数据")


class TopologyConfig(BaseModel):
    """完整拓扑配置"""
    site_id: str = Field("", description="站点ID")
    name: str = Field("", description="名称")
    version: str = Field("", description="版本")
    updatetime: str = Field("", description="更新时间")
    current_scenario: int = Field(0, description="当前场景")
    systems: List[Dict[str, Any]] = Field(default_factory=list)
    line: List[Dict[str, Any]] = Field(default_factory=list)
    devices: List[Dict[str, Any]] = Field(default_factory=list)
    param: List[Dict[str, Any]] = Field(default_factory=list)
    scenarios: List[Dict[str, Any]] = Field(default_factory=list)
