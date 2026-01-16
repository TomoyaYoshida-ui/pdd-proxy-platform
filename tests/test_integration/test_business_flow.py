"""集成测试 - 完整业务流程测试

测试从店铺添加到订单完成的完整业务流程。
"""

import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.models.database import Base
from src.services.security_service import SecurityService
from src.services.store_service import StoreService, StoreStatus
from src.services.order_service import OrderService, OrderStatus
from src.services.proxy_order_service import ProxyOrderService, ProxyOrderStatus, ShippingAddress
from src.services.logistics_service import LogisticsService, LogisticsStatus
from src.services.report_service import ReportService, ReportFilter
from src.crawlers.base_crawler import SourcePlatform, SourceProduct


@pytest.fixture
def integration_db():
    """创建集成测试用数据库"""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def security_service(integration_db):
    """创建安全服务"""
    service = SecurityService(integration_db)
    service.set_master_password("test_password_123")
    return service


@pytest.fixture
def store_service(integration_db, security_service):
    """创建店铺服务"""
    return StoreService(integration_db, security_service)


@pytest.fixture
def order_service(integration_db):
    """创建订单服务"""
    return OrderService(integration_db)


@pytest.fixture
def proxy_order_service(integration_db):
    """创建代下单服务"""
    return ProxyOrderService(integration_db)


@pytest.fixture
def logistics_service(integration_db):
    """创建物流服务"""
    return LogisticsService(integration_db)


@pytest.fixture
def report_service(integration_db):
    """创建报表服务"""
    return ReportService(integration_db)


class TestCompleteBusinessFlow:
    """测试完整业务流程"""
    
    def test_store_to_order_flow(
        self,
        store_service,
        order_service,
        proxy_order_service,
        logistics_service,
        report_service,
    ):
        """测试从店铺添加到订单完成的完整流程
        
        流程:
        1. 添加店铺
        2. 创建订单
        3. 匹配商品
        4. 代下单
        5. 物流同步
        6. 生成报表
        """
        # 1. 添加店铺
        store = store_service.add_store(
            name="测试店铺",
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        assert store.id is not None
        assert store.name == "测试店铺"
        assert store.status == StoreStatus.ACTIVE
        
        # 验证店铺可以被查询
        stores = store_service.list_stores()
        assert len(stores) == 1
        assert stores[0].id == store.id
        
        # 2. 创建订单
        order = order_service.create_order(
            store_id=store.id,
            order_sn="PDD202501150001",
            product_name="测试商品",
            product_spec="红色 XL",
            quantity=2,
            sell_price=99.9,
            buyer_name="张三",
            buyer_phone="13800138000",
            buyer_address="北京市朝阳区xxx街道xxx号",
            buyer_remark="请尽快发货",
        )
        assert order.id is not None
        assert order.status == OrderStatus.PENDING
        assert order.sell_price == 99.9
        
        # 验证订单可以被查询
        retrieved_order = order_service.get_order(order.id)
        assert retrieved_order.order_sn == "PDD202501150001"
        
        # 3. 匹配商品
        source_product = SourceProduct(
            id="tb_123456",
            platform=SourcePlatform.TAOBAO,
            product_url="https://item.taobao.com/item.htm?id=123456",
            title="同款商品",
            price=59.9,
            original_price=79.9,
            sales=1000,
            shop_name="优质货源店",
            shop_rating=4.8,
            image_url="https://img.alicdn.com/xxx.jpg",
            specs=[],
            crawled_at=datetime.now(timezone.utc),
        )
        
        match = proxy_order_service.match_order(
            pdd_order_id=order.id,
            source_product=source_product,
            spec="红色 XL",
        )
        assert match.id is not None
        assert match.source_price == 59.9
        
        # 验证订单状态已更新
        updated_order = order_service.get_order(order.id)
        assert updated_order.status == OrderStatus.MATCHED
        
        # 4. 代下单
        shipping_address = ShippingAddress(
            name="张三",
            phone="13800138000",
            province="北京市",
            city="北京市",
            district="朝阳区",
            address="xxx街道xxx号",
        )
        
        proxy_order = proxy_order_service.create_proxy_order(
            match_id=match.id,
            shipping_address=shipping_address,
        )
        assert proxy_order.id is not None
        assert proxy_order.status == ProxyOrderStatus.ORDERED
        assert proxy_order.source_order_sn is not None
        
        # 验证订单状态已更新
        updated_order = order_service.get_order(order.id)
        assert updated_order.status == OrderStatus.ORDERED
        
        # 5. 物流同步
        logistics = logistics_service.fetch_logistics(proxy_order.id)
        assert logistics.id is not None
        assert logistics.tracking_number is not None
        assert logistics.synced_to_pdd == False
        
        # 同步到拼多多
        sync_result = logistics_service.sync_to_pdd(logistics.id)
        assert sync_result.success == True
        
        # 验证物流状态
        updated_logistics = logistics_service.get_logistics_by_id(logistics.id)
        assert updated_logistics.synced_to_pdd == True
        
        # 验证订单状态已更新为已发货
        updated_order = order_service.get_order(order.id)
        assert updated_order.status == OrderStatus.SHIPPED
        
        # 6. 完成订单并生成报表
        order_service.update_order_status(order.id, OrderStatus.COMPLETED)
        
        # 获取报表
        now = datetime.now(timezone.utc)
        report_filter = ReportFilter(
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=1),
        )
        reports = report_service.get_order_report(report_filter)
        assert len(reports) == 1
        assert reports[0].order_sn == "PDD202501150001"
        assert reports[0].sell_price == 99.9
        assert reports[0].cost_price == 59.9
        
        # 验证利润计算
        expected_profit = (99.9 - 59.9) * 2  # 单价差 * 数量
        assert abs(reports[0].profit - expected_profit) < 0.01


