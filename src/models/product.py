"""商品数据模型（用于缓存爬取的商品信息）"""

from sqlalchemy import Column, String, DateTime, Float, Integer, Text
from datetime import datetime, timezone
import uuid

from .database import Base


def utc_now():
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class CachedProductModel(Base):
    """缓存的商品信息模型"""
    __tablename__ = "cached_products"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    platform = Column(String, nullable=False)
    product_url = Column(String, nullable=False, unique=True)
    title = Column(String, nullable=False)
    price = Column(Float, nullable=False)
    original_price = Column(Float)
    sales = Column(Integer, default=0)
    shop_name = Column(String)
    shop_rating = Column(Float)
    image_url = Column(String)
    specs = Column(Text)  # JSON格式存储规格
    crawled_at = Column(DateTime, default=utc_now)
    
    def __repr__(self):
        return f"<CachedProduct(id={self.id}, title={self.title[:20]}...)>"
