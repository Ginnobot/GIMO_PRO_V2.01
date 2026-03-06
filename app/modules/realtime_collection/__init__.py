"""
实时数据采集模块 - MQTT实时订阅
"""

from app.modules.realtime_collection.service import realtime_collection_service
from app.modules.realtime_collection.api import router as realtime_collection_router

__all__ = ["realtime_collection_service", "realtime_collection_router"]
