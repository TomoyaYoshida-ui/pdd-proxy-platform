"""代下单服务 - 订单匹配和代下单操作"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List

from sqlalchemy.orm import Session

from src.models.order import PddOrderModel, OrderMatchModel, ProxyOrderModel
from src.crawlers.base_crawler import SourcePlatform, SourceProduct
from src.services.order_service import OrderStatus


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class ProxyOrderStatus(Enum):
    """代下单订单状态"""
    PENDING = "pending"      # 待下单
    ORDERED = "ordered"      # 已下单
    PAID = "paid"            # 已付款
    SHIPPED = "shipped"      # 已发货
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"        # 失败


@dataclass
class OrderMatch:
    """订单匹配信息"""
    id: str
    pdd_order_id: str
    source_product_url: str
    source_platform: SourcePlatform
    source_price: float
    selected_spec: Optional[str]
    matched_at: datetime


@dataclass
class ProxyOrder:
    """代下单订单"""
    id: str
    pdd_order_id: str
    match_id: str
    source_platform: SourcePlatform
    source_order_sn: Optional[str]
    source_price: float
    status: ProxyOrderStatus
    tracking_number: Optional[str]
    tracking_company: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime


@dataclass
class ShippingAddress:
    """收货地址"""
    name: str
    phone: str
    province: str
    city: str
    district: str
    address: str


@dataclass
class BatchMatchResult:
    """批量匹配结果"""
    success: List[OrderMatch]
    failed: List[dict]  # {"pdd_order_id": str, "error": str}


@dataclass
class BatchOrderResult:
    """批量下单结果"""
    success: List[ProxyOrder]
    failed: List[dict]  # {"match_id": str, "error": str}


class ProxyOrderServiceError(Exception):
    """代下单服务错误基类"""
    pass


class OrderNotFoundError(ProxyOrderServiceError):
    """订单不存在错误"""
    pass


class MatchNotFoundError(ProxyOrderServiceError):
    """匹配不存在错误"""
    pass


class OrderAlreadyMatchedError(ProxyOrderServiceError):
    """订单已匹配错误"""
    pass


class InvalidOrderStatusError(ProxyOrderServiceError):
    """无效订单状态错误"""
    pass


class ProxyOrderService:
    """代下单服务 - 处理订单匹配和代下单操作"""
    
    def __init__(self, session: Session):
        """
        初始化代下单服务
        
        Args:
            session: 数据库会话
        """
        self._session = session

    def _match_model_to_dataclass(self, model: OrderMatchModel) -> OrderMatch:
        """将数据库模型转换为OrderMatch数据类"""
        return OrderMatch(
            id=model.id,
            pdd_order_id=model.pdd_order_id,
            source_product_url=model.source_product_url,
            source_platform=SourcePlatform(model.source_platform),
            source_price=model.source_price,
            selected_spec=model.selected_spec,
            matched_at=model.matched_at,
        )
    
    def _proxy_order_model_to_dataclass(self, model: ProxyOrderModel) -> ProxyOrder:
        """将数据库模型转换为ProxyOrder数据类"""
        return ProxyOrder(
            id=model.id,
            pdd_order_id=model.pdd_order_id,
            match_id=model.match_id,
            source_platform=SourcePlatform(model.source_platform),
            source_order_sn=model.source_order_sn,
            source_price=model.source_price,
            status=ProxyOrderStatus(model.status),
            tracking_number=model.tracking_number,
            tracking_company=model.tracking_company,
            error_message=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    def match_order(
        self,
        pdd_order_id: str,
        source_product: SourceProduct,
        spec: Optional[str] = None
    ) -> OrderMatch:
        """
        为拼多多订单匹配来源商品
        
        Args:
            pdd_order_id: 拼多多订单ID
            source_product: 来源商品信息
            spec: 选择的规格（可选）
            
        Returns:
            OrderMatch: 匹配信息
            
        Raises:
            OrderNotFoundError: 如果订单不存在
            OrderAlreadyMatchedError: 如果订单已匹配
            InvalidOrderStatusError: 如果订单状态不允许匹配
        """
        # 检查订单是否存在
        pdd_order = self._session.query(PddOrderModel).filter_by(id=pdd_order_id).first()
        if not pdd_order:
            raise OrderNotFoundError(f"PDD order not found: {pdd_order_id}")
        
        # 检查订单状态是否允许匹配
        if pdd_order.status not in [OrderStatus.PENDING.value, OrderStatus.MATCHED.value]:
            raise InvalidOrderStatusError(
                f"Order status '{pdd_order.status}' does not allow matching"
            )
        
        # 检查是否已有匹配（如果有则更新）
        existing_match = self._session.query(OrderMatchModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        
        if existing_match:
            # 更新现有匹配
            existing_match.source_product_url = source_product.product_url
            existing_match.source_platform = source_product.platform.value
            existing_match.source_price = source_product.price
            existing_match.selected_spec = spec
            existing_match.matched_at = utc_now()
            self._session.commit()
            return self._match_model_to_dataclass(existing_match)
        
        # 创建新匹配
        match_model = OrderMatchModel(
            id=str(uuid.uuid4()),
            pdd_order_id=pdd_order_id,
            source_product_url=source_product.product_url,
            source_platform=source_product.platform.value,
            source_price=source_product.price,
            selected_spec=spec,
            matched_at=utc_now(),
        )
        
        self._session.add(match_model)
        
        # 更新订单状态为已匹配
        pdd_order.status = OrderStatus.MATCHED.value
        pdd_order.updated_at = utc_now()
        
        self._session.commit()
        
        return self._match_model_to_dataclass(match_model)
    
    def get_match(self, match_id: str) -> OrderMatch:
        """
        获取匹配信息
        
        Args:
            match_id: 匹配ID
            
        Returns:
            OrderMatch: 匹配信息
            
        Raises:
            MatchNotFoundError: 如果匹配不存在
        """
        model = self._session.query(OrderMatchModel).filter_by(id=match_id).first()
        if not model:
            raise MatchNotFoundError(f"Match not found: {match_id}")
        return self._match_model_to_dataclass(model)
    
    def get_match_by_order(self, pdd_order_id: str) -> Optional[OrderMatch]:
        """
        通过订单ID获取匹配信息
        
        Args:
            pdd_order_id: 拼多多订单ID
            
        Returns:
            OrderMatch: 匹配信息，如果不存在则返回None
        """
        model = self._session.query(OrderMatchModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        if not model:
            return None
        return self._match_model_to_dataclass(model)

    def create_proxy_order(
        self,
        match_id: str,
        shipping_address: ShippingAddress
    ) -> ProxyOrder:
        """
        创建代下单订单
        
        Args:
            match_id: 匹配ID
            shipping_address: 收货地址
            
        Returns:
            ProxyOrder: 代下单订单
            
        Raises:
            MatchNotFoundError: 如果匹配不存在
            InvalidOrderStatusError: 如果订单状态不允许下单
        """
        # 获取匹配信息
        match_model = self._session.query(OrderMatchModel).filter_by(id=match_id).first()
        if not match_model:
            raise MatchNotFoundError(f"Match not found: {match_id}")
        
        # 获取拼多多订单
        pdd_order = self._session.query(PddOrderModel).filter_by(
            id=match_model.pdd_order_id
        ).first()
        if not pdd_order:
            raise OrderNotFoundError(f"PDD order not found: {match_model.pdd_order_id}")
        
        # 检查订单状态
        if pdd_order.status != OrderStatus.MATCHED.value:
            raise InvalidOrderStatusError(
                f"Order status '{pdd_order.status}' does not allow proxy ordering"
            )
        
        # 检查是否已有代下单订单
        existing_proxy = self._session.query(ProxyOrderModel).filter_by(
            pdd_order_id=pdd_order.id
        ).first()
        if existing_proxy:
            raise InvalidOrderStatusError("Proxy order already exists for this order")
        
        # 创建代下单订单
        proxy_order_model = ProxyOrderModel(
            id=str(uuid.uuid4()),
            pdd_order_id=pdd_order.id,
            match_id=match_id,
            source_platform=match_model.source_platform,
            source_price=match_model.source_price,
            status=ProxyOrderStatus.PENDING.value,
        )
        
        self._session.add(proxy_order_model)
        
        # 模拟代下单操作（实际需要调用来源平台API）
        # 这里假设下单成功
        try:
            # 实际实现中，这里应该：
            # 1. 调用来源平台API创建订单
            # 2. 填充收货地址
            # 3. 获取来源订单号
            
            # 模拟生成来源订单号
            proxy_order_model.source_order_sn = f"SRC{uuid.uuid4().hex[:12].upper()}"
            proxy_order_model.status = ProxyOrderStatus.ORDERED.value
            
            # 更新拼多多订单状态
            pdd_order.status = OrderStatus.ORDERED.value
            pdd_order.updated_at = utc_now()
            
            self._session.commit()
            
        except Exception as e:
            # 下单失败
            proxy_order_model.status = ProxyOrderStatus.FAILED.value
            proxy_order_model.error_message = str(e)
            self._session.commit()
            raise ProxyOrderServiceError(f"Failed to create proxy order: {e}")
        
        return self._proxy_order_model_to_dataclass(proxy_order_model)
    
    def get_proxy_order(self, pdd_order_id: str) -> Optional[ProxyOrder]:
        """
        获取代下单订单
        
        Args:
            pdd_order_id: 拼多多订单ID
            
        Returns:
            ProxyOrder: 代下单订单，如果不存在则返回None
        """
        model = self._session.query(ProxyOrderModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        if not model:
            return None
        return self._proxy_order_model_to_dataclass(model)
    
    def get_proxy_order_by_id(self, proxy_order_id: str) -> ProxyOrder:
        """
        通过ID获取代下单订单
        
        Args:
            proxy_order_id: 代下单订单ID
            
        Returns:
            ProxyOrder: 代下单订单
            
        Raises:
            OrderNotFoundError: 如果订单不存在
        """
        model = self._session.query(ProxyOrderModel).filter_by(id=proxy_order_id).first()
        if not model:
            raise OrderNotFoundError(f"Proxy order not found: {proxy_order_id}")
        return self._proxy_order_model_to_dataclass(model)
    
    def update_proxy_order_status(
        self,
        proxy_order_id: str,
        status: ProxyOrderStatus,
        source_order_sn: Optional[str] = None,
        tracking_number: Optional[str] = None,
        tracking_company: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> ProxyOrder:
        """
        更新代下单订单状态
        
        Args:
            proxy_order_id: 代下单订单ID
            status: 新状态
            source_order_sn: 来源订单号（可选）
            tracking_number: 物流单号（可选）
            tracking_company: 物流公司（可选）
            error_message: 错误信息（可选）
            
        Returns:
            ProxyOrder: 更新后的代下单订单
            
        Raises:
            OrderNotFoundError: 如果订单不存在
        """
        model = self._session.query(ProxyOrderModel).filter_by(id=proxy_order_id).first()
        if not model:
            raise OrderNotFoundError(f"Proxy order not found: {proxy_order_id}")
        
        model.status = status.value
        model.updated_at = utc_now()
        
        if source_order_sn is not None:
            model.source_order_sn = source_order_sn
        if tracking_number is not None:
            model.tracking_number = tracking_number
        if tracking_company is not None:
            model.tracking_company = tracking_company
        if error_message is not None:
            model.error_message = error_message
        
        # 同步更新拼多多订单状态
        pdd_order = self._session.query(PddOrderModel).filter_by(
            id=model.pdd_order_id
        ).first()
        if pdd_order:
            if status == ProxyOrderStatus.SHIPPED:
                pdd_order.status = OrderStatus.SHIPPED.value
            elif status == ProxyOrderStatus.COMPLETED:
                pdd_order.status = OrderStatus.COMPLETED.value
            pdd_order.updated_at = utc_now()
        
        self._session.commit()
        
        return self._proxy_order_model_to_dataclass(model)

    def batch_match(
        self,
        matches: List[dict]
    ) -> BatchMatchResult:
        """
        批量匹配订单
        
        Args:
            matches: 匹配列表，每项包含:
                - pdd_order_id: 拼多多订单ID
                - source_product: SourceProduct对象
                - spec: 选择的规格（可选）
                
        Returns:
            BatchMatchResult: 批量匹配结果
        """
        success = []
        failed = []
        
        for match_data in matches:
            pdd_order_id = match_data.get("pdd_order_id")
            source_product = match_data.get("source_product")
            spec = match_data.get("spec")
            
            if not pdd_order_id:
                failed.append({
                    "pdd_order_id": pdd_order_id,
                    "error": "Missing pdd_order_id"
                })
                continue
            
            if not source_product:
                failed.append({
                    "pdd_order_id": pdd_order_id,
                    "error": "Missing source_product"
                })
                continue
            
            try:
                order_match = self.match_order(pdd_order_id, source_product, spec)
                success.append(order_match)
            except Exception as e:
                failed.append({
                    "pdd_order_id": pdd_order_id,
                    "error": str(e)
                })
        
        return BatchMatchResult(success=success, failed=failed)
    
    def batch_order(
        self,
        match_ids: List[str],
        shipping_addresses: Optional[dict] = None
    ) -> BatchOrderResult:
        """
        批量代下单
        
        Args:
            match_ids: 匹配ID列表
            shipping_addresses: 收货地址映射 {match_id: ShippingAddress}
                如果不提供，则从拼多多订单中获取
                
        Returns:
            BatchOrderResult: 批量下单结果
        """
        success = []
        failed = []
        
        for match_id in match_ids:
            try:
                # 获取匹配信息
                match_model = self._session.query(OrderMatchModel).filter_by(
                    id=match_id
                ).first()
                if not match_model:
                    failed.append({
                        "match_id": match_id,
                        "error": f"Match not found: {match_id}"
                    })
                    continue
                
                # 获取收货地址
                if shipping_addresses and match_id in shipping_addresses:
                    address = shipping_addresses[match_id]
                else:
                    # 从拼多多订单获取地址
                    pdd_order = self._session.query(PddOrderModel).filter_by(
                        id=match_model.pdd_order_id
                    ).first()
                    if not pdd_order:
                        failed.append({
                            "match_id": match_id,
                            "error": "PDD order not found"
                        })
                        continue
                    
                    # 解析地址（简化处理）
                    address = ShippingAddress(
                        name=pdd_order.buyer_name,
                        phone=pdd_order.buyer_phone,
                        province="",
                        city="",
                        district="",
                        address=pdd_order.buyer_address,
                    )
                
                proxy_order = self.create_proxy_order(match_id, address)
                success.append(proxy_order)
                
            except Exception as e:
                failed.append({
                    "match_id": match_id,
                    "error": str(e)
                })
        
        return BatchOrderResult(success=success, failed=failed)
    
    def cancel_match(self, pdd_order_id: str) -> None:
        """
        取消订单匹配
        
        Args:
            pdd_order_id: 拼多多订单ID
            
        Raises:
            OrderNotFoundError: 如果订单不存在
            InvalidOrderStatusError: 如果订单状态不允许取消匹配
        """
        # 获取订单
        pdd_order = self._session.query(PddOrderModel).filter_by(id=pdd_order_id).first()
        if not pdd_order:
            raise OrderNotFoundError(f"PDD order not found: {pdd_order_id}")
        
        # 检查状态
        if pdd_order.status != OrderStatus.MATCHED.value:
            raise InvalidOrderStatusError(
                f"Cannot cancel match for order with status '{pdd_order.status}'"
            )
        
        # 检查是否有代下单订单
        proxy_order = self._session.query(ProxyOrderModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        if proxy_order:
            raise InvalidOrderStatusError(
                "Cannot cancel match: proxy order already exists"
            )
        
        # 删除匹配
        match_model = self._session.query(OrderMatchModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        if match_model:
            self._session.delete(match_model)
        
        # 更新订单状态
        pdd_order.status = OrderStatus.PENDING.value
        pdd_order.updated_at = utc_now()
        
        self._session.commit()
    
    def list_pending_matches(self) -> List[OrderMatch]:
        """
        获取所有待下单的匹配
        
        Returns:
            List[OrderMatch]: 待下单的匹配列表
        """
        # 获取已匹配但未下单的订单
        matched_orders = self._session.query(PddOrderModel).filter_by(
            status=OrderStatus.MATCHED.value
        ).all()
        
        matches = []
        for order in matched_orders:
            match_model = self._session.query(OrderMatchModel).filter_by(
                pdd_order_id=order.id
            ).first()
            if match_model:
                # 检查是否已有代下单订单
                proxy_order = self._session.query(ProxyOrderModel).filter_by(
                    pdd_order_id=order.id
                ).first()
                if not proxy_order:
                    matches.append(self._match_model_to_dataclass(match_model))
        
        return matches
    
    def list_proxy_orders_by_status(
        self,
        status: ProxyOrderStatus
    ) -> List[ProxyOrder]:
        """
        获取指定状态的代下单订单
        
        Args:
            status: 代下单订单状态
            
        Returns:
            List[ProxyOrder]: 代下单订单列表
        """
        models = self._session.query(ProxyOrderModel).filter_by(
            status=status.value
        ).all()
        return [self._proxy_order_model_to_dataclass(m) for m in models]
