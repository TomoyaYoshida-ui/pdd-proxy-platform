"""店铺数据模型"""

from sqlalchemy import Column, String, DateTime, Integer, Float
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import uuid

from .database import Base


def utc_now():
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class StoreModel(Base):
    """店铺模型"""
    __tablename__ = "stores"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    access_token_encrypted = Column(String, nullable=False)
    refresh_token_encrypted = Column(String, nullable=False)
    token_expire_at = Column(DateTime, nullable=False)
    status = Column(String, nullable=False, default="active")
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    
    # 关系
    orders = relationship("PddOrderModel", back_populates="store", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Store(id={self.id}, name={self.name}, status={self.status})>"
