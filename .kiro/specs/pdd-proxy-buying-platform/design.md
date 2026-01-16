# Design Document: 拼多多代买管理平台

## Overview

拼多多代买管理平台是一款基于 PyQt6 的跨平台桌面应用，采用 MVC 架构。使用 Python 作为开发语言，PyQt6 构建用户界面，SQLite 作为本地数据库存储数据。

系统核心流程：
1. 用户添加拼多多店铺并授权
2. 系统自动同步店铺订单
3. 用户搜索来源平台商品并匹配订单
4. 系统代下单并跟踪物流
5. 物流信息自动同步回拼多多
6. 系统统计利润并生成报表

## Architecture

```mermaid
graph TB
    subgraph PyQt6 Desktop App
        UI[PyQt6 UI Layer]
        Controllers[Controllers]
        Models[Data Models]
    end
    
    subgraph Core Services
        StoreService[Store Service]
        OrderService[Order Service]
        CrawlerService[Crawler Service]
        ProxyOrderService[Proxy Order Service]
        LogisticsService[Logistics Service]
        ReportService[Report Service]
    end
    
    subgraph Data Layer
        DB[(SQLite Database)]
        Crypto[Crypto Module]
    end

    subgraph External APIs
        PDD[拼多多 API]
        TB[淘宝 API/爬虫]
        ALI[1688 API/爬虫]
        JD[京东 API/爬虫]
    end
    
    UI --> Controllers
    Controllers --> Models
    Controllers --> StoreService
    Controllers --> OrderService
    Controllers --> CrawlerService
    Controllers --> ProxyOrderService
    Controllers --> LogisticsService
    Controllers --> ReportService
    
    Models --> DB
    StoreService --> DB
    OrderService --> DB
    ProxyOrderService --> DB
    LogisticsService --> DB
    ReportService --> DB
    
    StoreService --> Crypto
    
    StoreService --> PDD
    OrderService --> PDD
    CrawlerService --> TB
    CrawlerService --> ALI
    CrawlerService --> JD
    ProxyOrderService --> TB
    ProxyOrderService --> ALI
    ProxyOrderService --> JD
    LogisticsService --> PDD
```

## Technology Stack

- **GUI Framework**: PyQt6
- **Language**: Python 3.11+
- **Database**: SQLite with SQLAlchemy ORM
- **HTTP Client**: httpx (async support)
- **Web Scraping**: Playwright, BeautifulSoup4
- **Encryption**: cryptography
- **Testing**: pytest, hypothesis (property-based testing)
- **Packaging**: PyInstaller

## Project Structure

```
pdd-proxy-platform/
├── src/
│   ├── __init__.py
│   ├── main.py                 # 应用入口
│   ├── app.py                  # QApplication 初始化
│   ├── ui/                     # PyQt6 UI 组件
│   │   ├── __init__.py
│   │   ├── main_window.py      # 主窗口
│   │   ├── login_dialog.py     # 登录/密码对话框
│   │   ├── views/
│   │   │   ├── dashboard_view.py
│   │   │   ├── store_view.py
│   │   │   ├── order_view.py
│   │   │   ├── search_view.py
│   │   │   ├── report_view.py
│   │   │   └── settings_view.py
│   │   ├── widgets/            # 自定义控件
│   │   │   ├── order_table.py
│   │   │   ├── product_card.py
│   │   │   └── stats_card.py
│   │   └── resources/          # 图标、样式
│   │       ├── icons/
│   │       └── styles.qss
│   ├── controllers/            # 控制器层
│   │   ├── __init__.py
│   │   ├── store_controller.py
│   │   ├── order_controller.py
│   │   ├── search_controller.py
│   │   └── report_controller.py
│   ├── services/               # 业务逻辑层
│   │   ├── __init__.py
│   │   ├── store_service.py
│   │   ├── order_service.py
│   │   ├── crawler_service.py
│   │   ├── proxy_order_service.py
│   │   ├── logistics_service.py
│   │   ├── report_service.py
│   │   └── security_service.py
│   ├── models/                 # 数据模型
│   │   ├── __init__.py
│   │   ├── database.py
│   │   ├── store.py
│   │   ├── order.py
│   │   ├── product.py
│   │   └── logistics.py
│   ├── crawlers/               # 爬虫模块
│   │   ├── __init__.py
│   │   ├── base_crawler.py
│   │   ├── taobao_crawler.py
│   │   ├── alibaba_crawler.py
│   │   └── jd_crawler.py
│   └── utils/                  # 工具函数
│       ├── __init__.py
│       ├── crypto.py
│       ├── config.py
│       └── logger.py
├── tests/                      # 测试
│   ├── __init__.py
│   ├── test_services/
│   ├── test_models/
│   └── test_properties/        # 属性测试
├── requirements.txt
├── pyproject.toml
└── README.md
```

