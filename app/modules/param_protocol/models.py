"""
参数协议管理 - 数据库模型
"""

from sqlalchemy import Column, BigInteger, Integer, DateTime, String, Text, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from datetime import datetime

from app.core.database import Base


class ParamProtocol(Base):
    """参数协议表 - 对应 solution 版本"""

    __tablename__ = "param_protocols"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(256), nullable=False, index=True, comment="协议名称/版本，如 paramModel V2.2.06")
    description = Column(Text, nullable=True, comment="协议描述")
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.now, onupdate=datetime.now)

    params = relationship("ParamModel", back_populates="protocol", cascade="all, delete-orphan")


class ParamModel(Base):
    """参数定义表 - 参数协议包含的参数，tagid 为唯一标识"""

    __tablename__ = "param_models"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    protocol_id = Column(BigInteger, ForeignKey("param_protocols.id", ondelete="CASCADE"), nullable=False, index=True)
    tagid = Column(String(128), nullable=False, comment="参数唯一标识")
    name = Column(String(256), nullable=False, comment="参数名称")
    parentid = Column(String(128), nullable=True, comment="父模型ID")
    parentname = Column(String(256), nullable=True, comment="父模型名称")
    category = Column(String(32), nullable=False, default="property", comment="property|action")
    datatype = Column(String(32), nullable=False, default="浮点", comment="整数|浮点|布尔")
    param_type = Column(String(64), nullable=True, comment="control_param|env_param|result_param|condition_param|basic_param|equipment_param")
    description = Column(Text, nullable=True, comment="参数描述")
    sort_order = Column(Integer, nullable=False, default=0, comment="排序")

    protocol = relationship("ParamProtocol", back_populates="params")

    __table_args__ = (UniqueConstraint("protocol_id", "tagid", name="uq_param_model_protocol_tagid"),)
