"""订单数据模型"""

from sqlalchemy import Column, String, DateTime, Integer, Float, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import uuid

from .database import Base


def utc_now():
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class PddOrderModel(Base):
    """拼多多订单模型"""
    __tablename__ = "pdd_orders"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    store_id = Column(String, ForeignKey("stores.id"), nullable=False)
    order_sn = Column(String, unique=True, nullable=False)
    status = Column(String, nullable=False, default="pending")
    product_name = Column(String, nullable=False)
    product_spec = Column(String)
    quantity = Column(Integer, nullable=False)
    sell_price = Column(Float, nullable=False)
    buyer_name = Column(String, nullable=False)
    buyer_phone = Column(String, nullable=False)
    buyer_address = Column(String, nullable=False)
    buyer_remark = Column(Text)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    
    # 关系
    store = relationship("StoreModel", back_populates="orders")
    match = relationship("OrderMatchModel", back_populates="pdd_order", uselist=False, cascade="all, delete-orphan")
    proxy_order = relationship("ProxyOrderModel", back_populates="pdd_order", uselist=False, cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<PddOrder(id={self.id}, order_sn={self.order_sn}, status={self.status})>"


class OrderMatchModel(Base):
    """订单匹配模型"""
    __tablename__ = "order_matches"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    pdd_order_id = Column(String, ForeignKey("pdd_orders.id"), nullable=False)
    source_product_url = Column(String, nullable=False)
    source_platform = Column(String, nullable=False)
    source_price = Column(Float, nullable=False)
    selected_spec = Column(String)
    matched_at = Column(DateTime, default=utc_now)
    
    # 关系
    pdd_order = relationship("PddOrderModel", back_populates="match")
    
    def __repr__(self):
        return f"<OrderMatch(id={self.id}, platform={self.source_platform})>"


class ProxyOrderModel(Base):
    """代下单订单模型"""
    __tablename__ = "proxy_orders"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    pdd_order_id = Column(String, ForeignKey("pdd_orders.id"), nullable=False)
    match_id = Column(String, ForeignKey("order_matches.id"), nullable=False)
    source_platform = Column(String, nullable=False)
    source_order_sn = Column(String)
    source_price = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="pending")
    tracking_number = Column(String)
    tracking_company = Column(String)
    error_message = Column(Text)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    
    # 关系
    pdd_order = relationship("PddOrderModel", back_populates="proxy_order")
    logistics = relationship("LogisticsModel", back_populates="proxy_order", uselist=False, cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ProxyOrder(id={self.id}, status={self.status})>"
