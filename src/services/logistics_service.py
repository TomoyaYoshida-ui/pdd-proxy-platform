"""物流服务 - 物流信息获取和同步"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List

from sqlalchemy.orm import Session

from src.models.logistics import LogisticsModel
from src.models.order import ProxyOrderModel, PddOrderModel
from src.services.proxy_order_service import ProxyOrderStatus
from src.services.order_service import OrderStatus


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class LogisticsStatus(Enum):
    """物流状态"""
    PENDING = "pending"        # 待发货
    SHIPPED = "shipped"        # 已发货
    IN_TRANSIT = "in_transit"  # 运输中
    DELIVERED = "delivered"    # 已签收
    EXCEPTION = "exception"    # 异常


@dataclass
class LogisticsTrace:
    """物流轨迹"""
    time: datetime
    status: str
    location: Optional[str] = None


@dataclass
class LogisticsInfo:
    """物流信息"""
    id: str
    proxy_order_id: str
    tracking_number: str
    tracking_company: str
    status: LogisticsStatus
    traces: List[LogisticsTrace] = field(default_factory=list)
    synced_to_pdd: bool = False
    sync_error: Optional[str] = None
    last_sync_at: Optional[datetime] = None


@dataclass
class SyncToPddResult:
    """同步到拼多多结果"""
    success: bool
    error: Optional[str] = None


@dataclass
class BatchSyncResult:
    """批量同步结果"""
    success: List[str]  # 成功的logistics_id列表
    failed: List[dict]  # {"logistics_id": str, "error": str}


class LogisticsServiceError(Exception):
    """物流服务错误基类"""
    pass


class LogisticsNotFoundError(LogisticsServiceError):
    """物流信息不存在错误"""
    pass


class ProxyOrderNotFoundError(LogisticsServiceError):
    """代下单订单不存在错误"""
    pass


class LogisticsAlreadyExistsError(LogisticsServiceError):
    """物流信息已存在错误"""
    pass


class LogisticsService:
    """物流服务 - 处理物流信息获取和同步"""
    
    def __init__(self, session: Session):
        """
        初始化物流服务
        
        Args:
            session: 数据库会话
        """
        self._session = session

    def _traces_to_json(self, traces: List[LogisticsTrace]) -> str:
        """将物流轨迹转换为JSON字符串"""
        trace_list = []
        for trace in traces:
            trace_dict = {
                "time": trace.time.isoformat(),
                "status": trace.status,
            }
            if trace.location:
                trace_dict["location"] = trace.location
            trace_list.append(trace_dict)
        return json.dumps(trace_list, ensure_ascii=False)
    
    def _json_to_traces(self, json_str: Optional[str]) -> List[LogisticsTrace]:
        """将JSON字符串转换为物流轨迹列表"""
        if not json_str:
            return []
        try:
            trace_list = json.loads(json_str)
            traces = []
            for trace_dict in trace_list:
                time_str = trace_dict.get("time")
                if time_str:
                    time = datetime.fromisoformat(time_str)
                else:
                    time = utc_now()
                traces.append(LogisticsTrace(
                    time=time,
                    status=trace_dict.get("status", ""),
                    location=trace_dict.get("location"),
                ))
            return traces
        except (json.JSONDecodeError, KeyError, ValueError):
            return []
    
    def _model_to_dataclass(self, model: LogisticsModel) -> LogisticsInfo:
        """将数据库模型转换为LogisticsInfo数据类"""
        return LogisticsInfo(
            id=model.id,
            proxy_order_id=model.proxy_order_id,
            tracking_number=model.tracking_number,
            tracking_company=model.tracking_company,
            status=LogisticsStatus(model.status),
            traces=self._json_to_traces(model.traces),
            synced_to_pdd=model.synced_to_pdd,
            sync_error=model.sync_error,
            last_sync_at=model.last_sync_at,
        )

    def fetch_logistics(self, proxy_order_id: str) -> LogisticsInfo:
        """
        获取物流信息（从来源平台获取）
        
        Args:
            proxy_order_id: 代下单订单ID
            
        Returns:
            LogisticsInfo: 物流信息
            
        Raises:
            ProxyOrderNotFoundError: 如果代下单订单不存在
        """
        # 检查代下单订单是否存在
        proxy_order = self._session.query(ProxyOrderModel).filter_by(
            id=proxy_order_id
        ).first()
        if not proxy_order:
            raise ProxyOrderNotFoundError(f"Proxy order not found: {proxy_order_id}")
        
        # 检查是否已有物流信息
        existing = self._session.query(LogisticsModel).filter_by(
            proxy_order_id=proxy_order_id
        ).first()
        
        if existing:
            # 更新现有物流信息（模拟从来源平台获取最新信息）
            return self._update_logistics_from_source(existing, proxy_order)
        
        # 创建新的物流信息
        return self._create_logistics_from_source(proxy_order)
    
    def _create_logistics_from_source(self, proxy_order: ProxyOrderModel) -> LogisticsInfo:
        """从来源平台创建物流信息"""
        # 检查代下单订单是否有物流单号
        if not proxy_order.tracking_number or not proxy_order.tracking_company:
            # 模拟从来源平台获取物流信息
            # 实际实现中，这里应该调用来源平台API
            tracking_number = f"SF{uuid.uuid4().hex[:12].upper()}"
            tracking_company = "顺丰速运"
            
            # 更新代下单订单的物流信息
            proxy_order.tracking_number = tracking_number
            proxy_order.tracking_company = tracking_company
        else:
            tracking_number = proxy_order.tracking_number
            tracking_company = proxy_order.tracking_company
        
        # 创建物流记录
        logistics_model = LogisticsModel(
            id=str(uuid.uuid4()),
            proxy_order_id=proxy_order.id,
            tracking_number=tracking_number,
            tracking_company=tracking_company,
            status=LogisticsStatus.SHIPPED.value,
            traces=self._traces_to_json([
                LogisticsTrace(
                    time=utc_now(),
                    status="已发货",
                    location="发货地",
                )
            ]),
            synced_to_pdd=False,
        )
        
        self._session.add(logistics_model)
        self._session.commit()
        
        return self._model_to_dataclass(logistics_model)
    
    def _update_logistics_from_source(
        self,
        logistics: LogisticsModel,
        proxy_order: ProxyOrderModel
    ) -> LogisticsInfo:
        """从来源平台更新物流信息"""
        # 模拟从来源平台获取最新物流轨迹
        # 实际实现中，这里应该调用物流查询API
        
        existing_traces = self._json_to_traces(logistics.traces)
        
        # 模拟添加新的轨迹（如果状态允许）
        if logistics.status not in [LogisticsStatus.DELIVERED.value, LogisticsStatus.EXCEPTION.value]:
            # 模拟物流更新
            new_trace = LogisticsTrace(
                time=utc_now(),
                status="运输中",
                location="中转站",
            )
            existing_traces.append(new_trace)
            logistics.traces = self._traces_to_json(existing_traces)
            logistics.status = LogisticsStatus.IN_TRANSIT.value
            self._session.commit()
        
        return self._model_to_dataclass(logistics)

    def sync_to_pdd(self, logistics_id: str) -> SyncToPddResult:
        """
        将物流信息同步到拼多多
        
        Args:
            logistics_id: 物流信息ID
            
        Returns:
            SyncToPddResult: 同步结果
            
        Raises:
            LogisticsNotFoundError: 如果物流信息不存在
        """
        # 获取物流信息
        logistics = self._session.query(LogisticsModel).filter_by(id=logistics_id).first()
        if not logistics:
            raise LogisticsNotFoundError(f"Logistics not found: {logistics_id}")
        
        # 获取代下单订单
        proxy_order = self._session.query(ProxyOrderModel).filter_by(
            id=logistics.proxy_order_id
        ).first()
        if not proxy_order:
            error_msg = f"Proxy order not found: {logistics.proxy_order_id}"
            logistics.sync_error = error_msg
            logistics.last_sync_at = utc_now()
            self._session.commit()
            return SyncToPddResult(success=False, error=error_msg)
        
        # 获取拼多多订单
        pdd_order = self._session.query(PddOrderModel).filter_by(
            id=proxy_order.pdd_order_id
        ).first()
        if not pdd_order:
            error_msg = f"PDD order not found: {proxy_order.pdd_order_id}"
            logistics.sync_error = error_msg
            logistics.last_sync_at = utc_now()
            self._session.commit()
            return SyncToPddResult(success=False, error=error_msg)
        
        try:
            # 模拟调用拼多多API同步物流信息
            # 实际实现中，这里应该调用拼多多开放平台API
            # pdd.logistics.online.send 或类似接口
            
            # 模拟同步成功
            logistics.synced_to_pdd = True
            logistics.sync_error = None
            logistics.last_sync_at = utc_now()
            
            # 更新代下单订单状态
            proxy_order.status = ProxyOrderStatus.SHIPPED.value
            proxy_order.updated_at = utc_now()
            
            # 更新拼多多订单状态
            pdd_order.status = OrderStatus.SHIPPED.value
            pdd_order.updated_at = utc_now()
            
            self._session.commit()
            
            return SyncToPddResult(success=True)
            
        except Exception as e:
            # 同步失败
            error_msg = str(e)
            logistics.synced_to_pdd = False
            logistics.sync_error = error_msg
            logistics.last_sync_at = utc_now()
            self._session.commit()
            
            return SyncToPddResult(success=False, error=error_msg)
    
    def batch_sync_to_pdd(self, logistics_ids: List[str]) -> BatchSyncResult:
        """
        批量同步物流信息到拼多多
        
        Args:
            logistics_ids: 物流信息ID列表
            
        Returns:
            BatchSyncResult: 批量同步结果
        """
        success = []
        failed = []
        
        for logistics_id in logistics_ids:
            try:
                result = self.sync_to_pdd(logistics_id)
                if result.success:
                    success.append(logistics_id)
                else:
                    failed.append({
                        "logistics_id": logistics_id,
                        "error": result.error or "Unknown error"
                    })
            except LogisticsNotFoundError as e:
                failed.append({
                    "logistics_id": logistics_id,
                    "error": str(e)
                })
            except Exception as e:
                failed.append({
                    "logistics_id": logistics_id,
                    "error": str(e)
                })
        
        return BatchSyncResult(success=success, failed=failed)
    
    def get_logistics_info(self, pdd_order_id: str) -> Optional[LogisticsInfo]:
        """
        通过拼多多订单ID获取物流信息
        
        Args:
            pdd_order_id: 拼多多订单ID
            
        Returns:
            LogisticsInfo: 物流信息，如果不存在则返回None
        """
        # 获取代下单订单
        proxy_order = self._session.query(ProxyOrderModel).filter_by(
            pdd_order_id=pdd_order_id
        ).first()
        if not proxy_order:
            return None
        
        # 获取物流信息
        logistics = self._session.query(LogisticsModel).filter_by(
            proxy_order_id=proxy_order.id
        ).first()
        if not logistics:
            return None
        
        return self._model_to_dataclass(logistics)
    
    def get_logistics_by_id(self, logistics_id: str) -> LogisticsInfo:
        """
        通过ID获取物流信息
        
        Args:
            logistics_id: 物流信息ID
            
        Returns:
            LogisticsInfo: 物流信息
            
        Raises:
            LogisticsNotFoundError: 如果物流信息不存在
        """
        logistics = self._session.query(LogisticsModel).filter_by(id=logistics_id).first()
        if not logistics:
            raise LogisticsNotFoundError(f"Logistics not found: {logistics_id}")
        return self._model_to_dataclass(logistics)
    
    def retry_sync(self, logistics_id: str) -> SyncToPddResult:
        """
        重试同步物流信息到拼多多
        
        Args:
            logistics_id: 物流信息ID
            
        Returns:
            SyncToPddResult: 同步结果
        """
        # 重试就是再次调用sync_to_pdd
        return self.sync_to_pdd(logistics_id)

    def update_logistics_status(
        self,
        logistics_id: str,
        status: LogisticsStatus,
        traces: Optional[List[LogisticsTrace]] = None
    ) -> LogisticsInfo:
        """
        更新物流状态
        
        Args:
            logistics_id: 物流信息ID
            status: 新状态
            traces: 新的物流轨迹（可选，如果提供则追加）
            
        Returns:
            LogisticsInfo: 更新后的物流信息
            
        Raises:
            LogisticsNotFoundError: 如果物流信息不存在
        """
        logistics = self._session.query(LogisticsModel).filter_by(id=logistics_id).first()
        if not logistics:
            raise LogisticsNotFoundError(f"Logistics not found: {logistics_id}")
        
        logistics.status = status.value
        
        if traces:
            existing_traces = self._json_to_traces(logistics.traces)
            existing_traces.extend(traces)
            logistics.traces = self._traces_to_json(existing_traces)
        
        self._session.commit()
        
        return self._model_to_dataclass(logistics)
    
    def list_pending_sync(self) -> List[LogisticsInfo]:
        """
        获取所有待同步的物流信息
        
        Returns:
            List[LogisticsInfo]: 待同步的物流信息列表
        """
        logistics_list = self._session.query(LogisticsModel).filter_by(
            synced_to_pdd=False
        ).all()
        return [self._model_to_dataclass(l) for l in logistics_list]
    
    def list_failed_sync(self) -> List[LogisticsInfo]:
        """
        获取所有同步失败的物流信息
        
        Returns:
            List[LogisticsInfo]: 同步失败的物流信息列表
        """
        logistics_list = self._session.query(LogisticsModel).filter(
            LogisticsModel.synced_to_pdd == False,
            LogisticsModel.sync_error != None
        ).all()
        return [self._model_to_dataclass(l) for l in logistics_list]
    
    def create_logistics(
        self,
        proxy_order_id: str,
        tracking_number: str,
        tracking_company: str,
        status: LogisticsStatus = LogisticsStatus.SHIPPED,
        traces: Optional[List[LogisticsTrace]] = None
    ) -> LogisticsInfo:
        """
        手动创建物流信息
        
        Args:
            proxy_order_id: 代下单订单ID
            tracking_number: 物流单号
            tracking_company: 物流公司
            status: 物流状态
            traces: 物流轨迹
            
        Returns:
            LogisticsInfo: 创建的物流信息
            
        Raises:
            ProxyOrderNotFoundError: 如果代下单订单不存在
            LogisticsAlreadyExistsError: 如果物流信息已存在
        """
        # 检查代下单订单是否存在
        proxy_order = self._session.query(ProxyOrderModel).filter_by(
            id=proxy_order_id
        ).first()
        if not proxy_order:
            raise ProxyOrderNotFoundError(f"Proxy order not found: {proxy_order_id}")
        
        # 检查是否已有物流信息
        existing = self._session.query(LogisticsModel).filter_by(
            proxy_order_id=proxy_order_id
        ).first()
        if existing:
            raise LogisticsAlreadyExistsError(
                f"Logistics already exists for proxy order: {proxy_order_id}"
            )
        
        # 更新代下单订单的物流信息
        proxy_order.tracking_number = tracking_number
        proxy_order.tracking_company = tracking_company
        
        # 创建物流记录
        if traces is None:
            traces = [LogisticsTrace(
                time=utc_now(),
                status="已发货",
                location="发货地",
            )]
        
        logistics_model = LogisticsModel(
            id=str(uuid.uuid4()),
            proxy_order_id=proxy_order_id,
            tracking_number=tracking_number,
            tracking_company=tracking_company,
            status=status.value,
            traces=self._traces_to_json(traces),
            synced_to_pdd=False,
        )
        
        self._session.add(logistics_model)
        self._session.commit()
        
        return self._model_to_dataclass(logistics_model)
    
    def get_logistics_by_proxy_order(self, proxy_order_id: str) -> Optional[LogisticsInfo]:
        """
        通过代下单订单ID获取物流信息
        
        Args:
            proxy_order_id: 代下单订单ID
            
        Returns:
            LogisticsInfo: 物流信息，如果不存在则返回None
        """
        logistics = self._session.query(LogisticsModel).filter_by(
            proxy_order_id=proxy_order_id
        ).first()
        if not logistics:
            return None
        return self._model_to_dataclass(logistics)

    def list_all(
        self,
        synced_filter: Optional[bool] = None,
        status_filter: Optional[LogisticsStatus] = None
    ) -> List[LogisticsInfo]:
        """
        获取所有物流信息（支持筛选）
        
        Args:
            synced_filter: 同步状态筛选（True=已同步, False=待同步, None=全部）
            status_filter: 物流状态筛选
            
        Returns:
            List[LogisticsInfo]: 物流信息列表
        """
        query = self._session.query(LogisticsModel)
        
        if synced_filter is not None:
            query = query.filter(LogisticsModel.synced_to_pdd == synced_filter)
        
        if status_filter is not None:
            query = query.filter(LogisticsModel.status == status_filter.value)
        
        logistics_list = query.all()
        return [self._model_to_dataclass(l) for l in logistics_list]
