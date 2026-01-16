"""订单匹配视图 - 订单-商品匹配界面、批量匹配工具栏、代下单确认对话框"""

from typing import Optional, List
import asyncio

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QTableView, QHeaderView, QComboBox,
    QLineEdit, QSplitter, QMessageBox, QSizePolicy,
    QAbstractItemView, QDialog, QDialogButtonBox, QGroupBox,
    QCheckBox, QGridLayout, QSpacerItem, QProgressBar
)
from PyQt6.QtCore import Qt, QAbstractTableModel, QModelIndex, pyqtSignal, QThread, pyqtSlot
from PyQt6.QtGui import QFont, QColor

from src.services.order_service import OrderService, OrderStatus, PddOrder, OrderFilter
from src.services.store_service import StoreService, Store
from src.services.proxy_order_service import (
    ProxyOrderService, ProxyOrderStatus, OrderMatch, ProxyOrder,
    ShippingAddress, BatchMatchResult, BatchOrderResult
)
from src.services.crawler_service import CrawlerService
from src.crawlers import SourcePlatform, SourceProduct, SearchParams, PriceDiff


class PendingOrderTableModel(QAbstractTableModel):
    """待匹配订单表格数据模型"""
    
    HEADERS = ["选择", "订单号", "商品名称", "数量", "售价", "买家", "状态"]
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._orders: List[PddOrder] = []
        self._selected: set = set()  # 选中的订单ID
    
    def set_orders(self, orders: List[PddOrder]):
        """设置订单数据"""
        self.beginResetModel()
        self._orders = orders
        self._selected.clear()
        self.endResetModel()
    
    def get_order(self, row: int) -> Optional[PddOrder]:
        """获取指定行的订单"""
        if 0 <= row < len(self._orders):
            return self._orders[row]
        return None
    
    def get_selected_orders(self) -> List[PddOrder]:
        """获取选中的订单"""
        return [o for o in self._orders if o.id in self._selected]
    
    def select_all(self, selected: bool):
        """全选/取消全选"""
        self.beginResetModel()
        if selected:
            self._selected = {o.id for o in self._orders}
        else:
            self._selected.clear()
        self.endResetModel()
    
    def rowCount(self, parent=QModelIndex()):
        return len(self._orders)
    
    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)
    
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None
    
    def flags(self, index):
        flags = super().flags(index)
        if index.column() == 0:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags
    
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._orders):
            return None
        
        order = self._orders[index.row()]
        col = index.column()
        
        if role == Qt.ItemDataRole.CheckStateRole and col == 0:
            return Qt.CheckState.Checked if order.id in self._selected else Qt.CheckState.Unchecked
        
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 1:
                return order.order_sn
            elif col == 2:
                return order.product_name[:25] + "..." if len(order.product_name) > 25 else order.product_name
            elif col == 3:
                return str(order.quantity)
            elif col == 4:
                return f"¥{order.sell_price:.2f}"
            elif col == 5:
                return order.buyer_name
            elif col == 6:
                return self._get_status_text(order.status)
        
        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 6:
                return self._get_status_color(order.status)
        
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in [3, 4]:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            elif col == 6:
                return Qt.AlignmentFlag.AlignCenter
        
        return None
    
    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            order = self._orders[index.row()]
            if value == Qt.CheckState.Checked:
                self._selected.add(order.id)
            else:
                self._selected.discard(order.id)
            self.dataChanged.emit(index, index)
            return True
        return False
    
    def _get_status_text(self, status: OrderStatus) -> str:
        status_map = {
            OrderStatus.PENDING: "待处理",
            OrderStatus.MATCHED: "已匹配",
            OrderStatus.ORDERED: "已下单",
            OrderStatus.SHIPPED: "已发货",
            OrderStatus.COMPLETED: "已完成",
        }
        return status_map.get(status, "未知")
    
    def _get_status_color(self, status: OrderStatus) -> QColor:
        color_map = {
            OrderStatus.PENDING: QColor("#e74c3c"),
            OrderStatus.MATCHED: QColor("#f39c12"),
            OrderStatus.ORDERED: QColor("#3498db"),
            OrderStatus.SHIPPED: QColor("#9b59b6"),
            OrderStatus.COMPLETED: QColor("#27ae60"),
        }
        return color_map.get(status, QColor("#7f8c8d"))


