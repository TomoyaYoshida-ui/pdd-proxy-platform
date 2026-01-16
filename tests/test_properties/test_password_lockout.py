"""
Property-Based Tests for Password Lockout Behavior

Feature: pdd-proxy-buying-platform, Property 11: Password Lockout Behavior
Validates: Requirements 7.5

Property: For any sequence of N consecutive failed password attempts where 
N >= lockout threshold, the system should be locked and reject further 
attempts until lockout duration expires.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from src.models.database import Base
from src.services.security_service import SecurityService


@contextmanager
def create_test_security_service_with_password(password: str = "correct_password"):
    """创建测试用安全服务的上下文管理器，已设置主密码"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # 创建安全服务并设置主密码
    service = SecurityService(session)
    service.set_master_password(password)
    
    try:
        yield service, password
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


# Strategy for generating wrong passwords
@st.composite
def wrong_password_strategy(draw, correct_password: str = "correct_password"):
    """生成错误密码策略"""
    password = draw(st.text(min_size=1, max_size=50, alphabet=st.characters(
        whitelist_categories=("L", "N"),
    )))
    # Ensure it's different from the correct password
    assume(password != correct_password)
    return password


# Strategy for generating number of failed attempts
@st.composite
def failed_attempts_strategy(draw):
    """生成失败尝试次数策略（大于等于锁定阈值）"""
    threshold = SecurityService.DEFAULT_LOCKOUT_THRESHOLD
    return draw(st.integers(min_value=threshold, max_value=threshold + 10))


# Feature: pdd-proxy-buying-platform, Property 11: Password Lockout Behavior
# Validates: Requirements 7.5
@given(num_attempts=failed_attempts_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_password_lockout_after_threshold(num_attempts):
    """
    Property 11: Password Lockout Behavior
    
    For any sequence of N consecutive failed password attempts where 
    N >= lockout threshold, the system should be locked and reject 
    further attempts until lockout duration expires.
    """
    with create_test_security_service_with_password() as (service, correct_password):
        threshold = service.get_lockout_threshold()
        
        # Perform failed attempts up to threshold
        for i in range(threshold):
            result = service.verify_password("wrong_password_123")
            assert result is False, f"Wrong password should return False (attempt {i+1})"
        
        # After threshold attempts, system should be locked
        assert service.is_locked(), f"Should be locked after {threshold} failed attempts"
        assert service.get_lockout_remaining_time() > 0, "Lockout remaining time should be positive"
        assert service.get_failed_attempts() >= threshold, "Failed attempts should be >= threshold"
        
        # Verify further attempts are rejected with error (not just returning False)
        try:
            service.verify_password("any_password")
            assert False, "Should raise ValueError when locked"
        except ValueError as e:
            assert "locked" in str(e).lower(), "Error message should mention locked state"
        
        # Verify even correct password is rejected when locked
        try:
            service.verify_password(correct_password)
            assert False, "Should raise ValueError when locked, even with correct password"
        except ValueError as e:
            assert "locked" in str(e).lower(), "Error message should mention locked state"


@given(num_attempts=st.integers(min_value=1, max_value=4))
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_no_lockout_below_threshold(num_attempts):
    """
    Verify that the system is NOT locked when failed attempts are below threshold.
    """
    with create_test_security_service_with_password() as (service, correct_password):
        threshold = service.get_lockout_threshold()
        assume(num_attempts < threshold)
        
        # Perform failed attempts below threshold
        for i in range(num_attempts):
            result = service.verify_password("wrong_password_123")
            assert result is False
        
        # Verify system is NOT locked
        assert not service.is_locked(), f"Should NOT be locked after {num_attempts} attempts (threshold={threshold})"
        assert service.get_failed_attempts() == num_attempts


@given(num_failed=st.integers(min_value=1, max_value=4))
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_correct_password_resets_failed_attempts(num_failed):
    """
    Verify that a correct password resets the failed attempts counter.
    """
    with create_test_security_service_with_password() as (service, correct_password):
        threshold = service.get_lockout_threshold()
        assume(num_failed < threshold)
        
        # Perform some failed attempts
        for _ in range(num_failed):
            service.verify_password("wrong_password")
        
        assert service.get_failed_attempts() == num_failed
        
        # Verify with correct password
        result = service.verify_password(correct_password)
        assert result is True, "Correct password should return True"
        
        # Failed attempts should be reset
        assert service.get_failed_attempts() == 0, "Failed attempts should be reset after correct password"
        assert not service.is_locked(), "Should not be locked after correct password"
