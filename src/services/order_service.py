"""订单服务 - 订单同步、解析和状态管理"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum

from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from src.models.order import PddOrderModel
from src.models.store import StoreModel


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class OrderStatus(Enum):
    """订单状态枚举"""
    PENDING = "pending"      # 待处理
    MATCHED = "matched"      # 已匹配
    ORDERED = "ordered"      # 已下单
    SHIPPED = "shipped"      # 已发货
    COMPLETED = "completed"  # 已完成


# 有效的状态转换路径
VALID_STATUS_TRANSITIONS = {
    OrderStatus.PENDING: [OrderStatus.MATCHED],
    OrderStatus.MATCHED: [OrderStatus.ORDERED, OrderStatus.PENDING],  # 可以取消匹配回到待处理
    OrderStatus.ORDERED: [OrderStatus.SHIPPED, OrderStatus.MATCHED],  # 下单失败可以回到已匹配
    OrderStatus.SHIPPED: [OrderStatus.COMPLETED],
    OrderStatus.COMPLETED: [],  # 完成状态不能再转换
}


@dataclass
class PddOrder:
    """拼多多订单数据类"""
    id: str
    store_id: str
    order_sn: str
    status: OrderStatus
    product_name: str
    product_spec: Optional[str]
    quantity: int
    sell_price: float
    buyer_name: str
    buyer_phone: str
    buyer_address: str
    buyer_remark: Optional[str]
    created_at: datetime
    updated_at: datetime


@dataclass
class OrderFilter:
    """订单筛选条件"""
    store_id: Optional[str] = None
    status: Optional[OrderStatus] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    keyword: Optional[str] = None


@dataclass
class SyncResult:
    """同步结果"""
    total: int
    new_orders: int
    updated_orders: int
    errors: List[str]


class OrderServiceError(Exception):
    """订单服务错误基类"""
    pass


class OrderNotFoundError(OrderServiceError):
    """订单不存在错误"""
    pass


class InvalidStatusTransitionError(OrderServiceError):
    """无效状态转换错误"""
    pass


class OrderValidationError(OrderServiceError):
    """订单验证错误"""
    pass


class OrderService:
    """订单服务 - 处理订单同步、解析和状态管理"""
    
    def __init__(self, session: Session):
        """
        初始化订单服务
        
        Args:
            session: 数据库会话
        """
        self._session = session
    
    def _model_to_order(self, model: PddOrderModel) -> PddOrder:
        """将数据库模型转换为PddOrder数据类"""
        return PddOrder(
            id=model.id,
            store_id=model.store_id,
            order_sn=model.order_sn,
            status=OrderStatus(model.status),
            product_name=model.product_name,
            product_spec=model.product_spec,
            quantity=model.quantity,
            sell_price=model.sell_price,
            buyer_name=model.buyer_name,
            buyer_phone=model.buyer_phone,
            buyer_address=model.buyer_address,
            buyer_remark=model.buyer_remark,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    def _validate_order_data(self, order_data: dict) -> None:
        """验证订单数据"""
        required_fields = [
            "order_sn", "product_name", "quantity", 
            "sell_price", "buyer_name", "buyer_phone", "buyer_address"
        ]
        for field in required_fields:
            if field not in order_data or order_data[field] is None:
                raise OrderValidationError(f"Missing required field: {field}")
        
        if order_data["quantity"] <= 0:
            raise OrderValidationError("Quantity must be positive")
        
        if order_data["sell_price"] <= 0:
            raise OrderValidationError("Sell price must be positive")

    
    def create_order(
        self,
        store_id: str,
        order_sn: str,
        product_name: str,
        quantity: int,
        sell_price: float,
        buyer_name: str,
        buyer_phone: str,
        buyer_address: str,
        product_spec: Optional[str] = None,
        buyer_remark: Optional[str] = None,
        status: OrderStatus = OrderStatus.PENDING,
    ) -> PddOrder:
        """
        创建新订单
        
        Args:
            store_id: 店铺ID
            order_sn: 拼多多订单号
            product_name: 商品名称
            quantity: 数量
            sell_price: 售价
            buyer_name: 买家姓名
            buyer_phone: 买家电话
            buyer_address: 买家地址
            product_spec: 商品规格（可选）
            buyer_remark: 买家备注（可选）
            status: 订单状态（默认待处理）
            
        Returns:
            创建的订单对象
            
        Raises:
            OrderValidationError: 如果验证失败
        """
        order_data = {
            "order_sn": order_sn,
            "product_name": product_name,
            "quantity": quantity,
            "sell_price": sell_price,
            "buyer_name": buyer_name,
            "buyer_phone": buyer_phone,
            "buyer_address": buyer_address,
        }
        self._validate_order_data(order_data)
        
        # 检查订单号是否已存在
        existing = self._session.query(PddOrderModel).filter_by(order_sn=order_sn).first()
        if existing:
            raise OrderValidationError(f"Order with order_sn {order_sn} already exists")
        
        # 创建订单模型
        order_model = PddOrderModel(
            id=str(uuid.uuid4()),
            store_id=store_id,
            order_sn=order_sn,
            status=status.value,
            product_name=product_name,
            product_spec=product_spec,
            quantity=quantity,
            sell_price=sell_price,
            buyer_name=buyer_name,
            buyer_phone=buyer_phone,
            buyer_address=buyer_address,
            buyer_remark=buyer_remark,
        )
        
        self._session.add(order_model)
        self._session.commit()
        
        return self._model_to_order(order_model)
    
    def get_order(self, order_id: str) -> PddOrder:
        """
        获取订单信息
        
        Args:
            order_id: 订单ID
            
        Returns:
            订单对象
            
        Raises:
            OrderNotFoundError: 如果订单不存在
        """
        model = self._session.query(PddOrderModel).filter_by(id=order_id).first()
        if model is None:
            raise OrderNotFoundError(f"Order not found: {order_id}")
        return self._model_to_order(model)
    
    def get_order_by_sn(self, order_sn: str) -> PddOrder:
        """
        通过订单号获取订单
        
        Args:
            order_sn: 拼多多订单号
            
        Returns:
            订单对象
            
        Raises:
            OrderNotFoundError: 如果订单不存在
        """
        model = self._session.query(PddOrderModel).filter_by(order_sn=order_sn).first()
        if model is None:
            raise OrderNotFoundError(f"Order not found with order_sn: {order_sn}")
        return self._model_to_order(model)

    
    def list_orders(
        self,
        filter: Optional[OrderFilter] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[PddOrder], int]:
        """
        获取订单列表（支持筛选和分页）
        
        Args:
            filter: 筛选条件
            page: 页码（从1开始）
            page_size: 每页数量
            
        Returns:
            (订单列表, 总数量)
        """
        query = self._session.query(PddOrderModel)
        
        # 应用筛选条件
        if filter:
            query = self._apply_filter(query, filter)
        
        # 获取总数
        total = query.count()
        
        # 分页
        offset = (page - 1) * page_size
        models = query.order_by(PddOrderModel.created_at.desc()).offset(offset).limit(page_size).all()
        
        orders = [self._model_to_order(m) for m in models]
        return orders, total
    
    def _apply_filter(self, query, filter: OrderFilter):
        """应用筛选条件到查询"""
        conditions = []
        
        if filter.store_id is not None:
            conditions.append(PddOrderModel.store_id == filter.store_id)
        
        if filter.status is not None:
            conditions.append(PddOrderModel.status == filter.status.value)
        
        if filter.start_date is not None:
            conditions.append(PddOrderModel.created_at >= filter.start_date)
        
        if filter.end_date is not None:
            conditions.append(PddOrderModel.created_at <= filter.end_date)
        
        if filter.keyword is not None and filter.keyword.strip():
            keyword = f"%{filter.keyword.strip()}%"
            keyword_condition = or_(
                PddOrderModel.order_sn.like(keyword),
                PddOrderModel.product_name.like(keyword),
                PddOrderModel.buyer_name.like(keyword),
                PddOrderModel.buyer_phone.like(keyword),
            )
            conditions.append(keyword_condition)
        
        if conditions:
            query = query.filter(and_(*conditions))
        
        return query
    
    def filter_orders(self, orders: List[PddOrder], filter: OrderFilter) -> List[PddOrder]:
        """
        在内存中筛选订单列表（用于属性测试）
        
        Args:
            orders: 订单列表
            filter: 筛选条件
            
        Returns:
            筛选后的订单列表
        """
        result = orders
        
        if filter.store_id is not None:
            result = [o for o in result if o.store_id == filter.store_id]
        
        if filter.status is not None:
            result = [o for o in result if o.status == filter.status]
        
        if filter.start_date is not None:
            result = [o for o in result if o.created_at >= filter.start_date]
        
        if filter.end_date is not None:
            result = [o for o in result if o.created_at <= filter.end_date]
        
        if filter.keyword is not None and filter.keyword.strip():
            keyword = filter.keyword.strip().lower()
            result = [
                o for o in result
                if keyword in o.order_sn.lower()
                or keyword in o.product_name.lower()
                or keyword in o.buyer_name.lower()
                or keyword in o.buyer_phone.lower()
            ]
        
        return result

    
    def update_order_status(self, order_id: str, new_status: OrderStatus) -> PddOrder:
        """
        更新订单状态
        
        Args:
            order_id: 订单ID
            new_status: 新状态
            
        Returns:
            更新后的订单对象
            
        Raises:
            OrderNotFoundError: 如果订单不存在
            InvalidStatusTransitionError: 如果状态转换无效
        """
        model = self._session.query(PddOrderModel).filter_by(id=order_id).first()
        if model is None:
            raise OrderNotFoundError(f"Order not found: {order_id}")
        
        current_status = OrderStatus(model.status)
        
        # 验证状态转换是否有效
        if not self.is_valid_status_transition(current_status, new_status):
            raise InvalidStatusTransitionError(
                f"Invalid status transition from {current_status.value} to {new_status.value}"
            )
        
        model.status = new_status.value
        self._session.commit()
        
        return self._model_to_order(model)
    
    @staticmethod
    def is_valid_status_transition(from_status: OrderStatus, to_status: OrderStatus) -> bool:
        """
        检查状态转换是否有效
        
        Args:
            from_status: 当前状态
            to_status: 目标状态
            
        Returns:
            是否有效
        """
        if from_status == to_status:
            return True  # 相同状态允许
        
        valid_targets = VALID_STATUS_TRANSITIONS.get(from_status, [])
        return to_status in valid_targets
    
    @staticmethod
    def get_valid_next_statuses(current_status: OrderStatus) -> List[OrderStatus]:
        """
        获取当前状态可以转换到的有效状态列表
        
        Args:
            current_status: 当前状态
            
        Returns:
            有效的下一状态列表
        """
        return VALID_STATUS_TRANSITIONS.get(current_status, [])
    
    def sync_orders(self, store_id: Optional[str] = None) -> SyncResult:
        """
        同步订单（从拼多多API拉取）
        
        注意：这是一个模拟实现，实际需要调用拼多多API
        
        Args:
            store_id: 店铺ID（可选，不指定则同步所有店铺）
            
        Returns:
            同步结果
        """
        # 获取需要同步的店铺
        if store_id:
            stores = self._session.query(StoreModel).filter_by(id=store_id, status="active").all()
        else:
            stores = self._session.query(StoreModel).filter_by(status="active").all()
        
        total = 0
        new_orders = 0
        updated_orders = 0
        errors = []
        
        for store in stores:
            try:
                # 这里应该调用拼多多API获取订单
                # 目前是模拟实现，实际需要：
                # 1. 使用store的access_token调用拼多多订单API
                # 2. 解析返回的订单数据
                # 3. 创建或更新本地订单
                
                # 模拟：获取该店铺的订单数量
                store_orders = self._session.query(PddOrderModel).filter_by(store_id=store.id).count()
                total += store_orders
                
            except Exception as e:
                errors.append(f"Failed to sync store {store.id}: {str(e)}")
        
        return SyncResult(
            total=total,
            new_orders=new_orders,
            updated_orders=updated_orders,
            errors=errors,
        )

    
    def parse_order_from_api(self, api_data: dict, store_id: str) -> PddOrder:
        """
        从API响应解析订单数据
        
        Args:
            api_data: API返回的订单数据
            store_id: 店铺ID
            
        Returns:
            解析后的订单对象
            
        Raises:
            OrderValidationError: 如果数据格式无效
        """
        try:
            order_sn = api_data.get("order_sn") or api_data.get("orderSn")
            if not order_sn:
                raise OrderValidationError("Missing order_sn in API data")
            
            # 检查订单是否已存在
            existing = self._session.query(PddOrderModel).filter_by(order_sn=order_sn).first()
            if existing:
                # 更新现有订单
                return self._update_order_from_api(existing, api_data)
            
            # 创建新订单
            return self.create_order(
                store_id=store_id,
                order_sn=order_sn,
                product_name=api_data.get("product_name", api_data.get("goodsName", "Unknown")),
                product_spec=api_data.get("product_spec", api_data.get("goodsSpec")),
                quantity=int(api_data.get("quantity", api_data.get("goodsCount", 1))),
                sell_price=float(api_data.get("sell_price", api_data.get("orderAmount", 0))),
                buyer_name=api_data.get("buyer_name", api_data.get("receiverName", "")),
                buyer_phone=api_data.get("buyer_phone", api_data.get("receiverPhone", "")),
                buyer_address=api_data.get("buyer_address", api_data.get("receiverAddress", "")),
                buyer_remark=api_data.get("buyer_remark", api_data.get("buyerMemo")),
            )
        except (KeyError, ValueError, TypeError) as e:
            raise OrderValidationError(f"Failed to parse order data: {str(e)}")
    
    def _update_order_from_api(self, model: PddOrderModel, api_data: dict) -> PddOrder:
        """从API数据更新现有订单"""
        # 只更新可以更新的字段
        if "product_name" in api_data or "goodsName" in api_data:
            model.product_name = api_data.get("product_name", api_data.get("goodsName", model.product_name))
        
        if "product_spec" in api_data or "goodsSpec" in api_data:
            model.product_spec = api_data.get("product_spec", api_data.get("goodsSpec", model.product_spec))
        
        if "buyer_remark" in api_data or "buyerMemo" in api_data:
            model.buyer_remark = api_data.get("buyer_remark", api_data.get("buyerMemo", model.buyer_remark))
        
        self._session.commit()
        return self._model_to_order(model)
    
    def delete_order(self, order_id: str) -> None:
        """
        删除订单
        
        Args:
            order_id: 订单ID
            
        Raises:
            OrderNotFoundError: 如果订单不存在
        """
        model = self._session.query(PddOrderModel).filter_by(id=order_id).first()
        if model is None:
            raise OrderNotFoundError(f"Order not found: {order_id}")
        
        self._session.delete(model)
        self._session.commit()
    
    def get_orders_by_status(self, status: OrderStatus) -> List[PddOrder]:
        """
        获取指定状态的所有订单
        
        Args:
            status: 订单状态
            
        Returns:
            订单列表
        """
        models = self._session.query(PddOrderModel).filter_by(status=status.value).all()
        return [self._model_to_order(m) for m in models]
    
    def get_store_orders(self, store_id: str) -> List[PddOrder]:
        """
        获取指定店铺的所有订单
        
        Args:
            store_id: 店铺ID
            
        Returns:
            订单列表
        """
        models = self._session.query(PddOrderModel).filter_by(store_id=store_id).all()
        return [self._model_to_order(m) for m in models]
    
    def count_orders_by_status(self) -> dict:
        """
        统计各状态订单数量
        
        Returns:
            状态到数量的映射
        """
        result = {}
        for status in OrderStatus:
            count = self._session.query(PddOrderModel).filter_by(status=status.value).count()
            result[status] = count
        return result