class ProductSearchPanel(QFrame):
    """商品搜索面板"""
    
    product_selected = pyqtSignal(object)  # SourceProduct
    
    def __init__(self, crawler_service: CrawlerService, parent=None):
        super().__init__(parent)
        self._crawler_service = crawler_service
        self._current_sell_price: Optional[float] = None
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("searchPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题
        title_label = QLabel("商品搜索")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 搜索框
        search_layout = QHBoxLayout()
        
        self._keyword_input = QLineEdit()
        self._keyword_input.setPlaceholderText("输入商品关键词...")
        self._keyword_input.returnPressed.connect(self._on_search)
        search_layout.addWidget(self._keyword_input)
        
        self._search_btn = QPushButton("搜索")
        self._search_btn.setObjectName("searchBtn")
        self._search_btn.clicked.connect(self._on_search)
        search_layout.addWidget(self._search_btn)
        
        layout.addLayout(search_layout)
        
        # 平台选择
        platform_layout = QHBoxLayout()
        self._platform_checkboxes = {}
        for platform in [SourcePlatform.TAOBAO, SourcePlatform.ALIBABA_1688, SourcePlatform.JD]:
            checkbox = QCheckBox(self._get_platform_name(platform))
            checkbox.setChecked(True)
            self._platform_checkboxes[platform] = checkbox
            platform_layout.addWidget(checkbox)
        platform_layout.addStretch()
        layout.addLayout(platform_layout)
        
        # 进度条
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)
        self._progress_bar.hide()
        layout.addWidget(self._progress_bar)
        
        # 结果标签
        self._result_label = QLabel()
        self._result_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        layout.addWidget(self._result_label)
        
        # 商品列表
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        self._products_container = QWidget()
        self._products_layout = QVBoxLayout(self._products_container)
        self._products_layout.setSpacing(8)
        self._products_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        scroll_area.setWidget(self._products_container)
        layout.addWidget(scroll_area, 1)
        
        self._apply_styles()
    
    def _get_platform_name(self, platform: SourcePlatform) -> str:
        platform_names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
        }
        return platform_names.get(platform, "未知")
    
    def set_keyword(self, keyword: str):
        """设置搜索关键词"""
        self._keyword_input.setText(keyword)
    
    def set_sell_price(self, price: float):
        """设置售价用于计算差价"""
        self._current_sell_price = price
    
    def _on_search(self):
        """执行搜索"""
        keyword = self._keyword_input.text().strip()
        if not keyword:
            return
        
        selected_platforms = [
            p for p, cb in self._platform_checkboxes.items() if cb.isChecked()
        ]
        if not selected_platforms:
            QMessageBox.warning(self, "提示", "请至少选择一个平台")
            return
        
        self._search_btn.setEnabled(False)
        self._progress_bar.show()
        self._result_label.setText("正在搜索...")
        self._clear_products()
        
        # 模拟搜索结果（实际应使用异步线程）
        # 这里简化处理，直接显示提示
        self._progress_bar.hide()
        self._search_btn.setEnabled(True)
        self._result_label.setText("搜索功能需要配置爬虫服务")
    
    def _clear_products(self):
        """清除商品列表"""
        while self._products_layout.count():
            item = self._products_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _display_products(self, products: List[SourceProduct]):
        """显示商品列表"""
        self._clear_products()
        
        for product in products:
            card = MiniProductCard(product, self._current_sell_price)
            card.selected.connect(lambda p=product: self.product_selected.emit(p))
            self._products_layout.addWidget(card)
        
        self._products_layout.addStretch()
    
    def _apply_styles(self):
        self.setStyleSheet("""
            #searchPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #searchBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #searchBtn:hover {
                background-color: #2980b9;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px;
            }
        """)