## Components and Interfaces

### 1. Store Service (店铺服务)

负责管理拼多多店铺的添加、授权和状态监控。

```python
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional

class StoreStatus(Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    ERROR = "error"

@dataclass
class Store:
    id: str
    name: str
    access_token: str      # 加密存储
    refresh_token: str     # 加密存储
    token_expire_at: datetime
    status: StoreStatus
    created_at: datetime
    updated_at: datetime

@dataclass
class StoreStats:
    store_id: str
    total_orders: int
    pending_orders: int
    completed_orders: int
    total_revenue: float
    total_profit: float

class StoreService:
    async def add_store(self, auth_code: str) -> Store: ...
    async def refresh_token(self, store_id: str) -> Store: ...
    async def list_stores(self) -> list[Store]: ...
    async def get_store_stats(self, store_id: str) -> StoreStats: ...
    async def remove_store(self, store_id: str) -> None: ...
    async def validate_connection(self, store_id: str) -> bool: ...
```

### 2. Order Service (订单服务)

负责订单的同步、解析和状态管理。

```python
from enum import Enum
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

class OrderStatus(Enum):
    PENDING = "pending"      # 待处理
    MATCHED = "matched"      # 已匹配
    ORDERED = "ordered"      # 已下单
    SHIPPED = "shipped"      # 已发货
    COMPLETED = "completed"  # 已完成

@dataclass
class PddOrder:
    id: str
    store_id: str
    order_sn: str           # 拼多多订单号
    status: OrderStatus
    product_name: str
    product_spec: Optional[str]
    quantity: int
    sell_price: float       # 售价
    buyer_name: str
    buyer_phone: str
    buyer_address: str
    buyer_remark: Optional[str]
    created_at: datetime
    updated_at: datetime

@dataclass
class OrderFilter:
    store_id: Optional[str] = None
    status: Optional[OrderStatus] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    keyword: Optional[str] = None

@dataclass
class SyncResult:
    total: int
    new_orders: int
    updated_orders: int
    errors: list[str]

class OrderService:
    async def sync_orders(self, store_id: Optional[str] = None) -> SyncResult: ...
    async def list_orders(self, filter: OrderFilter, page: int, page_size: int) -> tuple[list[PddOrder], int]: ...
    async def get_order(self, order_id: str) -> PddOrder: ...
    async def update_order_status(self, order_id: str, status: OrderStatus) -> PddOrder: ...
```

### 3. Crawler Service (爬虫服务)

负责从来源平台爬取商品信息。

