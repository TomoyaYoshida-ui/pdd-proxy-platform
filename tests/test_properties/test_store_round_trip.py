"""
Property-Based Tests for Store Data Round-Trip Consistency

Feature: pdd-proxy-buying-platform, Property 1: Store Data Round-Trip Consistency
Validates: Requirements 1.1, 7.3

Property: For any valid store data, saving to database then reading back should 
produce an equivalent store object (excluding encrypted fields which should 
decrypt to original values).
"""

from hypothesis import given, settings, strategies as st
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from src.models.database import Base
from src.services.security_service import SecurityService
from src.services.store_service import StoreService, StoreStatus


@contextmanager
def create_test_store_service():
    """创建测试用店铺服务的上下文管理器"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # 创建安全服务并设置主密码
    security_service = SecurityService(session)
    security_service.set_master_password("test_password_123")
    
    # 创建店铺服务
    store_service = StoreService(session, security_service)
    
    try:
        yield store_service, session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


# Strategy for generating store names
@st.composite
def store_name_strategy(draw):
    """生成店铺名称策略"""
    return draw(st.text(
        min_size=1,
        max_size=100,
        alphabet=st.characters(
            whitelist_categories=("L", "N"),
            whitelist_characters=" _-"
        )
    ).filter(lambda x: len(x.strip()) > 0))


# Strategy for generating tokens
@st.composite
def token_strategy(draw):
    """生成Token策略"""
    return draw(st.text(
        min_size=10,
        max_size=500,
        alphabet=st.characters(
            whitelist_categories=("L", "N"),
            whitelist_characters="_-."
        )
    ).filter(lambda x: len(x) >= 10))


# Strategy for generating token expiration times
@st.composite
def token_expire_strategy(draw):
    """生成Token过期时间策略"""
    days_offset = draw(st.integers(min_value=1, max_value=365))
    return datetime.now(timezone.utc) + timedelta(days=days_offset)


# Strategy for generating complete store data
@st.composite
def store_data_strategy(draw):
    """生成完整店铺数据策略"""
    return {
        "name": draw(store_name_strategy()),
        "access_token": draw(token_strategy()),
        "refresh_token": draw(token_strategy()),
        "token_expire_at": draw(token_expire_strategy()),
    }


# Feature: pdd-proxy-buying-platform, Property 1: Store Data Round-Trip Consistency
# Validates: Requirements 1.1, 7.3
@given(store_data=store_data_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_store_data_round_trip(store_data):
    """
    Property 1: Store Data Round-Trip Consistency
    
    For any valid store data, saving to database then reading back should 
    produce an equivalent store object (excluding encrypted fields which 
    should decrypt to original values).
    """
    with create_test_store_service() as (store_service, session):
        # Add store to database
        created_store = store_service.add_store(
            name=store_data["name"],
            access_token=store_data["access_token"],
            refresh_token=store_data["refresh_token"],
            token_expire_at=store_data["token_expire_at"],
        )
        
        # Verify store was created with correct data
        assert created_store.name == store_data["name"].strip()
        assert created_store.access_token == store_data["access_token"]
        assert created_store.refresh_token == store_data["refresh_token"]
        assert created_store.status == StoreStatus.ACTIVE
        
        # Clear session cache to force re-read from database
        session.expire_all()
        
        # Read store back from database
        retrieved_store = store_service.get_store(created_store.id)
        
        # Verify all fields are preserved after round-trip
        assert retrieved_store.id == created_store.id
        assert retrieved_store.name == store_data["name"].strip()
        assert retrieved_store.access_token == store_data["access_token"]
        assert retrieved_store.refresh_token == store_data["refresh_token"]
        assert retrieved_store.status == StoreStatus.ACTIVE
        
        # Verify timestamps are set
        assert retrieved_store.created_at is not None
        assert retrieved_store.updated_at is not None


# Feature: pdd-proxy-buying-platform, Property 1: Store Data Round-Trip Consistency
# Validates: Requirements 1.1, 7.3
@given(store_data=store_data_strategy())
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_store_tokens_encrypted_in_database(store_data):
    """
    Property 1 (supplementary): Tokens should be encrypted in database
    
    Verify that tokens stored in the database are encrypted and not 
    equal to the original plaintext values.
    """
    with create_test_store_service() as (store_service, session):
        # Add store to database
        created_store = store_service.add_store(
            name=store_data["name"],
            access_token=store_data["access_token"],
            refresh_token=store_data["refresh_token"],
            token_expire_at=store_data["token_expire_at"],
        )
        
        # Query the raw model from database
        from src.models.store import StoreModel
        raw_model = session.query(StoreModel).filter_by(id=created_store.id).first()
        
        # Verify tokens are encrypted (not equal to plaintext)
        assert raw_model.access_token_encrypted != store_data["access_token"], \
            "Access token should be encrypted in database"
        assert raw_model.refresh_token_encrypted != store_data["refresh_token"], \
            "Refresh token should be encrypted in database"
        
        # But when retrieved through service, they should decrypt correctly
        retrieved_store = store_service.get_store(created_store.id)
        assert retrieved_store.access_token == store_data["access_token"]
        assert retrieved_store.refresh_token == store_data["refresh_token"]


# Feature: pdd-proxy-buying-platform, Property 1: Store Data Round-Trip Consistency
# Validates: Requirements 1.1
@given(store_data=store_data_strategy())
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_store_list_contains_added_store(store_data):
    """
    Property 1 (supplementary): Added store should appear in list
    
    For any valid store data, after adding a store, it should appear 
    in the list of all stores with correct data.
    """
    with create_test_store_service() as (store_service, session):
        # Add store to database
        created_store = store_service.add_store(
            name=store_data["name"],
            access_token=store_data["access_token"],
            refresh_token=store_data["refresh_token"],
            token_expire_at=store_data["token_expire_at"],
        )
        
        # Get list of all stores
        stores = store_service.list_stores()
        
        # Verify the created store is in the list
        store_ids = [s.id for s in stores]
        assert created_store.id in store_ids, "Created store should be in list"
        
        # Find the store in the list and verify data
        found_store = next(s for s in stores if s.id == created_store.id)
        assert found_store.name == store_data["name"].strip()
        assert found_store.access_token == store_data["access_token"]
        assert found_store.refresh_token == store_data["refresh_token"]