class TestMultiStoreFlow:
    """测试多店铺业务流程"""
    
    def test_multiple_stores_orders(
        self,
        store_service,
        order_service,
        report_service,
    ):
        """测试多店铺订单管理"""
        # 添加多个店铺
        store1 = store_service.add_store(
            name="店铺A",
            access_token="token_a",
            refresh_token="refresh_a",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        store2 = store_service.add_store(
            name="店铺B",
            access_token="token_b",
            refresh_token="refresh_b",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        # 为每个店铺创建订单
        order1 = order_service.create_order(
            store_id=store1.id,
            order_sn="PDD_A_001",
            product_name="商品A",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家1",
            buyer_phone="13800000001",
            buyer_address="地址1",
        )
        
        order2 = order_service.create_order(
            store_id=store2.id,
            order_sn="PDD_B_001",
            product_name="商品B",
            quantity=1,
            sell_price=200.0,
            buyer_name="买家2",
            buyer_phone="13800000002",
            buyer_address="地址2",
        )
        
        # 验证店铺统计
        stats1 = store_service.get_store_stats(store1.id)
        assert stats1.total_orders == 1
        assert stats1.pending_orders == 1
        
        stats2 = store_service.get_store_stats(store2.id)
        assert stats2.total_orders == 1
        assert stats2.pending_orders == 1
        
        # 验证订单筛选
        from src.services.order_service import OrderFilter
        
        filter1 = OrderFilter(store_id=store1.id)
        orders1, total1 = order_service.list_orders(filter1)
        assert total1 == 1
        assert orders1[0].store_id == store1.id
        
        filter2 = OrderFilter(store_id=store2.id)
        orders2, total2 = order_service.list_orders(filter2)
        assert total2 == 1
        assert orders2[0].store_id == store2.id


class TestBatchOperations:
    """测试批量操作"""
    
    def test_batch_match_and_order(
        self,
        store_service,
        order_service,
        proxy_order_service,
    ):
        """测试批量匹配和下单"""
        # 创建店铺
        store = store_service.add_store(
            name="批量测试店铺",
            access_token="batch_token",
            refresh_token="batch_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        # 创建多个订单
        orders = []
        for i in range(3):
            order = order_service.create_order(
                store_id=store.id,
                order_sn=f"BATCH_{i:03d}",
                product_name=f"批量商品{i}",
                quantity=1,
                sell_price=100.0 + i * 10,
                buyer_name=f"买家{i}",
                buyer_phone=f"1380000000{i}",
                buyer_address=f"地址{i}",
            )
            orders.append(order)
        
        # 创建来源商品
        source_products = []
        for i in range(3):
            product = SourceProduct(
                id=f"src_{i}",
                platform=SourcePlatform.ALIBABA_1688,
                product_url=f"https://detail.1688.com/offer/{i}.html",
                title=f"来源商品{i}",
                price=50.0 + i * 5,
                original_price=60.0 + i * 5,
                sales=100 * (i + 1),
                shop_name=f"供应商{i}",
                shop_rating=4.5,
                image_url=f"https://img.1688.com/{i}.jpg",
                specs=[],
                crawled_at=datetime.now(timezone.utc),
            )
            source_products.append(product)
        
        # 批量匹配
        match_data = [
            {
                "pdd_order_id": orders[i].id,
                "source_product": source_products[i],
            }
            for i in range(3)
        ]
        
        batch_match_result = proxy_order_service.batch_match(match_data)
        assert len(batch_match_result.success) == 3
        assert len(batch_match_result.failed) == 0
        
        # 验证所有订单状态已更新
        for order in orders:
            updated = order_service.get_order(order.id)
            assert updated.status == OrderStatus.MATCHED
        
        # 批量下单
        match_ids = [m.id for m in batch_match_result.success]
        batch_order_result = proxy_order_service.batch_order(match_ids)
        
        assert len(batch_order_result.success) == 3
        assert len(batch_order_result.failed) == 0
        
        # 验证所有订单状态已更新
        for order in orders:
            updated = order_service.get_order(order.id)
            assert updated.status == OrderStatus.ORDERED


class TestErrorHandling:
    """测试错误处理"""
    
    def test_invalid_order_status_transition(self, store_service, order_service):
        """测试无效的订单状态转换"""
        store = store_service.add_store(
            name="错误测试店铺",
            access_token="error_token",
            refresh_token="error_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        order = order_service.create_order(
            store_id=store.id,
            order_sn="ERROR_001",
            product_name="测试商品",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家",
            buyer_phone="13800000000",
            buyer_address="地址",
        )
        
        # 尝试无效的状态转换 (pending -> shipped)
        from src.services.order_service import InvalidStatusTransitionError
        
        with pytest.raises(InvalidStatusTransitionError):
            order_service.update_order_status(order.id, OrderStatus.SHIPPED)
    
    def test_duplicate_order_sn(self, store_service, order_service):
        """测试重复订单号"""
        store = store_service.add_store(
            name="重复测试店铺",
            access_token="dup_token",
            refresh_token="dup_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        # 创建第一个订单
        order_service.create_order(
            store_id=store.id,
            order_sn="DUP_001",
            product_name="商品1",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家",
            buyer_phone="13800000000",
            buyer_address="地址",
        )
        
        # 尝试创建相同订单号的订单
        from src.services.order_service import OrderValidationError
        
        with pytest.raises(OrderValidationError):
            order_service.create_order(
                store_id=store.id,
                order_sn="DUP_001",
                product_name="商品2",
                quantity=1,
                sell_price=200.0,
                buyer_name="买家2",
                buyer_phone="13800000001",
                buyer_address="地址2",
            )
    
    def test_match_already_ordered(self, store_service, order_service, proxy_order_service):
        """测试已下单订单不能重新匹配"""
        store = store_service.add_store(
            name="匹配测试店铺",
            access_token="match_token",
            refresh_token="match_refresh",
            token_expire_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        
        order = order_service.create_order(
            store_id=store.id,
            order_sn="MATCH_001",
            product_name="商品",
            quantity=1,
            sell_price=100.0,
            buyer_name="买家",
            buyer_phone="13800000000",
            buyer_address="地址",
        )
        
        source_product = SourceProduct(
            id="src_match",
            platform=SourcePlatform.TAOBAO,
            product_url="https://item.taobao.com/item.htm?id=match",
            title="来源商品",
            price=50.0,
            original_price=60.0,
            sales=100,
            shop_name="供应商",
            shop_rating=4.5,
            image_url="https://img.alicdn.com/match.jpg",
            specs=[],
            crawled_at=datetime.now(timezone.utc),
        )
        
        # 匹配并下单
        match = proxy_order_service.match_order(order.id, source_product)
        shipping_address = ShippingAddress(
            name="买家",
            phone="13800000000",
            province="省",
            city="市",
            district="区",
            address="地址",
        )
        proxy_order_service.create_proxy_order(match.id, shipping_address)
        
        # 尝试重新匹配已下单的订单
        from src.services.proxy_order_service import InvalidOrderStatusError
        
        with pytest.raises(InvalidOrderStatusError):
            proxy_order_service.match_order(order.id, source_product)
