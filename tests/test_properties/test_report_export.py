"""
Property-Based Tests for Report Export Data Integrity

Feature: pdd-proxy-buying-platform, Property 13: Report Export Data Integrity
Validates: Requirements 6.3

Property: For any report filter, the exported file (Excel/CSV) should contain 
exactly the same data as the in-memory report query result.
"""

from hypothesis import given, settings, strategies as st
from datetime import datetime, timezone, timedelta
import math

from src.services.report_service import ReportService, OrderReport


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


# Strategy for generating order IDs
@st.composite
def order_id_strategy(draw):
    """生成订单ID策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=1,
        max_size=20
    ))


# Strategy for generating order SNs
@st.composite
def order_sn_strategy(draw):
    """生成订单号策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=5,
        max_size=30
    ))


# Strategy for generating store names
@st.composite
def store_name_strategy(draw):
    """生成店铺名称策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=1,
        max_size=30
    ))


# Strategy for generating product names
@st.composite
def product_name_strategy(draw):
    """生成商品名称策略"""
    return draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd')),
        min_size=1,
        max_size=50
    ))


# Strategy for generating order status
@st.composite
def status_strategy(draw):
    """生成订单状态策略"""
    return draw(st.sampled_from(["pending", "matched", "ordered", "shipped", "completed"]))


# Strategy for generating datetime
@st.composite
def datetime_strategy(draw):
    """生成日期时间策略"""
    # Generate timestamps within a reasonable range
    timestamp = draw(st.integers(
        min_value=1609459200,  # 2021-01-01
        max_value=1893456000,  # 2030-01-01
    ))
    return datetime.fromtimestamp(timestamp, tz=timezone.utc)


# Strategy for generating a single OrderReport
@st.composite
def order_report_strategy(draw):
    """生成单个订单报表策略"""
    order_id = draw(order_id_strategy())
    order_sn = draw(order_sn_strategy())
    store_name = draw(store_name_strategy())
    product_name = draw(product_name_strategy())
    sell_price = draw(price_strategy())
    cost_price = draw(price_strategy())
    profit = sell_price - cost_price
    profit_rate = (profit / cost_price * 100) if cost_price > 0 else 0.0
    order_date = draw(datetime_strategy())
    status = draw(status_strategy())
    
    return OrderReport(
        order_id=order_id,
        order_sn=order_sn,
        store_name=store_name,
        product_name=product_name,
        sell_price=sell_price,
        cost_price=cost_price,
        profit=profit,
        profit_rate=profit_rate,
        order_date=order_date,
        status=status,
    )


# Strategy for generating a list of OrderReports
@st.composite
def order_reports_list_strategy(draw):
    """生成订单报表列表策略"""
    return draw(st.lists(order_report_strategy(), min_size=0, max_size=30))


# Feature: pdd-proxy-buying-platform, Property 13: Report Export Data Integrity
# Validates: Requirements 6.3
@given(reports=order_reports_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_report_export_data_integrity(reports):
    """
    Property 13: Report Export Data Integrity
    
    For any report filter, the exported file (Excel/CSV) should contain 
    exactly the same data as the in-memory report query result.
    """
    # Convert reports to CSV data using the service method
    csv_data = ReportService.export_reports_to_csv_data(None, reports)
    
    # Verify header row exists
    assert len(csv_data) >= 1, "CSV data should have at least a header row"
    
    # Verify header
    expected_headers = [
        "订单号", "店铺", "商品名称", "售价", 
        "成本", "利润", "利润率(%)", "订单日期", "状态"
    ]
    assert csv_data[0] == expected_headers, \
        f"Header mismatch: expected {expected_headers}, got {csv_data[0]}"
    
    # Verify data row count (header + data rows)
    assert len(csv_data) == len(reports) + 1, \
        f"Row count mismatch: expected {len(reports) + 1}, got {len(csv_data)}"
    
    # Verify each data row matches the corresponding report
    for i, report in enumerate(reports):
        row = csv_data[i + 1]  # Skip header
        
        # Verify order_sn
        assert row[0] == report.order_sn, \
            f"Order SN mismatch at row {i}: expected {report.order_sn}, got {row[0]}"
        
        # Verify store_name
        assert row[1] == report.store_name, \
            f"Store name mismatch at row {i}: expected {report.store_name}, got {row[1]}"
        
        # Verify product_name
        assert row[2] == report.product_name, \
            f"Product name mismatch at row {i}: expected {report.product_name}, got {row[2]}"
        
        # Verify sell_price
        assert row[3] == str(report.sell_price), \
            f"Sell price mismatch at row {i}: expected {report.sell_price}, got {row[3]}"
        
        # Verify cost_price
        assert row[4] == str(report.cost_price), \
            f"Cost price mismatch at row {i}: expected {report.cost_price}, got {row[4]}"
        
        # Verify profit
        assert row[5] == str(report.profit), \
            f"Profit mismatch at row {i}: expected {report.profit}, got {row[5]}"
        
        # Verify profit_rate (rounded to 2 decimal places)
        expected_profit_rate = str(round(report.profit_rate, 2))
        assert row[6] == expected_profit_rate, \
            f"Profit rate mismatch at row {i}: expected {expected_profit_rate}, got {row[6]}"
        
        # Verify order_date
        expected_date = report.order_date.strftime("%Y-%m-%d %H:%M:%S")
        assert row[7] == expected_date, \
            f"Order date mismatch at row {i}: expected {expected_date}, got {row[7]}"
        
        # Verify status
        assert row[8] == report.status, \
            f"Status mismatch at row {i}: expected {report.status}, got {row[8]}"


# Additional property: Empty reports produce only header
@given(st.just([]))
@settings(max_examples=10, deadline=timedelta(seconds=5))
def test_empty_reports_header_only(reports):
    """
    Verify that empty report list produces only header row.
    """
    csv_data = ReportService.export_reports_to_csv_data(None, reports)
    
    assert len(csv_data) == 1, "Empty reports should produce only header row"
    
    expected_headers = [
        "订单号", "店铺", "商品名称", "售价", 
        "成本", "利润", "利润率(%)", "订单日期", "状态"
    ]
    assert csv_data[0] == expected_headers


# Additional property: Single report produces header + one data row
@given(report=order_report_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=5))
def test_single_report_one_data_row(report):
    """
    Verify that single report produces header + one data row.
    """
    reports = [report]
    csv_data = ReportService.export_reports_to_csv_data(None, reports)
    
    assert len(csv_data) == 2, "Single report should produce header + one data row"
    
    # Verify the data row contains the report data
    row = csv_data[1]
    assert row[0] == report.order_sn
    assert row[1] == report.store_name
    assert row[2] == report.product_name


# Additional property: All columns are present in each row
@given(reports=order_reports_list_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_all_columns_present(reports):
    """
    Verify that all rows have the same number of columns.
    """
    csv_data = ReportService.export_reports_to_csv_data(None, reports)
    
    expected_column_count = 9  # Number of columns in the report
    
    for i, row in enumerate(csv_data):
        assert len(row) == expected_column_count, \
            f"Row {i} has {len(row)} columns, expected {expected_column_count}"