```python
from enum import Enum
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

class SourcePlatform(Enum):
    TAOBAO = "taobao"
    ALIBABA_1688 = "1688"
    JD = "jd"
    PDD_WHOLESALE = "pdd_wholesale"

@dataclass
class ProductSpec:
    name: str
    value: str
    price: Optional[float] = None

@dataclass
class SourceProduct:
    id: str
    platform: SourcePlatform
    product_url: str
    title: str
    price: float
    original_price: float
    sales: int
    shop_name: str
    shop_rating: float
    image_url: str
    specs: list[ProductSpec]
    crawled_at: datetime

@dataclass
class SearchParams:
    keyword: Optional[str] = None
    url: Optional[str] = None
    platforms: list[SourcePlatform] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    sort_by: str = "price"  # price, sales, rating

@dataclass
class PriceDiff:
    sell_price: float
    source_price: float
    diff: float
    profit_rate: float  # 利润率百分比

@dataclass
class PlatformConfig:
    enabled: bool
    priority: int
    proxy_url: Optional[str]
    cookies: Optional[str]
    crawl_interval: int  # 爬取间隔(ms)

class CrawlerService:
    async def search_products(self, params: SearchParams) -> list[SourceProduct]: ...
    async def get_product_detail(self, url: str, platform: SourcePlatform) -> SourceProduct: ...
    def calculate_price_diff(self, sell_price: float, source_price: float) -> PriceDiff: ...
    async def configure_platform(self, platform: SourcePlatform, config: PlatformConfig) -> None: ...
    async def get_platform_priority(self) -> list[SourcePlatform]: ...
    async def set_platform_priority(self, platforms: list[SourcePlatform]) -> None: ...
```

### 4. Proxy Order Service (代下单服务)

负责订单匹配和代下单操作。

```python
from enum import Enum
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

class ProxyOrderStatus(Enum):
    PENDING = "pending"      # 待下单
    ORDERED = "ordered"      # 已下单
    PAID = "paid"            # 已付款
    SHIPPED = "shipped"      # 已发货
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"        # 失败

@dataclass
class OrderMatch:
    id: str
    pdd_order_id: str
    source_product_url: str
    source_platform: SourcePlatform
    source_price: float
    selected_spec: Optional[str]
    matched_at: datetime

@dataclass
class ProxyOrder:
    id: str
    pdd_order_id: str
    match_id: str
    source_platform: SourcePlatform
    source_order_sn: Optional[str]  # 来源平台订单号
    source_price: float
    status: ProxyOrderStatus
    tracking_number: Optional[str]
    tracking_company: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

@dataclass
class ShippingAddress:
    name: str
    phone: str
    province: str
    city: str
    district: str
    address: str

@dataclass
class BatchMatchResult:
    success: list[OrderMatch]
    failed: list[dict]  # {"pdd_order_id": str, "error": str}

@dataclass
class BatchOrderResult:
    success: list[ProxyOrder]
    failed: list[dict]  # {"match_id": str, "error": str}

class ProxyOrderService:
    async def match_order(self, pdd_order_id: str, source_product: SourceProduct, spec: Optional[str] = None) -> OrderMatch: ...
    async def create_proxy_order(self, match_id: str, shipping_address: ShippingAddress) -> ProxyOrder: ...
    async def batch_match(self, matches: list[dict]) -> BatchMatchResult: ...
    async def batch_order(self, match_ids: list[str]) -> BatchOrderResult: ...
    async def get_proxy_order(self, pdd_order_id: str) -> Optional[ProxyOrder]: ...
    async def update_proxy_order_status(self, proxy_order_id: str, status: ProxyOrderStatus) -> ProxyOrder: ...
```

### 5. Logistics Service (物流服务)

负责物流信息的获取和同步。

