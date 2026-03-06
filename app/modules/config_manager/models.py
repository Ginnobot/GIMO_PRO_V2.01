"""
拓扑配置 - 数据库模型
"""

from sqlalchemy import Column, BigInteger, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from datetime import datetime

from app.core.database import Base


class TopologyConfig(Base):
    """拓扑配置表 - 单行存储完整配置"""

    __tablename__ = "topology_config"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    config_key = Column(String(64), nullable=False, default="main", unique=True)
    data = Column(JSONB, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.now, onupdate=datetime.now)