class MiniProductCard(QFrame):
    """迷你商品卡片"""
    
    selected = pyqtSignal(object)  # SourceProduct
    
    def __init__(self, product: SourceProduct, sell_price: Optional[float] = None, parent=None):
        super().__init__(parent)
        self._product = product
        self._sell_price = sell_price
        self._setup_ui()
    
    def _setup_ui(self):
        self.setObjectName("miniProductCard")
        self.setFixedHeight(80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)
        
        # 商品信息
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)
        
        title_label = QLabel(self._product.title[:40] + "..." if len(self._product.title) > 40 else self._product.title)
        title_label.setStyleSheet("font-weight: bold; color: #2c3e50;")
        info_layout.addWidget(title_label)
        
        price_label = QLabel(f"¥{self._product.price:.2f}")
        price_label.setStyleSheet("color: #e74c3c; font-size: 14px; font-weight: bold;")
        info_layout.addWidget(price_label)
        
        if self._sell_price:
            diff = self._sell_price - self._product.price
            diff_label = QLabel(f"差价: ¥{diff:.2f}")
            diff_label.setStyleSheet(f"color: {'#27ae60' if diff > 0 else '#e74c3c'}; font-size: 11px;")
            info_layout.addWidget(diff_label)
        
        layout.addLayout(info_layout, 1)
        
        # 选择按钮
        select_btn = QPushButton("选择")
        select_btn.setObjectName("selectBtn")
        select_btn.clicked.connect(lambda: self.selected.emit(self._product))
        layout.addWidget(select_btn)
        
        self._apply_styles()
    
    def _apply_styles(self):
        self.setStyleSheet("""
            #miniProductCard {
                background-color: #f8f9fa;
                border: 1px solid #e0e0e0;
                border-radius: 4px;
            }
            #miniProductCard:hover {
                border-color: #3498db;
            }
            #selectBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
            }
            #selectBtn:hover {
                background-color: #219a52;
            }
        """)


class ProxyOrderConfirmDialog(QDialog):
    """代下单确认对话框"""
    
    def __init__(
        self,
        order: PddOrder,
        product: SourceProduct,
        parent=None
    ):
        super().__init__(parent)
        self._order = order
        self._product = product
        self._setup_ui()
    
    def _setup_ui(self):
        self.setWindowTitle("确认代下单")
        self.setMinimumWidth(500)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        
        # 订单信息
        order_group = QGroupBox("拼多多订单信息")
        order_layout = QGridLayout(order_group)
        
        order_layout.addWidget(QLabel("订单号:"), 0, 0)
        order_layout.addWidget(QLabel(self._order.order_sn), 0, 1)
        
        order_layout.addWidget(QLabel("商品:"), 1, 0)
        order_layout.addWidget(QLabel(self._order.product_name[:30] + "..."), 1, 1)
        
        order_layout.addWidget(QLabel("售价:"), 2, 0)
        sell_price_label = QLabel(f"¥{self._order.sell_price:.2f}")
        sell_price_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        order_layout.addWidget(sell_price_label, 2, 1)
        
        order_layout.addWidget(QLabel("收货人:"), 3, 0)
        order_layout.addWidget(QLabel(f"{self._order.buyer_name} {self._order.buyer_phone}"), 3, 1)
        
        order_layout.addWidget(QLabel("地址:"), 4, 0)
        addr_label = QLabel(self._order.buyer_address)
        addr_label.setWordWrap(True)
        order_layout.addWidget(addr_label, 4, 1)
        
        layout.addWidget(order_group)
        
        # 来源商品信息
        product_group = QGroupBox("来源商品信息")
        product_layout = QGridLayout(product_group)
        
        product_layout.addWidget(QLabel("平台:"), 0, 0)
        product_layout.addWidget(QLabel(self._get_platform_name()), 0, 1)
        
        product_layout.addWidget(QLabel("商品:"), 1, 0)
        product_layout.addWidget(QLabel(self._product.title[:30] + "..."), 1, 1)
        
        product_layout.addWidget(QLabel("采购价:"), 2, 0)
        cost_label = QLabel(f"¥{self._product.price:.2f}")
        cost_label.setStyleSheet("color: #3498db; font-weight: bold;")
        product_layout.addWidget(cost_label, 2, 1)
        
        product_layout.addWidget(QLabel("店铺:"), 3, 0)
        product_layout.addWidget(QLabel(self._product.shop_name), 3, 1)
        
        layout.addWidget(product_group)
        
        # 利润计算
        profit_group = QGroupBox("利润计算")
        profit_layout = QGridLayout(profit_group)
        
        diff = self._order.sell_price - self._product.price
        profit_rate = (diff / self._product.price * 100) if self._product.price > 0 else 0
        
        profit_layout.addWidget(QLabel("预估利润:"), 0, 0)
        profit_label = QLabel(f"¥{diff:.2f}")
        profit_label.setStyleSheet(f"color: {'#27ae60' if diff > 0 else '#e74c3c'}; font-weight: bold; font-size: 16px;")
        profit_layout.addWidget(profit_label, 0, 1)
        
        profit_layout.addWidget(QLabel("利润率:"), 1, 0)
        rate_label = QLabel(f"{profit_rate:.1f}%")
        rate_label.setStyleSheet(f"color: {'#27ae60' if profit_rate > 0 else '#e74c3c'}; font-weight: bold;")
        profit_layout.addWidget(rate_label, 1, 1)
        
        layout.addWidget(profit_group)
        
        # 按钮
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.button(QDialogButtonBox.StandardButton.Ok).setText("确认下单")
        button_box.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def _get_platform_name(self) -> str:
        platform_names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
        }
        return platform_names.get(self._product.platform, "未知")