```python
from enum import Enum
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

class LogisticsStatus(Enum):
    PENDING = "pending"      # 待发货
    SHIPPED = "shipped"      # 已发货
    IN_TRANSIT = "in_transit"  # 运输中
    DELIVERED = "delivered"  # 已签收
    EXCEPTION = "exception"  # 异常

@dataclass
class LogisticsTrace:
    time: datetime
    status: str
    location: Optional[str] = None

@dataclass
class LogisticsInfo:
    id: str
    proxy_order_id: str
    tracking_number: str
    tracking_company: str
    status: LogisticsStatus
    traces: list[LogisticsTrace]
    synced_to_pdd: bool
    sync_error: Optional[str]
    last_sync_at: Optional[datetime]

@dataclass
class SyncToPddResult:
    success: bool
    error: Optional[str] = None

@dataclass
class BatchSyncResult:
    success: list[str]
    failed: list[dict]  # {"logistics_id": str, "error": str}

class LogisticsService:
    async def fetch_logistics(self, proxy_order_id: str) -> LogisticsInfo: ...
    async def sync_to_pdd(self, logistics_id: str) -> SyncToPddResult: ...
    async def batch_sync_to_pdd(self, logistics_ids: list[str]) -> BatchSyncResult: ...
    async def get_logistics_info(self, pdd_order_id: str) -> Optional[LogisticsInfo]: ...
    async def retry_sync(self, logistics_id: str) -> SyncToPddResult: ...
```

### 6. Report Service (报表服务)

负责利润统计和报表生成。

```python
from dataclasses import dataclass
from datetime import datetime

@dataclass
class PeriodStats:
    order_count: int
    revenue: float      # 销售额
    cost: float         # 成本
    profit: float       # 利润
    profit_rate: float  # 利润率

@dataclass
class StoreContribution:
    store_id: str
    store_name: str
    profit: float
    percentage: float   # 占比

@dataclass
class DashboardStats:
    today: PeriodStats
    this_week: PeriodStats
    this_month: PeriodStats
    store_contributions: list[StoreContribution]

@dataclass
class OrderReport:
    order_id: str
    order_sn: str
    store_name: str
    product_name: str
    sell_price: float
    cost_price: float
    profit: float
    profit_rate: float
    order_date: datetime
    status: str

@dataclass
class ReportFilter:
    start_date: datetime
    end_date: datetime
    store_id: Optional[str] = None

class ReportService:
    async def get_dashboard_stats(self) -> DashboardStats: ...
    async def get_order_report(self, filter: ReportFilter) -> list[OrderReport]: ...
    async def export_to_excel(self, filter: ReportFilter) -> str: ...  # 返回文件路径
    async def export_to_csv(self, filter: ReportFilter) -> str: ...
    async def calculate_store_contributions(self) -> list[StoreContribution]: ...
```

### 7. Security Service (安全服务)

负责数据加密和访问控制。

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass
class SecurityConfig:
    master_password_hash: str
    salt: str
    lockout_threshold: int
    lockout_duration: int  # 秒
    failed_attempts: int
    locked_until: Optional[datetime]

class SecurityService:
    async def set_master_password(self, password: str) -> None: ...
    async def verify_password(self, password: str) -> bool: ...
    async def is_first_launch(self) -> bool: ...
    async def is_locked(self) -> bool: ...
    async def get_lockout_remaining_time(self) -> int: ...
    def encrypt(self, data: str) -> str: ...
    def decrypt(self, encrypted_data: str) -> str: ...
    async def reset_failed_attempts(self) -> None: ...
```

## PyQt6 UI Components

### Main Window Structure

```python
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QListWidget, QListWidgetItem
)

