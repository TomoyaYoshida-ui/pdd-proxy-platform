"""
Property-Based Tests for Platform Priority Ordering

Feature: pdd-proxy-buying-platform, Property 12: Platform Priority Ordering
Validates: Requirements 3.5

Property: For any configured platform priority list, saving then reading 
should preserve the exact order, and search results should respect this 
priority ordering.
"""

import pytest
from hypothesis import given, settings, strategies as st
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager
import asyncio
import random

from src.models.database import Base
from src.services.crawler_service import CrawlerService
from src.crawlers import SourcePlatform


@contextmanager
def create_test_crawler_service():
    """创建测试用爬虫服务的上下文管理器"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    service = CrawlerService(session)
    
    try:
        yield service
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def run_async(coro):
    """运行异步函数的辅助函数"""
    return asyncio.get_event_loop().run_until_complete(coro)


# Strategy for generating platform priority lists
@st.composite
def platform_priority_strategy(draw):
    """生成平台优先级列表策略"""
    # Get all supported platforms
    all_platforms = list(CrawlerService.CRAWLER_CLASSES.keys())
    
    # Shuffle to create a random order
    shuffled = draw(st.permutations(all_platforms))
    return list(shuffled)


# Feature: pdd-proxy-buying-platform, Property 12: Platform Priority Ordering
# Validates: Requirements 3.5
@given(priority_list=platform_priority_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_platform_priority_round_trip(priority_list):
    """
    Property 12: Platform Priority Ordering
    
    For any configured platform priority list, saving then reading 
    should preserve the exact order.
    """
    with create_test_crawler_service() as service:
        # Set the platform priority
        result = run_async(service.set_platform_priority(priority_list))
        
        # Read back the priority
        read_priority = run_async(service.get_platform_priority())
        
        # Verify the order is preserved
        assert result == priority_list, \
            f"set_platform_priority should return the same list: expected {priority_list}, got {result}"
        
        assert read_priority == priority_list, \
            f"Priority order not preserved: expected {priority_list}, got {read_priority}"


# Additional property: Setting priority multiple times preserves last setting
@given(
    priority_list_1=platform_priority_strategy(),
    priority_list_2=platform_priority_strategy()
)
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_platform_priority_overwrites_previous(priority_list_1, priority_list_2):
    """
    Verify that setting priority multiple times overwrites the previous setting.
    """
    with create_test_crawler_service() as service:
        # Set first priority
        run_async(service.set_platform_priority(priority_list_1))
        
        # Set second priority
        run_async(service.set_platform_priority(priority_list_2))
        
        # Read back should return second priority
        read_priority = run_async(service.get_platform_priority())
        
        assert read_priority == priority_list_2, \
            f"Priority should be overwritten: expected {priority_list_2}, got {read_priority}"


# Additional property: Platform configs are sorted by priority
@given(priority_list=platform_priority_strategy())
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_platform_configs_sorted_by_priority(priority_list):
    """
    Verify that get_platform_configs returns configs sorted by priority.
    """
    with create_test_crawler_service() as service:
        # Set the platform priority
        run_async(service.set_platform_priority(priority_list))
        
        # Get all platform configs
        configs = run_async(service.get_platform_configs())
        
        # Extract platforms from configs
        config_platforms = [c.platform for c in configs]
        
        # Verify the order matches the priority list
        assert config_platforms == priority_list, \
            f"Configs should be sorted by priority: expected {priority_list}, got {config_platforms}"


# Additional property: Disabling a platform removes it from priority list
@given(priority_list=platform_priority_strategy())
@settings(max_examples=50, deadline=timedelta(seconds=10))
def test_disabled_platform_excluded_from_priority(priority_list):
    """
    Verify that disabled platforms are excluded from the priority list.
    """
    with create_test_crawler_service() as service:
        # Set the platform priority
        run_async(service.set_platform_priority(priority_list))
        
        # Disable the first platform
        platform_to_disable = priority_list[0]
        run_async(service.configure_platform(platform_to_disable, enabled=False))
        
        # Get priority list (should exclude disabled platform)
        read_priority = run_async(service.get_platform_priority())
        
        # Verify disabled platform is not in the list
        assert platform_to_disable not in read_priority, \
            f"Disabled platform {platform_to_disable} should not be in priority list"
        
        # Verify remaining platforms maintain their relative order
        expected_remaining = [p for p in priority_list if p != platform_to_disable]
        assert read_priority == expected_remaining, \
            f"Remaining platforms should maintain order: expected {expected_remaining}, got {read_priority}"