class BatchMatchDialog(QDialog):
    """批量匹配对话框"""
    
    def __init__(self, orders: List[PddOrder], parent=None):
        super().__init__(parent)
        self._orders = orders
        self._setup_ui()
    
    def _setup_ui(self):
        self.setWindowTitle("批量匹配")
        self.setMinimumSize(600, 400)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        
        # 说明
        info_label = QLabel(f"已选择 {len(self._orders)} 个订单进行批量匹配")
        info_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(info_label)
        
        # 订单列表
        orders_group = QGroupBox("待匹配订单")
        orders_layout = QVBoxLayout(orders_group)
        
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setMaximumHeight(200)
        
        orders_container = QWidget()
        orders_list_layout = QVBoxLayout(orders_container)
        
        for order in self._orders:
            order_label = QLabel(f"• {order.order_sn} - {order.product_name[:30]}... (¥{order.sell_price:.2f})")
            orders_list_layout.addWidget(order_label)
        
        orders_list_layout.addStretch()
        scroll_area.setWidget(orders_container)
        orders_layout.addWidget(scroll_area)
        
        layout.addWidget(orders_group)
        
        # 匹配选项
        options_group = QGroupBox("匹配选项")
        options_layout = QVBoxLayout(options_group)
        
        self._auto_match_checkbox = QCheckBox("自动匹配最低价商品")
        self._auto_match_checkbox.setChecked(True)
        options_layout.addWidget(self._auto_match_checkbox)
        
        self._auto_order_checkbox = QCheckBox("匹配后自动下单")
        options_layout.addWidget(self._auto_order_checkbox)
        
        layout.addWidget(options_group)
        
        layout.addStretch()
        
        # 按钮
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.button(QDialogButtonBox.StandardButton.Ok).setText("开始匹配")
        button_box.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def get_options(self) -> dict:
        """获取匹配选项"""
        return {
            "auto_match": self._auto_match_checkbox.isChecked(),
            "auto_order": self._auto_order_checkbox.isChecked(),
        }


