"""店铺服务 - 店铺管理和Token处理"""

import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, List
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from src.models.store import StoreModel
from src.models.order import PddOrderModel
from src.services.security_service import SecurityService


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class StoreStatus(Enum):
    """店铺状态枚举"""
    ACTIVE = "active"
    EXPIRED = "expired"
    ERROR = "error"


@dataclass
class Store:
    """店铺数据类"""
    id: str
    name: str
    access_token: str
    refresh_token: str
    token_expire_at: datetime
    status: StoreStatus
    created_at: datetime
    updated_at: datetime


@dataclass
class StoreStats:
    """店铺统计数据类"""
    store_id: str
    total_orders: int
    pending_orders: int
    completed_orders: int
    total_revenue: float
    total_profit: float


class StoreServiceError(Exception):
    """店铺服务错误基类"""
    pass


class StoreNotFoundError(StoreServiceError):
    """店铺不存在错误"""
    pass


class StoreValidationError(StoreServiceError):
    """店铺验证错误"""
    pass


class TokenExpiredError(StoreServiceError):
    """Token过期错误"""
    pass


class StoreService:
    """店铺服务 - 处理店铺CRUD和Token管理"""
    
    def __init__(self, session: Session, security_service: SecurityService):
        """
        初始化店铺服务
        
        Args:
            session: 数据库会话
            security_service: 安全服务（用于加密/解密Token）
        """
        self._session = session
        self._security = security_service
    
    def _model_to_store(self, model: StoreModel) -> Store:
        """将数据库模型转换为Store数据类"""
        # 解密Token
        access_token = self._security.decrypt(model.access_token_encrypted)
        refresh_token = self._security.decrypt(model.refresh_token_encrypted)
        
        return Store(
            id=model.id,
            name=model.name,
            access_token=access_token,
            refresh_token=refresh_token,
            token_expire_at=model.token_expire_at,
            status=StoreStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    def add_store(
        self,
        name: str,
        access_token: str,
        refresh_token: str,
        token_expire_at: datetime,
    ) -> Store:
        """
        添加新店铺
        
        Args:
            name: 店铺名称
            access_token: 访问令牌
            refresh_token: 刷新令牌
            token_expire_at: Token过期时间
            
        Returns:
            创建的店铺对象
            
        Raises:
            StoreValidationError: 如果验证失败
        """
        # 验证输入
        if not name or not name.strip():
            raise StoreValidationError("Store name cannot be empty")
        if not access_token:
            raise StoreValidationError("Access token cannot be empty")
        if not refresh_token:
            raise StoreValidationError("Refresh token cannot be empty")
        
        # 加密Token
        access_token_encrypted = self._security.encrypt(access_token)
        refresh_token_encrypted = self._security.encrypt(refresh_token)
        
        # 创建店铺模型
        store_model = StoreModel(
            id=str(uuid.uuid4()),
            name=name.strip(),
            access_token_encrypted=access_token_encrypted,
            refresh_token_encrypted=refresh_token_encrypted,
            token_expire_at=token_expire_at,
            status=StoreStatus.ACTIVE.value,
        )
        
        try:
            self._session.add(store_model)
            self._session.commit()
        except IntegrityError as e:
            self._session.rollback()
            raise StoreValidationError(f"Failed to add store: {e}")
        
        return self._model_to_store(store_model)
    
    def get_store(self, store_id: str) -> Store:
        """
        获取店铺信息
        
        Args:
            store_id: 店铺ID
            
        Returns:
            店铺对象
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        model = self._session.query(StoreModel).filter_by(id=store_id).first()
        if model is None:
            raise StoreNotFoundError(f"Store not found: {store_id}")
        return self._model_to_store(model)
    
    def list_stores(self) -> List[Store]:
        """
        获取所有店铺列表
        
        Returns:
            店铺列表
        """
        models = self._session.query(StoreModel).order_by(StoreModel.created_at.desc()).all()
        return [self._model_to_store(m) for m in models]
    
    def update_store(
        self,
        store_id: str,
        name: Optional[str] = None,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        token_expire_at: Optional[datetime] = None,
        status: Optional[StoreStatus] = None,
    ) -> Store:
        """
        更新店铺信息
        
        Args:
            store_id: 店铺ID
            name: 新店铺名称（可选）
            access_token: 新访问令牌（可选）
            refresh_token: 新刷新令牌（可选）
            token_expire_at: 新Token过期时间（可选）
            status: 新状态（可选）
            
        Returns:
            更新后的店铺对象
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
            StoreValidationError: 如果验证失败
        """
        model = self._session.query(StoreModel).filter_by(id=store_id).first()
        if model is None:
            raise StoreNotFoundError(f"Store not found: {store_id}")
        
        if name is not None:
            if not name.strip():
                raise StoreValidationError("Store name cannot be empty")
            model.name = name.strip()
        
        if access_token is not None:
            model.access_token_encrypted = self._security.encrypt(access_token)
        
        if refresh_token is not None:
            model.refresh_token_encrypted = self._security.encrypt(refresh_token)
        
        if token_expire_at is not None:
            model.token_expire_at = token_expire_at
        
        if status is not None:
            model.status = status.value
        
        self._session.commit()
        return self._model_to_store(model)
    
    def remove_store(self, store_id: str) -> None:
        """
        删除店铺
        
        Args:
            store_id: 店铺ID
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        model = self._session.query(StoreModel).filter_by(id=store_id).first()
        if model is None:
            raise StoreNotFoundError(f"Store not found: {store_id}")
        
        self._session.delete(model)
        self._session.commit()
    
    def refresh_token(self, store_id: str, new_access_token: str, new_refresh_token: str, new_expire_at: datetime) -> Store:
        """
        刷新店铺Token
        
        Args:
            store_id: 店铺ID
            new_access_token: 新访问令牌
            new_refresh_token: 新刷新令牌
            new_expire_at: 新过期时间
            
        Returns:
            更新后的店铺对象
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        return self.update_store(
            store_id=store_id,
            access_token=new_access_token,
            refresh_token=new_refresh_token,
            token_expire_at=new_expire_at,
            status=StoreStatus.ACTIVE,
        )
    
    def validate_connection(self, store_id: str) -> bool:
        """
        验证店铺连接有效性
        
        检查Token是否过期，如果过期则更新状态
        
        Args:
            store_id: 店铺ID
            
        Returns:
            连接是否有效
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        model = self._session.query(StoreModel).filter_by(id=store_id).first()
        if model is None:
            raise StoreNotFoundError(f"Store not found: {store_id}")
        
        # 检查Token是否过期
        token_expire_at = model.token_expire_at
        if token_expire_at.tzinfo is None:
            token_expire_at = token_expire_at.replace(tzinfo=timezone.utc)
        
        if utc_now() >= token_expire_at:
            # Token已过期，更新状态
            model.status = StoreStatus.EXPIRED.value
            self._session.commit()
            return False
        
        # Token有效，确保状态为active
        if model.status != StoreStatus.ACTIVE.value:
            model.status = StoreStatus.ACTIVE.value
            self._session.commit()
        
        return True
    
    def get_store_stats(self, store_id: str) -> StoreStats:
        """
        获取店铺统计信息
        
        Args:
            store_id: 店铺ID
            
        Returns:
            店铺统计数据
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        model = self._session.query(StoreModel).filter_by(id=store_id).first()
        if model is None:
            raise StoreNotFoundError(f"Store not found: {store_id}")
        
        # 查询订单统计
        orders = self._session.query(PddOrderModel).filter_by(store_id=store_id).all()
        
        total_orders = len(orders)
        pending_orders = sum(1 for o in orders if o.status == "pending")
        completed_orders = sum(1 for o in orders if o.status == "completed")
        total_revenue = sum(o.sell_price * o.quantity for o in orders)
        
        # 利润计算需要关联代下单信息，这里暂时返回0
        # 实际利润 = 销售额 - 采购成本
        total_profit = 0.0
        
        return StoreStats(
            store_id=store_id,
            total_orders=total_orders,
            pending_orders=pending_orders,
            completed_orders=completed_orders,
            total_revenue=total_revenue,
            total_profit=total_profit,
        )
    
    def check_expiring_stores(self, days_before: int = 3) -> List[Store]:
        """
        检查即将过期的店铺
        
        Args:
            days_before: 提前多少天提醒
            
        Returns:
            即将过期的店铺列表
        """
        threshold = utc_now() + timedelta(days=days_before)
        
        models = self._session.query(StoreModel).filter(
            StoreModel.token_expire_at <= threshold,
            StoreModel.status == StoreStatus.ACTIVE.value,
        ).all()
        
        return [self._model_to_store(m) for m in models]
    
    def mark_store_error(self, store_id: str, error_message: Optional[str] = None) -> Store:
        """
        标记店铺为错误状态
        
        Args:
            store_id: 店铺ID
            error_message: 错误信息（可选，用于日志）
            
        Returns:
            更新后的店铺对象
            
        Raises:
            StoreNotFoundError: 如果店铺不存在
        """
        return self.update_store(store_id=store_id, status=StoreStatus.ERROR)
