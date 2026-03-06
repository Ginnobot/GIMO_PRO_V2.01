"""
实时数据采集 - 数据库模型
"""

from sqlalchemy import Column, BigInteger, DateTime, String, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import Base


class RealtimeCollectionRecord(Base):
    """实时数据采集记录表"""

    __tablename__ = "realtime_collection_records"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    receive_time = Column(DateTime(timezone=True), nullable=False, index=True)
    topic = Column(String(512), nullable=False, default="")
    data = Column(JSONB, nullable=False)  # 完整记录 JSON，含 site_id、timestamp、param 等动态字段
