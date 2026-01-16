"""
Property-Based Tests for Encryption Round-Trip

Feature: pdd-proxy-buying-platform, Property 10: Encryption Round-Trip
Validates: Requirements 7.3

Property: For any sensitive string data, encrypting then decrypting should 
return the original string, and encrypted data should not equal the original plaintext.
"""

from hypothesis import given, settings, strategies as st
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from src.models.database import Base
from src.services.security_service import SecurityService


@contextmanager
def create_test_security_service():
    """创建测试用安全服务的上下文管理器"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    # 创建安全服务并设置主密码
    service = SecurityService(session)
    service.set_master_password("test_password_123")
    
    try:
        yield service
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


# Strategy for generating sensitive data strings
@st.composite
def sensitive_data_strategy(draw):
    """生成敏感数据字符串策略"""
    # Generate printable ASCII strings that are non-empty
    return draw(st.text(
        min_size=1,
        max_size=1000,
        alphabet=st.characters(
            whitelist_categories=("L", "N", "P", "S"),
            whitelist_characters=" !@#$%^&*()_+-=[]{}|;':\",./<>?"
        )
    ).filter(lambda x: len(x.strip()) > 0))


# Feature: pdd-proxy-buying-platform, Property 10: Encryption Round-Trip
# Validates: Requirements 7.3
@given(plaintext=sensitive_data_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_encryption_round_trip(plaintext):
    """
    Property 10: Encryption Round-Trip
    
    For any sensitive string data, encrypting then decrypting should 
    return the original string, and encrypted data should not equal 
    the original plaintext.
    """
    with create_test_security_service() as service:
        # Encrypt the plaintext
        encrypted = service.encrypt(plaintext)
        
        # Verify encrypted data is different from plaintext
        assert encrypted != plaintext, "Encrypted data should not equal plaintext"
        
        # Decrypt the encrypted data
        decrypted = service.decrypt(encrypted)
        
        # Verify round-trip produces original value
        assert decrypted == plaintext, f"Round-trip failed: expected '{plaintext}', got '{decrypted}'"


# Additional property: Encryption produces different ciphertext for same plaintext
# (due to Fernet's random IV)
@given(plaintext=sensitive_data_strategy())
@settings(max_examples=50, deadline=timedelta(seconds=5))
def test_encryption_produces_unique_ciphertext(plaintext):
    """
    Verify that encrypting the same plaintext twice produces different ciphertext
    (Fernet uses random IV for each encryption).
    """
    with create_test_security_service() as service:
        encrypted1 = service.encrypt(plaintext)
        encrypted2 = service.encrypt(plaintext)
        
        # Both should decrypt to the same value
        assert service.decrypt(encrypted1) == plaintext
        assert service.decrypt(encrypted2) == plaintext
        
        # But the ciphertexts should be different (due to random IV)
        # Note: This is probabilistically true, not guaranteed for very short inputs
        # but Fernet always uses a random IV so this should always hold
        assert encrypted1 != encrypted2, "Same plaintext should produce different ciphertext"
