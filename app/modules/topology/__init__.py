"""
拓扑配置模块

功能:
- 加载机房拓扑配置文件
- 提供参数ID到中文名称的映射
- 设备和系统信息管理
"""

from app.modules.topology.service import TopologyService, topology_service

__all__ = ["TopologyService", "topology_service"]
