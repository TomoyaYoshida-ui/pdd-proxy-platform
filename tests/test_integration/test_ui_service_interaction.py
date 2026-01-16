"""集成测试 - UI与服务层交互测试

测试UI组件与后端服务的交互。
注意：这些测试不需要实际显示UI，只测试数据流和逻辑。
"""

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.models.database import Base
from src.services.security_service import SecurityService
from src.services.store_service import StoreService, StoreStatus
from src.services.order_service import OrderService, OrderStatus, OrderFilter
from src.services.crawler_service import CrawlerService
from src.services.report_service import ReportService, ReportFilter


@pytest.fixture
def ui_test_db():
    """创建UI测试用数据库"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def ui_security_service(ui_test_db):
    """创建安全服务"""
    service = SecurityService(ui_test_db)
    service.set_master_password("ui_test_password")
    return service


class TestStoreViewInteraction:
    """测试店铺视图与服务交互"""
    
    def test_store_list_display_data(self, ui_test_db, ui_security_service):
        """测试店铺列表显示数据"""
        store_service = StoreService(ui_test_db, ui_security_service)
        
        # 添加测试店铺
        store1 = store_service.add_store(
            name="店铺1",
            access_token="token1",
            refresh_token="refresh1",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        store2 = store_service.add_store(
            name="店铺2",
            access_token="token2",
            refresh_token="refresh2",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
        
        # 模拟UI获取店铺列表
        stores = store_service.list_stores()
        
        # 验证数据可用于UI显示
        assert len(stores) == 2
        for store in stores:
            assert store.id is not None
            assert store.name is not None
            assert store.status is not None
            assert store.token_expire_at is not None
    
    def test_store_stats_for_card(self, ui_test_db, ui_security_service):
        """测试店铺卡片统计数据"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        
        # 添加店铺
        store = store_service.add_store(
            name="统计测试店铺",
            access_token="stats_token",
            refresh_token="stats_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        # 添加订单
        for i in range(5):
            order_service.create_order(
                store_id=store.id,
                order_sn=f"STATS_{i:03d}",
                product_name=f"商品{i}",
                quantity=1,
                sell_price=100.0,
                buyer_name=f"买家{i}",
                buyer_phone=f"1380000000{i}",
                buyer_address=f"地址{i}",
            )
        
        # 模拟UI获取店铺统计
        stats = store_service.get_store_stats(store.id)
        
        # 验证统计数据可用于UI显示
        assert stats.store_id == store.id
        assert stats.total_orders == 5
        assert stats.pending_orders == 5
        assert stats.total_revenue == 500.0


class TestOrderViewInteraction:
    """测试订单视图与服务交互"""
    
    def test_order_table_data(self, ui_test_db, ui_security_service):
        """测试订单表格数据"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        
        # 添加店铺和订单
        store = store_service.add_store(
            name="订单表格测试店铺",
            access_token="table_token",
            refresh_token="table_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        for i in range(10):
            order_service.create_order(
                store_id=store.id,
                order_sn=f"TABLE_{i:03d}",
                product_name=f"商品{i}",
                product_spec=f"规格{i}",
                quantity=i + 1,
                sell_price=100.0 + i * 10,
                buyer_name=f"买家{i}",
                buyer_phone=f"1380000000{i}",
                buyer_address=f"地址{i}",
            )
        
        # 模拟UI分页获取订单
        orders, total = order_service.list_orders(page=1, page_size=5)
        
        # 验证分页数据
        assert len(orders) == 5
        assert total == 10
        
        # 验证订单数据可用于表格显示
        for order in orders:
            assert order.id is not None
            assert order.order_sn is not None
            assert order.product_name is not None
            assert order.status is not None
            assert order.sell_price is not None
    
    def test_order_filter_bar(self, ui_test_db, ui_security_service):
        """测试订单筛选栏"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        
        # 添加店铺
        store = store_service.add_store(
            name="筛选测试店铺",
            access_token="filter_token",
            refresh_token="filter_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        # 添加不同状态的订单
        order1 = order_service.create_order(
            store_id=store.id,
            order_sn="FILTER_001",
            product_name="待处理商品",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家1",
            buyer_phone="13800000001",
            buyer_address="地址1",
        )
        
        order2 = order_service.create_order(
            store_id=store.id,
            order_sn="FILTER_002",
            product_name="已匹配商品",
            quantity=1,
            sell_price=200.0,
            buyer_name="买家2",
            buyer_phone="13800000002",
            buyer_address="地址2",
        )
        # 手动更新状态（模拟匹配操作）
        order_service.update_order_status(order2.id, OrderStatus.MATCHED)
        
        # 模拟UI筛选 - 按状态筛选
        filter_pending = OrderFilter(status=OrderStatus.PENDING)
        pending_orders, pending_total = order_service.list_orders(filter_pending)
        assert pending_total == 1
        assert pending_orders[0].status == OrderStatus.PENDING
        
        filter_matched = OrderFilter(status=OrderStatus.MATCHED)
        matched_orders, matched_total = order_service.list_orders(filter_matched)
        assert matched_total == 1
        assert matched_orders[0].status == OrderStatus.MATCHED
        
        # 模拟UI筛选 - 按关键词筛选
        filter_keyword = OrderFilter(keyword="待处理")
        keyword_orders, keyword_total = order_service.list_orders(filter_keyword)
        assert keyword_total == 1
        assert "待处理" in keyword_orders[0].product_name


class TestDashboardViewInteraction:
    """测试仪表盘视图与服务交互"""
    
    def test_dashboard_stats_cards(self, ui_test_db, ui_security_service):
        """测试仪表盘统计卡片数据"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        report_service = ReportService(ui_test_db)
        
        # 添加店铺和订单
        store = store_service.add_store(
            name="仪表盘测试店铺",
            access_token="dashboard_token",
            refresh_token="dashboard_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        for i in range(3):
            order_service.create_order(
                store_id=store.id,
                order_sn=f"DASH_{i:03d}",
                product_name=f"商品{i}",
                quantity=1,
                sell_price=100.0,
                buyer_name=f"买家{i}",
                buyer_phone=f"1380000000{i}",
                buyer_address=f"地址{i}",
            )
        
        # 模拟UI获取仪表盘数据
        dashboard = report_service.get_dashboard_stats()
        
        # 验证数据可用于UI显示
        assert dashboard.today is not None
        assert dashboard.this_week is not None
        assert dashboard.this_month is not None
        assert dashboard.pending_orders_count == 3
        
        # 验证统计数据结构
        assert hasattr(dashboard.today, 'order_count')
        assert hasattr(dashboard.today, 'revenue')
        assert hasattr(dashboard.today, 'profit')


class TestSearchViewInteraction:
    """测试商品搜索视图与服务交互"""
    
    def test_price_diff_calculation(self, ui_test_db):
        """测试价格差计算"""
        crawler_service = CrawlerService(ui_test_db)
        
        # 模拟UI计算价格差
        price_diff = crawler_service.calculate_price_diff(
            sell_price=99.9,
            source_price=59.9,
        )
        
        # 验证计算结果
        assert price_diff.sell_price == 99.9
        assert price_diff.source_price == 59.9
        assert abs(price_diff.diff - 40.0) < 0.01
        assert price_diff.profit_rate > 0
    
    @pytest.mark.asyncio
    async def test_platform_priority_config(self, ui_test_db):
        """测试平台优先级配置"""
        crawler_service = CrawlerService(ui_test_db)
        
        # 模拟UI获取平台优先级 (async method)
        priorities = await crawler_service.get_platform_priority()
        
        # 验证返回的是平台列表
        assert isinstance(priorities, list)


class TestReportViewInteraction:
    """测试报表视图与服务交互"""
    
    def test_report_table_data(self, ui_test_db, ui_security_service):
        """测试报表表格数据"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        report_service = ReportService(ui_test_db)
        
        # 添加店铺和订单
        store = store_service.add_store(
            name="报表测试店铺",
            access_token="report_token",
            refresh_token="report_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        for i in range(5):
            order_service.create_order(
                store_id=store.id,
                order_sn=f"REPORT_{i:03d}",
                product_name=f"商品{i}",
                quantity=1,
                sell_price=100.0 + i * 10,
                buyer_name=f"买家{i}",
                buyer_phone=f"1380000000{i}",
                buyer_address=f"地址{i}",
            )
        
        # 模拟UI获取报表数据
        now = datetime.now(timezone.utc)
        report_filter = ReportFilter(
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=1),
        )
        reports = report_service.get_order_report(report_filter)
        
        # 验证报表数据可用于表格显示
        assert len(reports) == 5
        for report in reports:
            assert report.order_id is not None
            assert report.order_sn is not None
            assert report.store_name is not None
            assert report.product_name is not None
            assert report.sell_price is not None


class TestSettingsViewInteraction:
    """测试设置视图与服务交互"""
    
    def test_password_change(self, ui_test_db):
        """测试密码修改"""
        security_service = SecurityService(ui_test_db)
        
        # 设置初始密码
        security_service.set_master_password("old_password")
        
        # 验证旧密码
        assert security_service.verify_password("old_password") == True
        
        # 注意：当前实现不支持修改密码，这里只测试验证功能
        # 实际UI中需要实现change_password方法
    
    def test_lockout_status(self, ui_test_db):
        """测试锁定状态显示"""
        security_service = SecurityService(ui_test_db)
        security_service.set_master_password("test_password")
        
        # 模拟多次错误密码
        for _ in range(5):
            security_service.verify_password("wrong_password")
        
        # 模拟UI检查锁定状态
        is_locked = security_service.is_locked()
        remaining_time = security_service.get_lockout_remaining_time()
        
        assert is_locked == True
        assert remaining_time > 0


class TestDataConsistency:
    """测试数据一致性"""
    
    def test_order_status_sync(self, ui_test_db, ui_security_service):
        """测试订单状态在不同视图间的一致性"""
        store_service = StoreService(ui_test_db, ui_security_service)
        order_service = OrderService(ui_test_db)
        report_service = ReportService(ui_test_db)
        
        # 添加店铺和订单
        store = store_service.add_store(
            name="一致性测试店铺",
            access_token="consistency_token",
            refresh_token="consistency_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        order = order_service.create_order(
            store_id=store.id,
            order_sn="CONSISTENCY_001",
            product_name="一致性测试商品",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家",
            buyer_phone="13800000000",
            buyer_address="地址",
        )
        
        # 从订单视图获取
        order_view_data = order_service.get_order(order.id)
        assert order_view_data.status == OrderStatus.PENDING
        
        # 从店铺统计获取
        store_stats = store_service.get_store_stats(store.id)
        assert store_stats.pending_orders == 1
        
        # 从仪表盘获取
        dashboard = report_service.get_dashboard_stats()
        assert dashboard.pending_orders_count == 1
        
        # 更新订单状态
        order_service.update_order_status(order.id, OrderStatus.MATCHED)
        
        # 验证所有视图数据一致更新
        order_view_data = order_service.get_order(order.id)
        assert order_view_data.status == OrderStatus.MATCHED
        
        store_stats = store_service.get_store_stats(store.id)
        assert store_stats.pending_orders == 0
        
        dashboard = report_service.get_dashboard_stats()
        assert dashboard.pending_orders_count == 0
