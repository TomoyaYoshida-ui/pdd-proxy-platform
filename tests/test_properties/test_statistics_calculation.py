"""
Property-Based Tests for Statistics Calculation Accuracy

Feature: pdd-proxy-buying-platform, Property 8: Statistics Calculation Accuracy
Validates: Requirements 6.1, 6.2

Property: For any set of completed orders, the dashboard statistics should 
accurately reflect: orderCount = count of orders, revenue = sum of sellPrices,
cost = sum of sourcePrices, profit = revenue - cost.
"""

from hypothesis import given, settings, strategies as st
from datetime import timedelta
import math

from src.services.report_service import ReportService, PeriodStats


# Strategy for generating valid prices (positive floats)
@st.composite
def price_strategy(draw):
    """生成有效价格策略"""
    return draw(st.floats(
        min_value=0.01,
        max_value=10000.0,
        allow_nan=False,
        allow_infinity=False,
    ))


# Strategy for generating valid quantities (positive integers)
@st.composite
def quantity_strategy(draw):
    """生成有效数量策略"""
    return draw(st.integers(min_value=1, max_value=100))


# Strategy for generating a single order
@st.composite
def order_strategy(draw):
    """生成单个订单策略"""
    sell_price = draw(price_strategy())
    cost_price = draw(price_strategy())
    quantity = draw(quantity_strategy())
    
    return {
        "sell_price": sell_price,
        "cost_price": cost_price,
        "quantity": quantity,
    }


# Strategy for generating a list of orders
@st.composite
def orders_list_strategy(draw):
    """生成订单列表策略"""
    return draw(st.lists(order_strategy(), min_size=0, max_size=50))


# Feature: pdd-proxy-buying-platform, Property 8: Statistics Calculation Accuracy
# Validates: Requirements 6.1, 6.2
@given(orders=orders_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_statistics_calculation_accuracy(orders):
    """
    Property 8: Statistics Calculation Accuracy
    
    For any set of completed orders, the dashboard statistics should 
    accurately reflect: orderCount = count of orders, revenue = sum of sellPrices,
    cost = sum of sourcePrices, profit = revenue - cost.
    """
    # Calculate expected values manually
    expected_order_count = len(orders)
    expected_revenue = sum(o["sell_price"] * o["quantity"] for o in orders)
    expected_cost = sum(o["cost_price"] * o["quantity"] for o in orders)
    expected_profit = expected_revenue - expected_cost
    
    # Use the service method to calculate stats
    result = ReportService.calculate_stats_from_orders(None, orders)
    
    # Verify the result is a PeriodStats object
    assert isinstance(result, PeriodStats)
    
    # Verify order count
    assert result.order_count == expected_order_count, \
        f"Order count mismatch: expected {expected_order_count}, got {result.order_count}"
    
    # Verify revenue calculation
    assert math.isclose(result.revenue, expected_revenue, rel_tol=1e-9), \
        f"Revenue mismatch: expected {expected_revenue}, got {result.revenue}"
    
    # Verify cost calculation
    assert math.isclose(result.cost, expected_cost, rel_tol=1e-9), \
        f"Cost mismatch: expected {expected_cost}, got {result.cost}"
    
    # Verify profit calculation: profit = revenue - cost
    assert math.isclose(result.profit, expected_profit, rel_tol=1e-9), \
        f"Profit mismatch: expected {expected_profit}, got {result.profit}"


# Additional property: Profit rate calculation
@given(orders=orders_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_profit_rate_calculation(orders):
    """
    Verify that profit rate is calculated correctly as (profit / cost) * 100.
    """
    result = ReportService.calculate_stats_from_orders(None, orders)
    
    if result.cost > 0:
        expected_profit_rate = (result.profit / result.cost) * 100
        assert math.isclose(result.profit_rate, expected_profit_rate, rel_tol=1e-9), \
            f"Profit rate mismatch: expected {expected_profit_rate}, got {result.profit_rate}"
    else:
        # When cost is 0, profit rate should be 0
        assert result.profit_rate == 0.0, \
            f"Profit rate should be 0 when cost is 0, got {result.profit_rate}"


# Additional property: Empty orders should have zero stats
@given(st.just([]))
@settings(max_examples=10, deadline=timedelta(seconds=5))
def test_empty_orders_zero_stats(orders):
    """
    Verify that empty order list produces zero stats.
    """
    result = ReportService.calculate_stats_from_orders(None, orders)
    
    assert result.order_count == 0
    assert result.revenue == 0.0
    assert result.cost == 0.0
    assert result.profit == 0.0
    assert result.profit_rate == 0.0


# Additional property: Single order stats
@given(order=order_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_single_order_stats(order):
    """
    Verify that single order produces correct stats.
    """
    orders = [order]
    result = ReportService.calculate_stats_from_orders(None, orders)
    
    expected_revenue = order["sell_price"] * order["quantity"]
    expected_cost = order["cost_price"] * order["quantity"]
    expected_profit = expected_revenue - expected_cost
    
    assert result.order_count == 1
    assert math.isclose(result.revenue, expected_revenue, rel_tol=1e-9)
    assert math.isclose(result.cost, expected_cost, rel_tol=1e-9)
    assert math.isclose(result.profit, expected_profit, rel_tol=1e-9)
