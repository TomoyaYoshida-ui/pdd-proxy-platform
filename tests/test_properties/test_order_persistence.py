"""
Property-Based Tests for Order Data Persistence

Feature: pdd-proxy-buying-platform, Property 2: Order Data Persistence Round-Trip
Validates: Requirements 2.5

Property: For any valid PDD order, persisting to database then querying 
should return an equivalent order object with all fields preserved.
"""

from hypothesis import given, settings, strategies as st
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from src.models.database import Base
from src.models.store import StoreModel
from src.models.order import PddOrderModel


# Strategies for generating test data
@st.composite
def order_sn_strategy(draw):
    """生成订单号策略"""
    prefix = draw(st.sampled_from(["PDD", "DD", "ORDER"]))
    number = draw(st.integers(min_value=100000000, max_value=999999999))
    return f"{prefix}{number}"


@st.composite
def order_status_strategy(draw):
    """生成订单状态策略"""
    return draw(st.sampled_from(["pending", "matched", "ordered", "shipped", "completed"]))


@st.composite
def pdd_order_strategy(draw):
    """生成PDD订单数据策略"""
    return {
        "order_sn": draw(order_sn_strategy()),
        "status": draw(order_status_strategy()),
        "product_name": draw(st.text(min_size=1, max_size=100, alphabet=st.characters(
            whitelist_categories=("L", "N", "P", "S"),
            whitelist_characters=" "
        )).filter(lambda x: x.strip())),
        "product_spec": draw(st.one_of(st.none(), st.text(min_size=1, max_size=50))),
        "quantity": draw(st.integers(min_value=1, max_value=1000)),
        "sell_price": draw(st.floats(min_value=0.01, max_value=100000.0, allow_nan=False, allow_infinity=False)),
        "buyer_name": draw(st.text(min_size=1, max_size=50, alphabet=st.characters(
            whitelist_categories=("L",),
            whitelist_characters=" "
        )).filter(lambda x: x.strip())),
        "buyer_phone": draw(st.from_regex(r"1[3-9]\d{9}", fullmatch=True)),
        "buyer_address": draw(st.text(min_size=5, max_size=200, alphabet=st.characters(
            whitelist_categories=("L", "N", "P"),
            whitelist_characters=" "
        )).filter(lambda x: x.strip())),
        "buyer_remark": draw(st.one_of(st.none(), st.text(max_size=500))),
    }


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
        token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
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


# Feature: pdd-proxy-buying-platform, Property 2: Order Data Persistence Round-Trip
# Validates: Requirements 2.5
@given(order_data=pdd_order_strategy())
@settings(max_examples=100)
def test_order_data_round_trip(order_data):
    """
    Property 2: Order Data Persistence Round-Trip
    
    For any valid PDD order, persisting to database then querying 
    should return an equivalent order object with all fields preserved.
    """
    with create_test_db() as (session, store_id):
        # Create order
        order = PddOrderModel(
            store_id=store_id,
            order_sn=order_data["order_sn"],
            status=order_data["status"],
            product_name=order_data["product_name"],
            product_spec=order_data["product_spec"],
            quantity=order_data["quantity"],
            sell_price=order_data["sell_price"],
            buyer_name=order_data["buyer_name"],
            buyer_phone=order_data["buyer_phone"],
            buyer_address=order_data["buyer_address"],
            buyer_remark=order_data["buyer_remark"],
        )
        
        # Persist to database
        session.add(order)
        session.commit()
        order_id = order.id
        
        # Clear session cache to force re-read from database
        session.expire_all()
        
        # Query back from database
        retrieved_order = session.query(PddOrderModel).filter_by(id=order_id).first()
        
        # Verify all fields are preserved
        assert retrieved_order is not None, "Order should be retrievable"
        assert retrieved_order.store_id == store_id
        assert retrieved_order.order_sn == order_data["order_sn"]
        assert retrieved_order.status == order_data["status"]
        assert retrieved_order.product_name == order_data["product_name"]
        assert retrieved_order.product_spec == order_data["product_spec"]
        assert retrieved_order.quantity == order_data["quantity"]
        # Float comparison with tolerance
        assert abs(retrieved_order.sell_price - order_data["sell_price"]) < 0.01
        assert retrieved_order.buyer_name == order_data["buyer_name"]
        assert retrieved_order.buyer_phone == order_data["buyer_phone"]
        assert retrieved_order.buyer_address == order_data["buyer_address"]
        assert retrieved_order.buyer_remark == order_data["buyer_remark"]
