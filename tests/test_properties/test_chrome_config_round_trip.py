"""
Property-Based Tests for Chrome Configuration Round-Trip Consistency

Feature: chrome-headed-crawler, Property 2: Chrome 配置持久化 Round-Trip
Validates: Requirements 1.5, 8.5

Property: For any valid Chrome path configuration, saving to database then 
reading back should produce the same path value.
"""

from hypothesis import given, settings, strategies as st
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from src.models.database import Base
from src.models.config import ChromeConfigModel


@contextmanager
def create_test_session():
    """创建测试用数据库会话的上下文管理器"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


# Strategy for generating valid Chrome paths
@st.composite
def chrome_path_strategy(draw):
    """生成有效的 Chrome 路径策略
    
    生成类似 Windows Chrome 安装路径的字符串
    """
    # Generate path components
    drive = draw(st.sampled_from(["C:", "D:", "E:"]))
    program_folder = draw(st.sampled_from([
        "Program Files",
        "Program Files (x86)",
        "Users\\TestUser\\AppData\\Local"
    ]))
    chrome_folder = "Google\\Chrome\\Application"
    exe_name = "chrome.exe"
    
    return f"{drive}\\{program_folder}\\{chrome_folder}\\{exe_name}"


# Strategy for generating Chrome version strings
@st.composite
def chrome_version_strategy(draw):
    """生成 Chrome 版本号策略"""
    major = draw(st.integers(min_value=90, max_value=130))
    minor = draw(st.integers(min_value=0, max_value=9))
    build = draw(st.integers(min_value=1000, max_value=9999))
    patch = draw(st.integers(min_value=0, max_value=999))
    return f"{major}.{minor}.{build}.{patch}"


# Strategy for generating config IDs
@st.composite
def config_id_strategy(draw):
    """生成配置 ID 策略"""
    return draw(st.sampled_from(["default", "custom", "backup"]))


# Strategy for generating complete Chrome config data
@st.composite
def chrome_config_strategy(draw):
    """生成完整 Chrome 配置数据策略"""
    return {
        "id": draw(config_id_strategy()),
        "chrome_path": draw(chrome_path_strategy()),
        "chrome_version": draw(chrome_version_strategy()),
    }


# Feature: chrome-headed-crawler, Property 2: Chrome 配置持久化 Round-Trip
# Validates: Requirements 1.5, 8.5
@given(config_data=chrome_config_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_config_round_trip(config_data):
    """
    Property 2: Chrome 配置持久化 Round-Trip
    
    For any valid Chrome path configuration, saving to database then 
    reading back should produce the same path value.
    """
    with create_test_session() as session:
        # Create and save Chrome config
        config = ChromeConfigModel(
            id=config_data["id"],
            chrome_path=config_data["chrome_path"],
            chrome_version=config_data["chrome_version"],
        )
        session.add(config)
        session.commit()
        
        # Clear session cache to force re-read from database
        session.expire_all()
        
        # Read config back from database
        retrieved_config = session.query(ChromeConfigModel).filter_by(
            id=config_data["id"]
        ).first()
        
        # Verify all fields are preserved after round-trip
        assert retrieved_config is not None, "Config should be retrievable"
        assert retrieved_config.id == config_data["id"]
        assert retrieved_config.chrome_path == config_data["chrome_path"]
        assert retrieved_config.chrome_version == config_data["chrome_version"]
        assert retrieved_config.updated_at is not None


# Feature: chrome-headed-crawler, Property 2: Chrome 配置持久化 Round-Trip
# Validates: Requirements 1.5, 8.5
@given(config_data=chrome_config_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_config_update_round_trip(config_data):
    """
    Property 2 (supplementary): Chrome config update preserves data
    
    For any valid Chrome path configuration, updating an existing config
    and reading back should produce the updated values.
    """
    with create_test_session() as session:
        # Create initial config
        config = ChromeConfigModel(
            id=config_data["id"],
            chrome_path="C:\\initial\\path\\chrome.exe",
            chrome_version="100.0.0.0",
        )
        session.add(config)
        session.commit()
        
        # Update config with new values
        config.chrome_path = config_data["chrome_path"]
        config.chrome_version = config_data["chrome_version"]
        session.commit()
        
        # Clear session cache to force re-read from database
        session.expire_all()
        
        # Read config back from database
        retrieved_config = session.query(ChromeConfigModel).filter_by(
            id=config_data["id"]
        ).first()
        
        # Verify updated values are preserved
        assert retrieved_config is not None, "Config should be retrievable"
        assert retrieved_config.chrome_path == config_data["chrome_path"]
        assert retrieved_config.chrome_version == config_data["chrome_version"]


# Feature: chrome-headed-crawler, Property 2: Chrome 配置持久化 Round-Trip
# Validates: Requirements 1.5
@given(chrome_path=chrome_path_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_chrome_path_only_round_trip(chrome_path):
    """
    Property 2 (supplementary): Chrome path alone round-trip
    
    For any valid Chrome path, saving with only path (no version) and 
    reading back should preserve the path value.
    """
    with create_test_session() as session:
        # Create config with only path (version is optional)
        config = ChromeConfigModel(
            id="default",
            chrome_path=chrome_path,
            chrome_version=None,
        )
        session.add(config)
        session.commit()
        
        # Clear session cache to force re-read from database
        session.expire_all()
        
        # Read config back from database
        retrieved_config = session.query(ChromeConfigModel).filter_by(
            id="default"
        ).first()
        
        # Verify path is preserved
        assert retrieved_config is not None, "Config should be retrievable"
        assert retrieved_config.chrome_path == chrome_path
        assert retrieved_config.chrome_version is None