class MatchView(QWidget):
    """订单匹配视图"""
    
    def __init__(
        self,
        order_service: OrderService,
        store_service: StoreService,
        proxy_order_service: ProxyOrderService,
        crawler_service: CrawlerService,
        parent=None
    ):
        super().__init__(parent)
        self._order_service = order_service
        self._store_service = store_service
        self._proxy_order_service = proxy_order_service
        self._crawler_service = crawler_service
        self._current_order: Optional[PddOrder] = None
        self._selected_product: Optional[SourceProduct] = None
        
        self._setup_ui()
        self._load_pending_orders()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("订单匹配")
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        # 统计信息
        self._stats_label = QLabel()
        self._stats_label.setStyleSheet("color: #7f8c8d; font-size: 13px;")
        header_layout.addWidget(self._stats_label)
        
        layout.addLayout(header_layout)
        
        # 批量操作工具栏
        toolbar_layout = QHBoxLayout()
        
        self._select_all_checkbox = QCheckBox("全选")
        self._select_all_checkbox.stateChanged.connect(self._on_select_all_changed)
        toolbar_layout.addWidget(self._select_all_checkbox)
        
        toolbar_layout.addSpacing(20)
        
        # 状态筛选
        status_label = QLabel("状态:")
        toolbar_layout.addWidget(status_label)
        
        self._status_combo = QComboBox()
        self._status_combo.addItem("待处理", OrderStatus.PENDING)
        self._status_combo.addItem("已匹配", OrderStatus.MATCHED)
        self._status_combo.currentIndexChanged.connect(self._on_status_filter_changed)
        toolbar_layout.addWidget(self._status_combo)
        
        toolbar_layout.addStretch()
        
        # 批量操作按钮
        self._batch_match_btn = QPushButton("批量匹配")
        self._batch_match_btn.setObjectName("batchBtn")
        self._batch_match_btn.clicked.connect(self._on_batch_match)
        toolbar_layout.addWidget(self._batch_match_btn)
        
        self._batch_order_btn = QPushButton("批量下单")
        self._batch_order_btn.setObjectName("batchOrderBtn")
        self._batch_order_btn.clicked.connect(self._on_batch_order)
        toolbar_layout.addWidget(self._batch_order_btn)
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.setObjectName("refreshBtn")
        refresh_btn.clicked.connect(self._load_pending_orders)
        toolbar_layout.addWidget(refresh_btn)
        
        layout.addLayout(toolbar_layout)
        
        # 主内容区域
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 左侧：订单列表
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        self._table_model = PendingOrderTableModel()
        self._table_view = QTableView()
        self._table_view.setModel(self._table_model)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.verticalHeader().setVisible(False)
        self._table_view.horizontalHeader().setStretchLastSection(True)
        self._table_view.setColumnWidth(0, 50)   # 选择
        self._table_view.setColumnWidth(1, 140)  # 订单号
        self._table_view.setColumnWidth(2, 200)  # 商品名称
        self._table_view.setColumnWidth(3, 50)   # 数量
        self._table_view.setColumnWidth(4, 80)   # 售价
        self._table_view.setColumnWidth(5, 80)   # 买家
        self._table_view.selectionModel().selectionChanged.connect(self._on_order_selected)
        
        left_layout.addWidget(self._table_view)
        content_splitter.addWidget(left_panel)
        
        # 右侧：订单详情和商品搜索
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(16)
        
        # 订单详情
        self._order_detail_panel = QFrame()
        self._order_detail_panel.setObjectName("orderDetailPanel")
        detail_layout = QVBoxLayout(self._order_detail_panel)
        detail_layout.setContentsMargins(16, 16, 16, 16)
        
        self._order_detail_title = QLabel("选择订单查看详情")
        self._order_detail_title.setStyleSheet("font-size: 14px; font-weight: bold;")
        detail_layout.addWidget(self._order_detail_title)
        
        self._order_detail_content = QLabel()
        self._order_detail_content.setWordWrap(True)
        self._order_detail_content.setStyleSheet("color: #7f8c8d;")
        detail_layout.addWidget(self._order_detail_content)
        
        # 匹配操作按钮
        self._match_btn = QPushButton("匹配商品")
        self._match_btn.setObjectName("matchBtn")
        self._match_btn.setEnabled(False)
        self._match_btn.clicked.connect(self._on_match_order)
        detail_layout.addWidget(self._match_btn)
        
        self._confirm_order_btn = QPushButton("确认下单")
        self._confirm_order_btn.setObjectName("confirmOrderBtn")
        self._confirm_order_btn.setEnabled(False)
        self._confirm_order_btn.clicked.connect(self._on_confirm_order)
        detail_layout.addWidget(self._confirm_order_btn)
        
        right_layout.addWidget(self._order_detail_panel)
        
        # 商品搜索面板
        self._search_panel = ProductSearchPanel(self._crawler_service)
        self._search_panel.product_selected.connect(self._on_product_selected)
        right_layout.addWidget(self._search_panel, 1)
        
        content_splitter.addWidget(right_panel)
        
        # 设置分割比例
        content_splitter.setSizes([600, 400])
        
        layout.addWidget(content_splitter, 1)
        
        self._apply_styles()
    
    def _load_pending_orders(self):
        """加载待处理订单"""
        try:
            status = self._status_combo.currentData()
            filter_data = OrderFilter(status=status)
            orders, total = self._order_service.list_orders(filter=filter_data, page=1, page_size=100)
            
            self._table_model.set_orders(orders)
            self._stats_label.setText(f"共 {total} 条订单")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载订单失败: {e}")
    
    def _on_status_filter_changed(self):
        """状态筛选变更"""
        self._load_pending_orders()
    
    def _on_select_all_changed(self, state):
        """全选状态变更"""
        self._table_model.select_all(state == Qt.CheckState.Checked.value)
    
    def _on_order_selected(self):
        """订单选择变更"""
        indexes = self._table_view.selectionModel().selectedRows()
        if indexes:
            row = indexes[0].row()
            order = self._table_model.get_order(row)
            self._current_order = order
            self._update_order_detail(order)
        else:
            self._current_order = None
            self._update_order_detail(None)
    
    def _update_order_detail(self, order: Optional[PddOrder]):
        """更新订单详情"""
        if order is None:
            self._order_detail_title.setText("选择订单查看详情")
            self._order_detail_content.setText("")
            self._match_btn.setEnabled(False)
            self._confirm_order_btn.setEnabled(False)
            return
        
        self._order_detail_title.setText(f"订单: {order.order_sn}")
        
        detail_text = f"""
商品: {order.product_name}
规格: {order.product_spec or '无'}
数量: {order.quantity}
售价: ¥{order.sell_price:.2f}
收货人: {order.buyer_name}
电话: {order.buyer_phone}
地址: {order.buyer_address}
备注: {order.buyer_remark or '无'}
        """.strip()
        
        self._order_detail_content.setText(detail_text)
        
        # 设置搜索关键词
        self._search_panel.set_keyword(order.product_name[:20])
        self._search_panel.set_sell_price(order.sell_price)
        
        # 更新按钮状态
        self._match_btn.setEnabled(order.status == OrderStatus.PENDING)
        self._confirm_order_btn.setEnabled(order.status == OrderStatus.MATCHED)
    
    def _on_product_selected(self, product: SourceProduct):
        """商品选择"""
        self._selected_product = product
        
        if self._current_order and self._current_order.status == OrderStatus.PENDING:
            # 显示确认对话框
            dialog = ProxyOrderConfirmDialog(self._current_order, product, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._do_match_order(self._current_order, product)
    
    def _on_match_order(self):
        """匹配订单"""
        if not self._current_order:
            return
        
        if not self._selected_product:
            QMessageBox.warning(self, "提示", "请先搜索并选择一个商品")
            return
        
        dialog = ProxyOrderConfirmDialog(self._current_order, self._selected_product, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._do_match_order(self._current_order, self._selected_product)
    
    def _do_match_order(self, order: PddOrder, product: SourceProduct):
        """执行订单匹配"""
        try:
            self._proxy_order_service.match_order(order.id, product)
            QMessageBox.information(self, "成功", "订单匹配成功")
            self._load_pending_orders()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"匹配失败: {e}")
    
    def _on_confirm_order(self):
        """确认下单"""
        if not self._current_order:
            return
        
        try:
            match = self._proxy_order_service.get_match_by_order(self._current_order.id)
            if not match:
                QMessageBox.warning(self, "提示", "订单未匹配商品")
                return
            
            # 创建收货地址
            address = ShippingAddress(
                name=self._current_order.buyer_name,
                phone=self._current_order.buyer_phone,
                province="",
                city="",
                district="",
                address=self._current_order.buyer_address,
            )
            
            self._proxy_order_service.create_proxy_order(match.id, address)
            QMessageBox.information(self, "成功", "代下单成功")
            self._load_pending_orders()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"下单失败: {e}")
    
    def _on_batch_match(self):
        """批量匹配"""
        selected_orders = self._table_model.get_selected_orders()
        if not selected_orders:
            QMessageBox.warning(self, "提示", "请先选择要匹配的订单")
            return
        
        # 过滤出待处理的订单
        pending_orders = [o for o in selected_orders if o.status == OrderStatus.PENDING]
        if not pending_orders:
            QMessageBox.warning(self, "提示", "选中的订单中没有待处理的订单")
            return
        
        dialog = BatchMatchDialog(pending_orders, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            options = dialog.get_options()
            QMessageBox.information(
                self, "提示",
                f"批量匹配功能需要配置爬虫服务\n"
                f"选项: 自动匹配={options['auto_match']}, 自动下单={options['auto_order']}"
            )
    
    def _on_batch_order(self):
        """批量下单"""
        selected_orders = self._table_model.get_selected_orders()
        if not selected_orders:
            QMessageBox.warning(self, "提示", "请先选择要下单的订单")
            return
        
        # 过滤出已匹配的订单
        matched_orders = [o for o in selected_orders if o.status == OrderStatus.MATCHED]
        if not matched_orders:
            QMessageBox.warning(self, "提示", "选中的订单中没有已匹配的订单")
            return
        
        reply = QMessageBox.question(
            self, "确认",
            f"确定要为 {len(matched_orders)} 个订单执行批量下单吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # 获取匹配ID列表
                match_ids = []
                for order in matched_orders:
                    match = self._proxy_order_service.get_match_by_order(order.id)
                    if match:
                        match_ids.append(match.id)
                
                if match_ids:
                    result = self._proxy_order_service.batch_order(match_ids)
                    QMessageBox.information(
                        self, "批量下单完成",
                        f"成功: {len(result.success)} 个\n失败: {len(result.failed)} 个"
                    )
                    self._load_pending_orders()
                    
            except Exception as e:
                QMessageBox.critical(self, "错误", f"批量下单失败: {e}")
    
    def refresh(self):
        """刷新视图"""
        self._load_pending_orders()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #batchBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #batchBtn:hover {
                background-color: #2980b9;
            }
            #batchOrderBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #batchOrderBtn:hover {
                background-color: #219a52;
            }
            #refreshBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #refreshBtn:hover {
                background-color: #bdc3c7;
            }
            #orderDetailPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #matchBtn {
                background-color: #f39c12;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 16px;
            }
            #matchBtn:hover {
                background-color: #e67e22;
            }
            #matchBtn:disabled {
                background-color: #bdc3c7;
            }
            #confirmOrderBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 16px;
            }
            #confirmOrderBtn:hover {
                background-color: #219a52;
            }
            #confirmOrderBtn:disabled {
                background-color: #bdc3c7;
            }
            QTableView {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 4px;
            }
            QTableView::item {
                padding: 8px;
            }
            QTableView::item:selected {
                background-color: #3498db;
                color: white;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                border: none;
                border-bottom: 1px solid #e0e0e0;
                padding: 10px;
                font-weight: bold;
            }
        """)
