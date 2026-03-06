"""
数据采集模块

包含三个子功能：
1. 协议插件(protocols) - 实时获取采集数据，支持MQTT等协议
2. 数据解析(parser) - 解析数据、计算衍生参数、JSON转表格格式
3. 数据存储(storage) - 逐条存储数据等待后续处理
"""

from app.modules.data_collection.service import DataCollectionService

__all__ = ["DataCollectionService"]
