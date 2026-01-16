"""
Property-Based Tests for Store Contribution Percentage Sum

Feature: pdd-proxy-buying-platform, Property 9: Store Contribution Percentage Sum
Validates: Requirements 6.4

Property: For any set of stores with profits, the sum of all store contribution 
percentages should equal 100% (within floating point tolerance).
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import timedelta
import math

from src.services.report_service import ReportService, StoreContribution


# Strategy for generating store IDs
@st.composite
def store_id_strategy(draw):
    """生成店铺ID策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=1,
        max_size=20
    ))


# Strategy for generating store names
@st.composite
def store_name_strategy(draw):
    """生成店铺名称策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd', 'Zs')),
        min_size=1,
        max_size=50
    ))


# Strategy for generating profit values (can be positive, negative, or zero)
@st.composite
def profit_strategy(draw):
    """生成利润策略"""
    return draw(st.floats(
        min_value=-10000.0,
        max_value=10000.0,
        allow_nan=False,
        allow_infinity=False,
    ))


# Strategy for generating a single store profit entry
@st.composite
def store_profit_strategy(draw):
    """生成单个店铺利润策略"""
    store_id = draw(store_id_strategy())
    store_name = draw(store_name_strategy())
    profit = draw(profit_strategy())
    
    return {
        "store_id": store_id,
        "store_name": store_name,
        "profit": profit,
    }


# Strategy for generating a list of store profits
@st.composite
def store_profits_list_strategy(draw):
    """生成店铺利润列表策略"""
    return draw(st.lists(store_profit_strategy(), min_size=1, max_size=20))


# Feature: pdd-proxy-buying-platform, Property 9: Store Contribution Percentage Sum
# Validates: Requirements 6.4
@given(store_profits=store_profits_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_store_contribution_percentage_sum(store_profits):
    """
    Property 9: Store Contribution Percentage Sum
    
    For any set of stores with profits, the sum of all store contribution 
    percentages should equal 100% (within floating point tolerance).
    """
    # Calculate contributions using the service method
    contributions = ReportService.calculate_contributions_from_profits(store_profits)
    
    # Verify we get the same number of contributions as input stores
    assert len(contributions) == len(store_profits), \
        f"Contribution count mismatch: expected {len(store_profits)}, got {len(contributions)}"
    
    # Verify all contributions are StoreContribution objects
    for contrib in contributions:
        assert isinstance(contrib, StoreContribution)
    
    # Sum all percentages
    total_percentage = sum(c.percentage for c in contributions)
    
    # Verify sum equals 100% (within floating point tolerance)
    assert math.isclose(total_percentage, 100.0, rel_tol=1e-9), \
        f"Percentage sum mismatch: expected 100.0, got {total_percentage}"


# Additional property: Each percentage is non-negative when total profit is positive
@given(store_profits=store_profits_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_positive_profit_positive_percentage(store_profits):
    """
    Verify that when total profit is positive, stores with positive profit 
    have positive percentage.
    """
    total_profit = sum(s["profit"] for s in store_profits)
    
    # Only test when total profit is positive
    assume(total_profit > 0)
    
    contributions = ReportService.calculate_contributions_from_profits(store_profits)
    
    for i, contrib in enumerate(contributions):
        original_profit = store_profits[i]["profit"]
        if original_profit > 0:
            assert contrib.percentage > 0, \
                f"Store with positive profit should have positive percentage"


# Additional property: Profit values are preserved
@given(store_profits=store_profits_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_profit_values_preserved(store_profits):
    """
    Verify that profit values are preserved in contributions.
    """
    contributions = ReportService.calculate_contributions_from_profits(store_profits)
    
    for i, contrib in enumerate(contributions):
        expected_profit = store_profits[i]["profit"]
        assert math.isclose(contrib.profit, expected_profit, rel_tol=1e-9), \
            f"Profit mismatch: expected {expected_profit}, got {contrib.profit}"


# Additional property: Store IDs and names are preserved
@given(store_profits=store_profits_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_store_info_preserved(store_profits):
    """
    Verify that store IDs and names are preserved in contributions.
    """
    contributions = ReportService.calculate_contributions_from_profits(store_profits)
    
    for i, contrib in enumerate(contributions):
        expected_id = store_profits[i]["store_id"]
        expected_name = store_profits[i]["store_name"]
        
        assert contrib.store_id == expected_id, \
            f"Store ID mismatch: expected {expected_id}, got {contrib.store_id}"
        assert contrib.store_name == expected_name, \
            f"Store name mismatch: expected {expected_name}, got {contrib.store_name}"


# Additional property: Single store gets 100%
@given(store_profit=store_profit_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_single_store_full_percentage(store_profit):
    """
    Verify that a single store gets 100% contribution.
    """
    store_profits = [store_profit]
    contributions = ReportService.calculate_contributions_from_profits(store_profits)
    
    assert len(contributions) == 1
    assert math.isclose(contributions[0].percentage, 100.0, rel_tol=1e-9), \
        f"Single store should have 100% contribution, got {contributions[0].percentage}"
