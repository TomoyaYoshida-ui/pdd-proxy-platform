"""
Property-Based Tests for Price Difference Calculation

Feature: pdd-proxy-buying-platform, Property 5: Price Difference Calculation Accuracy
Validates: Requirements 3.3

Property: For any sell price and source price, the calculated price difference 
should equal (sellPrice - sourcePrice) and profit rate should equal 
((sellPrice - sourcePrice) / sourcePrice * 100).
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import timedelta
import math

from src.services.crawler_service import CrawlerService
from src.crawlers import PriceDiff


# Strategy for generating valid prices (positive floats)
@st.composite
def price_strategy(draw):
    """生成有效价格策略"""
    # Generate positive floats with reasonable precision
    return draw(st.floats(
        min_value=0.01,
        max_value=100000.0,
        allow_nan=False,
        allow_infinity=False,
    ))


# Strategy for generating price pairs
@st.composite
def price_pair_strategy(draw):
    """生成价格对策略"""
    sell_price = draw(price_strategy())
    source_price = draw(price_strategy())
    return sell_price, source_price


# Feature: pdd-proxy-buying-platform, Property 5: Price Difference Calculation Accuracy
# Validates: Requirements 3.3
@given(prices=price_pair_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_price_diff_calculation_accuracy(prices):
    """
    Property 5: Price Difference Calculation Accuracy
    
    For any sell price and source price, the calculated price difference 
    should equal (sellPrice - sourcePrice) and profit rate should equal 
    ((sellPrice - sourcePrice) / sourcePrice * 100).
    """
    sell_price, source_price = prices
    
    # Create a mock session (not needed for calculate_price_diff)
    # The calculate_price_diff method doesn't use the session
    result = CrawlerService.calculate_price_diff(None, sell_price, source_price)
    
    # Verify the result is a PriceDiff object
    assert isinstance(result, PriceDiff)
    
    # Verify sell_price is preserved
    assert result.sell_price == sell_price
    
    # Verify source_price is preserved
    assert result.source_price == source_price
    
    # Verify diff calculation: diff = sellPrice - sourcePrice
    expected_diff = sell_price - source_price
    assert math.isclose(result.diff, expected_diff, rel_tol=1e-9), \
        f"Diff mismatch: expected {expected_diff}, got {result.diff}"
    
    # Verify profit rate calculation: profit_rate = (diff / sourcePrice) * 100
    expected_profit_rate = (expected_diff / source_price) * 100
    assert math.isclose(result.profit_rate, expected_profit_rate, rel_tol=1e-9), \
        f"Profit rate mismatch: expected {expected_profit_rate}, got {result.profit_rate}"


# Additional property: Profit rate sign matches diff sign
@given(prices=price_pair_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_profit_rate_sign_matches_diff_sign(prices):
    """
    Verify that the profit rate sign matches the diff sign.
    Positive diff (profit) should have positive profit rate.
    Negative diff (loss) should have negative profit rate.
    """
    sell_price, source_price = prices
    
    result = CrawlerService.calculate_price_diff(None, sell_price, source_price)
    
    # If diff is positive, profit_rate should be positive
    if result.diff > 0:
        assert result.profit_rate > 0, "Positive diff should have positive profit rate"
    # If diff is negative, profit_rate should be negative
    elif result.diff < 0:
        assert result.profit_rate < 0, "Negative diff should have negative profit rate"
    # If diff is zero, profit_rate should be zero
    else:
        assert result.profit_rate == 0, "Zero diff should have zero profit rate"


# Additional property: Profit rate is proportional to diff
@given(
    source_price=price_strategy(),
    diff_multiplier=st.floats(min_value=0.01, max_value=10.0, allow_nan=False, allow_infinity=False)
)
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_profit_rate_proportional_to_diff(source_price, diff_multiplier):
    """
    Verify that doubling the diff doubles the profit rate (for same source price).
    """
    # Ensure diff_multiplier is significant enough to avoid floating point issues
    assume(abs(diff_multiplier) >= 0.001)
    
    # Calculate two scenarios with different diffs
    sell_price_1 = source_price + source_price * diff_multiplier
    sell_price_2 = source_price + source_price * diff_multiplier * 2
    
    # Skip if prices would be negative
    assume(sell_price_1 > 0)
    assume(sell_price_2 > 0)
    
    result_1 = CrawlerService.calculate_price_diff(None, sell_price_1, source_price)
    result_2 = CrawlerService.calculate_price_diff(None, sell_price_2, source_price)
    
    # The profit rate should double when diff doubles
    # Use a more relaxed tolerance for floating point comparison
    if abs(result_1.profit_rate) >= 0.001:
        ratio = result_2.profit_rate / result_1.profit_rate
        assert math.isclose(ratio, 2.0, rel_tol=1e-6), \
            f"Profit rate should double when diff doubles: ratio = {ratio}"
