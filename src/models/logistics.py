"""物流数据模型"""

from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from .database import Base


class LogisticsModel(Base):
    """物流信息模型"""
    __tablename__ = "logistics"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    proxy_order_id = Column(String, ForeignKey("proxy_orders.id"), nullable=False)
    tracking_number = Column(String, nullable=False)
    tracking_company = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    traces = Column(Text)  # JSON格式存储轨迹
    synced_to_pdd = Column(Boolean, default=False)
    sync_error = Column(Text)
    last_sync_at = Column(DateTime)
    
    # 关系
    proxy_order = relationship("ProxyOrderModel", back_populates="logistics")
    
    def __repr__(self):
        return f"<Logistics(id={self.id}, tracking={self.tracking_number})>"
