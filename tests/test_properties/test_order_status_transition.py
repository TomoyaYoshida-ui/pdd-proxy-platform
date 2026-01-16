"""
Property-Based Tests for Order Status Transition Validity

Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
Validates: Requirements 4.1, 4.3, 4.4

Property: For any order, status transitions should only follow valid paths:
pending → matched → ordered → shipped → completed, and failed states 
should preserve the previous valid state.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager
import uuid

from src.models.database import Base
from src.models.store import StoreModel
from src.models.order import PddOrderModel
from src.services.order_service import (
    OrderService,
    OrderStatus,
    InvalidStatusTransitionError,
    VALID_STATUS_TRANSITIONS,
)


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


@contextmanager
def create_test_db():
    """创建测试用内存数据库的上下文管理器"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # 创建测试店铺
    store = StoreModel(
        id="test-store-001",
        name="测试店铺",
        access_token_encrypted="encrypted_token",
        refresh_token_encrypted="encrypted_refresh",
        token_expire_at=utc_now() + timedelta(days=30),
        status="active"
    )
    session.add(store)
    session.commit()
    
    try:
        yield session, "test-store-001"
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


# Strategies for generating test data
@st.composite
def order_status_strategy(draw):
    """生成订单状态策略"""
    return draw(st.sampled_from(list(OrderStatus)))


@st.composite
def status_pair_strategy(draw):
    """生成状态对策略（当前状态和目标状态）"""
    from_status = draw(order_status_strategy())
    to_status = draw(order_status_strategy())
    return from_status, to_status


@st.composite
def valid_transition_strategy(draw):
    """生成有效的状态转换策略"""
    # 选择一个有有效转换的起始状态
    valid_from_statuses = [s for s in OrderStatus if VALID_STATUS_TRANSITIONS.get(s)]
    assume(len(valid_from_statuses) > 0)
    
    from_status = draw(st.sampled_from(valid_from_statuses))
    valid_targets = VALID_STATUS_TRANSITIONS[from_status]
    assume(len(valid_targets) > 0)
    
    to_status = draw(st.sampled_from(valid_targets))
    return from_status, to_status


@st.composite
def invalid_transition_strategy(draw):
    """生成无效的状态转换策略"""
    from_status = draw(order_status_strategy())
    to_status = draw(order_status_strategy())
    
    # 确保这是一个无效转换
    valid_targets = VALID_STATUS_TRANSITIONS.get(from_status, [])
    assume(to_status not in valid_targets and from_status != to_status)
    
    return from_status, to_status


