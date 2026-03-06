"""
拓扑配置服务
"""

import os
import re
import json
from typing import Dict, Optional, List, Any
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger(__name__)


class TopologyService:
    """拓扑配置服务"""
    
    def __init__(self):
        self._config: Dict[str, Any] = {}
        self._param_name_map: Dict[str, str] = {}
        self._device_name_map: Dict[str, str] = {}
        self._system_name_map: Dict[str, str] = {}
        self._line_name_map: Dict[str, str] = {}
        self._loaded = False
    
    def load_config(self, config_path: Optional[str] = None) -> bool:
        """
        加载拓扑配置文件
        
        Args:
            config_path: 配置文件路径，默认为 docs/design/tolopy.jsonc
        """
        if config_path is None:
            # 尝试多个可能的路径
            base_paths = [
                Path(__file__).parent.parent.parent.parent,  # app/modules/topology -> project root
                Path.cwd(),
                Path("e:/暖通节能项目/自研模型/Gimo"),
            ]
            
            for base in base_paths:
                config_path = base / "docs" / "design" / "tolopy.jsonc"
                if config_path.exists():
                    break
            else:
                # 如果都没找到，使用默认路径
                config_path = Path("docs/design/tolopy.jsonc")
        
        try:
            logger.info(f"尝试加载拓扑配置: {config_path}")
            
            with open(config_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 移除JSONC注释
            # 移除单行注释 //
            content = re.sub(r'//.*?$', '', content, flags=re.MULTILINE)
            # 移除多行注释 /* */
            content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
            
            self._config = json.loads(content)
            
            # 构建名称映射
            self._build_name_maps()
            self._loaded = True
            
            logger.info(f"拓扑配置已加载: {len(self._param_name_map)}个参数映射")
            return True
            
        except FileNotFoundError:
            logger.warning(f"拓扑配置文件不存在: {config_path}")
            return False
        except json.JSONDecodeError as e:
            logger.error(f"拓扑配置JSON解析失败: {e}")
            return False
        except Exception as e:
            logger.error(f"加载拓扑配置失败: {e}")
            return False
    
    def _build_name_maps(self):
        """构建名称映射"""
        # 参数映射: id -> name
        for param in self._config.get("param", []):
            param_id = param.get("id")
            param_name = param.get("name")
            if param_id and param_name:
                self._param_name_map[param_id] = param_name
        
        # 设备映射
        for device in self._config.get("devices", []):
            device_id = device.get("id")
            device_name = device.get("name")
            if device_id and device_name:
                self._device_name_map[device_id] = device_name
        
        # 系统映射
        for system in self._config.get("systems", []):
            system_id = system.get("id")
            system_name = system.get("name")
            if system_id and system_name:
                self._system_name_map[system_id] = system_name
        
        # 管路映射
        for line in self._config.get("line", []):
            line_id = line.get("id")
            line_name = line.get("name")
            if line_id and line_name:
                self._line_name_map[line_id] = line_name
        
        logger.info(f"映射统计 - 参数:{len(self._param_name_map)}, 设备:{len(self._device_name_map)}, 系统:{len(self._system_name_map)}")
    
    def get_param_name(self, param_id: str) -> str:
        """
        获取参数的中文名称
        
        Args:
            param_id: 参数ID (如 Env_DryBulbTemp)
        
        Returns:
            中文名称 (如 干球温度)，如果没有找到则返回原ID
        """
        if not self._loaded:
            self.load_config()
        return self._param_name_map.get(param_id, param_id)
    
    def get_device_name(self, device_id: str) -> str:
        """获取设备中文名称"""
        if not self._loaded:
            self.load_config()
        return self._device_name_map.get(device_id, device_id)
    
    def get_system_name(self, system_id: str) -> str:
        """获取系统中文名称"""
        if not self._loaded:
            self.load_config()
        return self._system_name_map.get(system_id, system_id)
    
    def get_all_param_names(self) -> Dict[str, str]:
        """获取所有参数名称映射"""
        if not self._loaded:
            self.load_config()
        return self._param_name_map.copy()
    
    def translate_columns(self, columns: List[str]) -> List[str]:
        """
        批量翻译列名
        
        Args:
            columns: 列名列表
        
        Returns:
            翻译后的列名列表
        """
        if not self._loaded:
            self.load_config()
        return [self._param_name_map.get(col, col) for col in columns]
    
    def translate_row(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        翻译行数据的键名
        
        Args:
            row: 原始行数据
        
        Returns:
            键名已翻译的行数据
        """
        if not self._loaded:
            self.load_config()
        
        translated = {}
        for key, value in row.items():
            new_key = self._param_name_map.get(key, key)
            translated[new_key] = value
        return translated
    
    def get_site_info(self) -> Dict[str, str]:
        """获取站点信息"""
        if not self._loaded:
            self.load_config()
        return {
            "site_id": self._config.get("site_id", ""),
            "name": self._config.get("name", ""),
            "version": self._config.get("version", ""),
        }
    
    def get_config(self) -> Dict[str, Any]:
        """获取完整配置"""
        if not self._loaded:
            self.load_config()
        return self._config


# 单例实例
topology_service = TopologyService()
