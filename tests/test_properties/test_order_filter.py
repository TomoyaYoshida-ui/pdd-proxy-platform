"""
Property-Based Tests for Order Filter Correctness

Feature: pdd-proxy-buying-platform, Property 3: Order Filter Correctness
Validates: Requirements 2.3

Property: For any order filter criteria and order collection, the filtered 
results should only contain orders that match ALL specified filter conditions.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import datetime, timedelta, timezone
from typing import List, Optional
import uuid

from src.services.order_service import (
    OrderService,
    OrderStatus,
    PddOrder,
    OrderFilter,
)


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


# Strategies for generating test data
@st.composite
def order_status_strategy(draw):
    """生成订单状态策略"""
    return draw(st.sampled_from(list(OrderStatus)))


@st.composite
def store_id_strategy(draw):
    """生成店铺ID策略"""
    return draw(st.sampled_from(["store-001", "store-002", "store-003"]))


@st.composite
def datetime_strategy(draw):
    """生成日期时间策略"""
    # 生成过去30天内的时间
    days_ago = draw(st.integers(min_value=0, max_value=30))
    hours = draw(st.integers(min_value=0, max_value=23))
    minutes = draw(st.integers(min_value=0, max_value=59))
    base = utc_now() - timedelta(days=days_ago)
    return base.replace(hour=hours, minute=minutes, second=0, microsecond=0)


@st.composite
def pdd_order_strategy(draw):
    """生成PddOrder数据策略"""
    order_id = str(uuid.uuid4())
    store_id = draw(store_id_strategy())
    order_sn = f"PDD{draw(st.integers(min_value=100000000, max_value=999999999))}"
    status = draw(order_status_strategy())
    
    product_name = draw(st.text(
        min_size=1, max_size=50,
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters=" ")
    ).filter(lambda x: x.strip()))
    
    product_spec = draw(st.one_of(st.none(), st.text(min_size=1, max_size=20)))
    quantity = draw(st.integers(min_value=1, max_value=100))
    sell_price = draw(st.floats(min_value=0.01, max_value=10000.0, allow_nan=False, allow_infinity=False))
    
    buyer_name = draw(st.text(
        min_size=1, max_size=20,
        alphabet=st.characters(whitelist_categories=("L",))
    ).filter(lambda x: x.strip()))
    
    buyer_phone = draw(st.from_regex(r"1[3-9]\d{9}", fullmatch=True))
    
    buyer_address = draw(st.text(
        min_size=5, max_size=100,
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters=" ")
    ).filter(lambda x: x.strip()))
    
    buyer_remark = draw(st.one_of(st.none(), st.text(max_size=100)))
    created_at = draw(datetime_strategy())
    updated_at = created_at
    
    return PddOrder(
        id=order_id,
        store_id=store_id,
        order_sn=order_sn,
        status=status,
        product_name=product_name,
        product_spec=product_spec,
        quantity=quantity,
        sell_price=sell_price,
        buyer_name=buyer_name,
        buyer_phone=buyer_phone,
        buyer_address=buyer_address,
        buyer_remark=buyer_remark,
        created_at=created_at,
        updated_at=updated_at,
    )


@st.composite
def order_filter_strategy(draw, orders: List[PddOrder] = None):
    """生成订单筛选条件策略"""
    # 随机选择是否设置各个筛选条件
    store_id = None
    if draw(st.booleans()):
        store_id = draw(store_id_strategy())
    
    status = None
    if draw(st.booleans()):
        status = draw(order_status_strategy())
    
    start_date = None
    end_date = None
    if draw(st.booleans()):
        start_date = draw(datetime_strategy())
        # end_date 应该在 start_date 之后
        days_after = draw(st.integers(min_value=0, max_value=15))
        end_date = start_date + timedelta(days=days_after)
    
    keyword = None
    if draw(st.booleans()):
        keyword = draw(st.text(min_size=1, max_size=10, alphabet=st.characters(
            whitelist_categories=("L", "N")
        )))
    
    return OrderFilter(
        store_id=store_id,
        status=status,
        start_date=start_date,
        end_date=end_date,
        keyword=keyword,
    )


def matches_filter(order: PddOrder, filter: OrderFilter) -> bool:
    """检查订单是否匹配筛选条件（参考实现）"""
    # 检查店铺ID
    if filter.store_id is not None and order.store_id != filter.store_id:
        return False
    
    # 检查状态
    if filter.status is not None and order.status != filter.status:
        return False
    
    # 检查开始日期
    if filter.start_date is not None and order.created_at < filter.start_date:
        return False
    
    # 检查结束日期
    if filter.end_date is not None and order.created_at > filter.end_date:
        return False
    
    # 检查关键词
    if filter.keyword is not None and filter.keyword.strip():
        keyword = filter.keyword.strip().lower()
        if not (
            keyword in order.order_sn.lower()
            or keyword in order.product_name.lower()
            or keyword in order.buyer_name.lower()
            or keyword in order.buyer_phone.lower()
        ):
            return False
    
    return True


# Feature: pdd-proxy-buying-platform, Property 3: Order Filter Correctness
# Validates: Requirements 2.3
@given(
    orders=st.lists(pdd_order_strategy(), min_size=0, max_size=20),
    filter_data=order_filter_strategy(),
)
@settings(max_examples=100)
def test_order_filter_correctness(orders: List[PddOrder], filter_data: OrderFilter):
    """
    Property 3: Order Filter Correctness
    
    For any order filter criteria and order collection, the filtered 
    results should only contain orders that match ALL specified filter conditions.
    """
    # 使用OrderService的filter_orders方法进行筛选
    service = OrderService(session=None)  # session不需要，因为我们使用内存筛选
    filtered_orders = service.filter_orders(orders, filter_data)
    
    # 验证1: 所有筛选结果都应该匹配筛选条件
    for order in filtered_orders:
        assert matches_filter(order, filter_data), (
            f"Order {order.order_sn} in filtered results does not match filter criteria"
        )
    
    # 验证2: 所有匹配筛选条件的订单都应该在结果中
    expected_orders = [o for o in orders if matches_filter(o, filter_data)]
    assert len(filtered_orders) == len(expected_orders), (
        f"Expected {len(expected_orders)} orders, got {len(filtered_orders)}"
    )
    
    # 验证3: 筛选结果是原始列表的子集
    filtered_ids = {o.id for o in filtered_orders}
    original_ids = {o.id for o in orders}
    assert filtered_ids.issubset(original_ids), (
        "Filtered orders should be a subset of original orders"
    )


# Feature: pdd-proxy-buying-platform, Property 3: Order Filter Correctness (Empty Filter)
# Validates: Requirements 2.3
@given(orders=st.lists(pdd_order_strategy(), min_size=0, max_size=20))
@settings(max_examples=100)
def test_empty_filter_returns_all_orders(orders: List[PddOrder]):
    """
    Property 3 (Edge Case): Empty filter should return all orders
    
    When no filter criteria are specified, all orders should be returned.
    """
    empty_filter = OrderFilter()
    
    service = OrderService(session=None)
    filtered_orders = service.filter_orders(orders, empty_filter)
    
    # 空筛选条件应该返回所有订单
    assert len(filtered_orders) == len(orders), (
        f"Empty filter should return all {len(orders)} orders, got {len(filtered_orders)}"
    )


# Feature: pdd-proxy-buying-platform, Property 3: Order Filter Correctness (Single Criterion)
# Validates: Requirements 2.3
@given(
    orders=st.lists(pdd_order_strategy(), min_size=1, max_size=20),
    status=order_status_strategy(),
)
@settings(max_examples=100)
def test_status_filter_correctness(orders: List[PddOrder], status: OrderStatus):
    """
    Property 3 (Status Filter): Status filter should only return orders with matching status
    """
    status_filter = OrderFilter(status=status)
    
    service = OrderService(session=None)
    filtered_orders = service.filter_orders(orders, status_filter)
    
    # 所有筛选结果的状态都应该匹配
    for order in filtered_orders:
        assert order.status == status, (
            f"Order {order.order_sn} has status {order.status}, expected {status}"
        )
    
    # 所有匹配状态的订单都应该在结果中
    expected_count = sum(1 for o in orders if o.status == status)
    assert len(filtered_orders) == expected_count


# Feature: pdd-proxy-buying-platform, Property 3: Order Filter Correctness (Store Filter)
# Validates: Requirements 2.3
@given(
    orders=st.lists(pdd_order_strategy(), min_size=1, max_size=20),
    store_id=store_id_strategy(),
)
@settings(max_examples=100)
def test_store_filter_correctness(orders: List[PddOrder], store_id: str):
    """
    Property 3 (Store Filter): Store filter should only return orders from matching store
    """
    store_filter = OrderFilter(store_id=store_id)
    
    service = OrderService(session=None)
    filtered_orders = service.filter_orders(orders, store_filter)
    
    # 所有筛选结果的店铺ID都应该匹配
    for order in filtered_orders:
        assert order.store_id == store_id, (
            f"Order {order.order_sn} has store_id {order.store_id}, expected {store_id}"
        )
    
    # 所有匹配店铺的订单都应该在结果中
    expected_count = sum(1 for o in orders if o.store_id == store_id)
    assert len(filtered_orders) == expected_count