def create_test_order(session, store_id: str, status: OrderStatus) -> str:
    """创建测试订单并返回订单ID"""
    order = PddOrderModel(
        id=str(uuid.uuid4()),
        store_id=store_id,
        order_sn=f"PDD{uuid.uuid4().hex[:12].upper()}",
        status=status.value,
        product_name="测试商品",
        quantity=1,
        sell_price=99.99,
        buyer_name="测试买家",
        buyer_phone="13800138000",
        buyer_address="测试地址",
    )
    session.add(order)
    session.commit()
    return order.id


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@given(transition=valid_transition_strategy())
@settings(max_examples=100)
def test_valid_status_transitions_succeed(transition):
    """
    Property 4: Valid status transitions should succeed
    
    For any valid status transition (following the defined paths),
    the transition should complete successfully.
    """
    from_status, to_status = transition
    
    with create_test_db() as (session, store_id):
        # 创建指定状态的订单
        order_id = create_test_order(session, store_id, from_status)
        
        # 执行状态转换
        service = OrderService(session)
        updated_order = service.update_order_status(order_id, to_status)
        
        # 验证状态已更新
        assert updated_order.status == to_status, (
            f"Expected status {to_status}, got {updated_order.status}"
        )


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@given(transition=invalid_transition_strategy())
@settings(max_examples=100)
def test_invalid_status_transitions_fail(transition):
    """
    Property 4: Invalid status transitions should fail
    
    For any invalid status transition (not following the defined paths),
    the transition should raise InvalidStatusTransitionError.
    """
    from_status, to_status = transition
    
    with create_test_db() as (session, store_id):
        # 创建指定状态的订单
        order_id = create_test_order(session, store_id, from_status)
        
        # 执行状态转换应该失败
        service = OrderService(session)
        try:
            service.update_order_status(order_id, to_status)
            # 如果没有抛出异常，测试失败
            assert False, (
                f"Expected InvalidStatusTransitionError for transition "
                f"{from_status.value} -> {to_status.value}"
            )
        except InvalidStatusTransitionError:
            # 预期的异常
            pass
        
        # 验证状态未改变
        order = service.get_order(order_id)
        assert order.status == from_status, (
            f"Order status should remain {from_status}, got {order.status}"
        )


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@given(status=order_status_strategy())
@settings(max_examples=100)
def test_same_status_transition_allowed(status: OrderStatus):
    """
    Property 4: Transitioning to the same status should be allowed
    
    Setting an order to its current status should succeed (idempotent operation).
    """
    with create_test_db() as (session, store_id):
        # 创建指定状态的订单
        order_id = create_test_order(session, store_id, status)
        
        # 执行相同状态转换
        service = OrderService(session)
        updated_order = service.update_order_status(order_id, status)
        
        # 验证状态保持不变
        assert updated_order.status == status, (
            f"Expected status {status}, got {updated_order.status}"
        )


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@settings(max_examples=100)
@given(st.data())
def test_valid_transition_path_completeness(data):
    """
    Property 4: Complete valid transition path should work
    
    Following the complete valid path: pending → matched → ordered → shipped → completed
    should succeed for all transitions.
    """
    valid_path = [
        OrderStatus.PENDING,
        OrderStatus.MATCHED,
        OrderStatus.ORDERED,
        OrderStatus.SHIPPED,
        OrderStatus.COMPLETED,
    ]
    
    with create_test_db() as (session, store_id):
        # 创建待处理状态的订单
        order_id = create_test_order(session, store_id, OrderStatus.PENDING)
        service = OrderService(session)
        
        # 依次执行所有有效转换
        for i in range(len(valid_path) - 1):
            from_status = valid_path[i]
            to_status = valid_path[i + 1]
            
            updated_order = service.update_order_status(order_id, to_status)
            assert updated_order.status == to_status, (
                f"Transition {from_status.value} -> {to_status.value} failed"
            )
        
        # 验证最终状态是已完成
        final_order = service.get_order(order_id)
        assert final_order.status == OrderStatus.COMPLETED


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@settings(max_examples=50)
@given(st.data())
def test_completed_status_is_terminal(data):
    """
    Property 4: Completed status should be terminal
    
    Once an order reaches COMPLETED status, it should not be able to 
    transition to any other status.
    """
    # 所有可能的目标状态（除了COMPLETED本身）
    other_statuses = [s for s in OrderStatus if s != OrderStatus.COMPLETED]
    target_status = data.draw(st.sampled_from(other_statuses))
    
    with create_test_db() as (session, store_id):
        # 创建已完成状态的订单
        order_id = create_test_order(session, store_id, OrderStatus.COMPLETED)
        service = OrderService(session)
        
        # 尝试转换到其他状态应该失败
        try:
            service.update_order_status(order_id, target_status)
            assert False, (
                f"Expected InvalidStatusTransitionError for transition "
                f"COMPLETED -> {target_status.value}"
            )
        except InvalidStatusTransitionError:
            pass
        
        # 验证状态仍然是已完成
        order = service.get_order(order_id)
        assert order.status == OrderStatus.COMPLETED


# Feature: pdd-proxy-buying-platform, Property 4: Order Status Transition Validity
# Validates: Requirements 4.1, 4.3, 4.4
@given(status=order_status_strategy())
@settings(max_examples=100)
def test_is_valid_status_transition_consistency(status: OrderStatus):
    """
    Property 4: is_valid_status_transition should be consistent with VALID_STATUS_TRANSITIONS
    
    The static method should return True only for transitions defined in VALID_STATUS_TRANSITIONS.
    """
    valid_targets = VALID_STATUS_TRANSITIONS.get(status, [])
    
    for target in OrderStatus:
        expected = (target in valid_targets) or (target == status)
        actual = OrderService.is_valid_status_transition(status, target)
        
        assert actual == expected, (
            f"is_valid_status_transition({status}, {target}) returned {actual}, "
            f"expected {expected}"
        )