class MainWindow(QMainWindow):
    """主窗口 - 侧边栏导航 + 内容区域"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("拼多多代买管理平台")
        self.setMinimumSize(1200, 800)
        
        # 侧边栏导航
        self.nav_list = QListWidget()
        self.nav_items = [
            ("dashboard", "仪表盘", "icons/dashboard.svg"),
            ("stores", "店铺管理", "icons/store.svg"),
            ("orders", "订单管理", "icons/order.svg"),
            ("search", "商品搜索", "icons/search.svg"),
            ("reports", "报表统计", "icons/report.svg"),
            ("settings", "系统设置", "icons/settings.svg"),
        ]
        
        # 内容区域 (StackedWidget)
        self.content_stack = QStackedWidget()
        self.views = {
            "dashboard": DashboardView(),
            "stores": StoreView(),
            "orders": OrderView(),
            "search": SearchView(),
            "reports": ReportView(),
            "settings": SettingsView(),
        }
```

### Key Views

```python
# Dashboard View - 仪表盘
class DashboardView(QWidget):
    """显示统计卡片、图表、快捷操作"""
    # - 今日/本周/本月统计卡片
    # - 店铺利润贡献饼图
    # - 待处理订单列表
    # - 快捷操作按钮

# Store View - 店铺管理
class StoreView(QWidget):
    """店铺列表、添加店铺、店铺详情"""
    # - 店铺卡片列表
    # - 添加店铺按钮 -> 打开授权对话框
    # - 店铺状态指示器
    # - 订单统计

# Order View - 订单管理
class OrderView(QWidget):
    """订单表格、筛选、批量操作"""
    # - 筛选栏（状态、店铺、日期、关键词）
    # - 订单表格 (QTableView)
    # - 批量操作工具栏
    # - 订单详情侧边栏

# Search View - 商品搜索
class SearchView(QWidget):
    """搜索框、商品卡片、价格对比"""
    # - 搜索输入框 + 平台选择
    # - 商品卡片网格
    # - 价格差计算显示
    # - 一键匹配按钮

# Report View - 报表统计
class ReportView(QWidget):
    """报表筛选、数据表格、导出"""
    # - 日期范围选择
    # - 店铺筛选
    # - 报表数据表格
    # - 导出按钮（Excel/CSV）

# Settings View - 系统设置
class SettingsView(QWidget):
    """平台配置、同步设置、安全设置"""
    # - 来源平台配置（启用/禁用、代理、优先级）
    # - 自动同步间隔设置
    # - 修改主密码
```

## Data Models (SQLAlchemy)

```python
from sqlalchemy import Column, String, Integer, Float, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class StoreModel(Base):
    __tablename__ = "stores"
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    access_token_encrypted = Column(String, nullable=False)
    refresh_token_encrypted = Column(String, nullable=False)
    token_expire_at = Column(DateTime, nullable=False)
    status = Column(String, nullable=False, default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    orders = relationship("PddOrderModel", back_populates="store")

class PddOrderModel(Base):
    __tablename__ = "pdd_orders"
    
    id = Column(String, primary_key=True)
    store_id = Column(String, ForeignKey("stores.id"), nullable=False)
    order_sn = Column(String, unique=True, nullable=False)
    status = Column(String, nullable=False, default="pending")
    product_name = Column(String, nullable=False)
    product_spec = Column(String)
    quantity = Column(Integer, nullable=False)
    sell_price = Column(Float, nullable=False)
    buyer_name = Column(String, nullable=False)
    buyer_phone = Column(String, nullable=False)
    buyer_address = Column(String, nullable=False)
    buyer_remark = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    store = relationship("StoreModel", back_populates="orders")
    match = relationship("OrderMatchModel", back_populates="pdd_order", uselist=False)
    proxy_order = relationship("ProxyOrderModel", back_populates="pdd_order", uselist=False)

class OrderMatchModel(Base):
    __tablename__ = "order_matches"
    
    id = Column(String, primary_key=True)
    pdd_order_id = Column(String, ForeignKey("pdd_orders.id"), nullable=False)
    source_product_url = Column(String, nullable=False)
    source_platform = Column(String, nullable=False)
    source_price = Column(Float, nullable=False)
    selected_spec = Column(String)
    matched_at = Column(DateTime, default=datetime.utcnow)
    
    pdd_order = relationship("PddOrderModel", back_populates="match")

class ProxyOrderModel(Base):
    __tablename__ = "proxy_orders"
    
    id = Column(String, primary_key=True)
    pdd_order_id = Column(String, ForeignKey("pdd_orders.id"), nullable=False)
    match_id = Column(String, ForeignKey("order_matches.id"), nullable=False)
    source_platform = Column(String, nullable=False)
    source_order_sn = Column(String)
    source_price = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="pending")
    tracking_number = Column(String)
    tracking_company = Column(String)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pdd_order = relationship("PddOrderModel", back_populates="proxy_order")
    logistics = relationship("LogisticsModel", back_populates="proxy_order", uselist=False)

class LogisticsModel(Base):
    __tablename__ = "logistics"
    
    id = Column(String, primary_key=True)
    proxy_order_id = Column(String, ForeignKey("proxy_orders.id"), nullable=False)
    tracking_number = Column(String, nullable=False)
    tracking_company = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    traces = Column(Text)  # JSON格式存储轨迹
    synced_to_pdd = Column(Boolean, default=False)
    sync_error = Column(Text)
    last_sync_at = Column(DateTime)
    
    proxy_order = relationship("ProxyOrderModel", back_populates="logistics")

class PlatformConfigModel(Base):
    __tablename__ = "platform_configs"
    
    platform = Column(String, primary_key=True)
    enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=0)
    proxy_url = Column(String)
    cookies_encrypted = Column(Text)
    crawl_interval = Column(Integer, default=1000)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SecurityConfigModel(Base):
    __tablename__ = "security_config"
    
    id = Column(Integer, primary_key=True)
    master_password_hash = Column(String, nullable=False)
    salt = Column(String, nullable=False)
    lockout_threshold = Column(Integer, default=5)
    lockout_duration = Column(Integer, default=300)
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime)
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Store Data Round-Trip Consistency
*For any* valid store data, saving to database then reading back should produce an equivalent store object (excluding encrypted fields which should decrypt to original values).
**Validates: Requirements 1.1, 7.3**

### Property 2: Order Data Persistence Round-Trip
*For any* valid PDD order, persisting to database then querying should return an equivalent order object with all fields preserved.
**Validates: Requirements 2.5**

### Property 3: Order Filter Correctness
*For any* order filter criteria and order collection, the filtered results should only contain orders that match ALL specified filter conditions.
**Validates: Requirements 2.3**

### Property 4: Order Status Transition Validity
*For any* order, status transitions should only follow valid paths: pending → matched → ordered → shipped → completed, and failed states should preserve the previous valid state.
**Validates: Requirements 4.1, 4.3, 4.4**

### Property 5: Price Difference Calculation Accuracy
*For any* sell price and source price, the calculated price difference should equal (sellPrice - sourcePrice) and profit rate should equal ((sellPrice - sourcePrice) / sourcePrice * 100).
**Validates: Requirements 3.3**

### Property 6: Batch Operation Consistency
*For any* batch match or batch order operation, the total count of success + failed results should equal the input count, and each input should appear exactly once in either success or failed.
**Validates: Requirements 4.5**

### Property 7: Logistics Sync State Consistency
*For any* logistics sync operation, if sync succeeds then synced_to_pdd should be true and order status should be 'shipped'; if sync fails then synced_to_pdd should remain false and error should be recorded.
**Validates: Requirements 5.2, 5.3, 5.4**

### Property 8: Statistics Calculation Accuracy
*For any* set of completed orders, the dashboard statistics should accurately reflect: orderCount = count of orders, revenue = sum of sellPrices, cost = sum of sourcePrices, profit = revenue - cost.
**Validates: Requirements 6.1, 6.2**

### Property 9: Store Contribution Percentage Sum
*For any* set of stores with profits, the sum of all store contribution percentages should equal 100% (within floating point tolerance).
**Validates: Requirements 6.4**

### Property 10: Encryption Round-Trip
*For any* sensitive string data, encrypting then decrypting should return the original string, and encrypted data should not equal the original plaintext.
**Validates: Requirements 7.3**

### Property 11: Password Lockout Behavior
*For any* sequence of N consecutive failed password attempts where N >= lockout threshold, the system should be locked and reject further attempts until lockout duration expires.
**Validates: Requirements 7.5**

### Property 12: Platform Priority Ordering
*For any* configured platform priority list, saving then reading should preserve the exact order, and search results should respect this priority ordering.
**Validates: Requirements 3.5**

### Property 13: Report Export Data Integrity
*For any* report filter, the exported file (Excel/CSV) should contain exactly the same data as the in-memory report query result.
**Validates: Requirements 6.3**

## Error Handling

### Error Categories

1. **Network Errors**: API调用失败、超时、连接断开
   - 自动重试机制（最多3次，指数退避）
   - 显示友好错误信息
   - 记录错误日志

2. **Authentication Errors**: 授权过期、Token无效
   - 自动刷新Token
   - 刷新失败时提示用户重新授权
   - 标记店铺状态为expired

3. **Crawling Errors**: 反爬检测、页面结构变化
   - 切换代理重试
   - 降低爬取频率
   - 提示用户手动处理

4. **Data Validation Errors**: 数据格式错误、必填字段缺失
   - 返回详细错误信息
   - 不保存无效数据
   - 记录异常数据供排查

5. **Database Errors**: 写入失败、约束冲突
   - 事务回滚
   - 返回操作失败原因
   - 保持数据一致性

### Error Response Format

```python
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional, Any

class ErrorCode(Enum):
    # Network
    NETWORK_ERROR = "NETWORK_ERROR"
    TIMEOUT = "TIMEOUT"
    
    # Auth
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    AUTH_FAILED = "AUTH_FAILED"
    
    # Crawling
    ANTI_CRAWL_DETECTED = "ANTI_CRAWL_DETECTED"
    PAGE_STRUCTURE_CHANGED = "PAGE_STRUCTURE_CHANGED"
    
    # Data
    VALIDATION_ERROR = "VALIDATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    
    # Database
    DB_ERROR = "DB_ERROR"
    CONSTRAINT_VIOLATION = "CONSTRAINT_VIOLATION"
    
    # Security
    PASSWORD_INCORRECT = "PASSWORD_INCORRECT"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"

@dataclass
class AppError(Exception):
    code: ErrorCode
    message: str
    details: Optional[Any] = None
    retryable: bool = False
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
```

## Testing Strategy

### Unit Tests
- 测试各Service的核心业务逻辑
- 测试数据验证和转换函数
- 测试错误处理逻辑
- 使用 pytest 作为测试框架

### Property-Based Tests
- 使用 hypothesis 库进行属性测试
- 每个属性测试运行至少100次迭代
- 测试数据持久化的round-trip一致性
- 测试计算逻辑的正确性
- 测试状态转换的有效性

### Integration Tests
- 测试Service之间的协作
- 测试数据库操作的完整流程
- 测试UI与后端的交互

### Test Configuration

```python
# pyproject.toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --cov=src --cov-report=html"

[tool.coverage.run]
source = ["src"]
omit = ["src/ui/*"]

[tool.coverage.report]
fail_under = 80
```

### Property Test Annotation Format

```python
from hypothesis import given, settings
from hypothesis import strategies as st

# Feature: pdd-proxy-buying-platform, Property 1: Store Data Round-Trip Consistency
# Validates: Requirements 1.1, 7.3
@given(store=store_strategy())
@settings(max_examples=100)
def test_store_data_round_trip(store):
    """Store data should survive database round-trip"""
    # test implementation
    pass
```

## Dependencies

```
# requirements.txt
PyQt6>=6.6.0
SQLAlchemy>=2.0.0
httpx>=0.25.0
playwright>=1.40.0
beautifulsoup4>=4.12.0
cryptography>=41.0.0
openpyxl>=3.1.0
pytest>=7.4.0
hypothesis>=6.90.0
pytest-cov>=4.1.0
pytest-asyncio>=0.21.0
```
