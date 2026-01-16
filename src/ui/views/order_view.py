"""订单管理视图 - 订单列表、筛选、详情侧边栏"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QTableView, QHeaderView, QComboBox,
    QLineEdit, QDateEdit, QSplitter, QMessageBox, QSizePolicy,
    QAbstractItemView, QStyledItemDelegate
)
from PyQt6.QtCore import Qt, QAbstractTableModel, QModelIndex, QDate, pyqtSignal
from PyQt6.QtGui import QFont, QColor

from src.services.order_service import (
    OrderService, OrderStatus, PddOrder, OrderFilter
)
from src.services.store_service import StoreService, Store


class OrderTableModel(QAbstractTableModel):
    """订单表格数据模型"""
    
    HEADERS = ["订单号", "商品名称", "数量", "售价", "买家", "状态", "创建时间"]
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._orders: List[PddOrder] = []
        self._stores: dict = {}  # store_id -> store_name
    
    def set_orders(self, orders: List[PddOrder]):
        """设置订单数据"""
        self.beginResetModel()
        self._orders = orders
        self.endResetModel()
    
    def set_stores(self, stores: List[Store]):
        """设置店铺映射"""
        self._stores = {s.id: s.name for s in stores}
    
    def get_order(self, row: int) -> Optional[PddOrder]:
        """获取指定行的订单"""
        if 0 <= row < len(self._orders):
            return self._orders[row]
        return None
    
    def rowCount(self, parent=QModelIndex()):
        return len(self._orders)
    
    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)
    
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None
    
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._orders):
            return None
        
        order = self._orders[index.row()]
        col = index.column()
        
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return order.order_sn
            elif col == 1:
                return order.product_name[:30] + "..." if len(order.product_name) > 30 else order.product_name
            elif col == 2:
                return str(order.quantity)
            elif col == 3:
                return f"¥{order.sell_price:.2f}"
            elif col == 4:
                return order.buyer_name
            elif col == 5:
                return self._get_status_text(order.status)
            elif col == 6:
                return order.created_at.strftime("%Y-%m-%d %H:%M")
        
        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 5:
                return self._get_status_color(order.status)
        
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in [2, 3]:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            elif col == 5:
                return Qt.AlignmentFlag.AlignCenter
        
        return None
    
    def _get_status_text(self, status: OrderStatus) -> str:
        """获取状态文本"""
        status_map = {
            OrderStatus.PENDING: "待处理",
            OrderStatus.MATCHED: "已匹配",
            OrderStatus.ORDERED: "已下单",
            OrderStatus.SHIPPED: "已发货",
            OrderStatus.COMPLETED: "已完成",
        }
        return status_map.get(status, "未知")
    
    def _get_status_color(self, status: OrderStatus) -> QColor:
        """获取状态颜色"""
        color_map = {
            OrderStatus.PENDING: QColor("#e74c3c"),
            OrderStatus.MATCHED: QColor("#f39c12"),
            OrderStatus.ORDERED: QColor("#3498db"),
            OrderStatus.SHIPPED: QColor("#9b59b6"),
            OrderStatus.COMPLETED: QColor("#27ae60"),
        }
        return color_map.get(status, QColor("#7f8c8d"))


class OrderFilterBar(QFrame):
    """订单筛选栏组件"""
    
    filter_changed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._stores: List[Store] = []
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("filterBar")
        self.setFixedHeight(60)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)
        
        # 店铺筛选
        store_label = QLabel("店铺:")
        layout.addWidget(store_label)
        
        self._store_combo = QComboBox()
        self._store_combo.setFixedWidth(150)
        self._store_combo.addItem("全部店铺", None)
        self._store_combo.currentIndexChanged.connect(self._on_filter_changed)
        layout.addWidget(self._store_combo)
        
        # 状态筛选
        status_label = QLabel("状态:")
        layout.addWidget(status_label)
        
        self._status_combo = QComboBox()
        self._status_combo.setFixedWidth(120)
        self._status_combo.addItem("全部状态", None)
        self._status_combo.addItem("待处理", OrderStatus.PENDING)
        self._status_combo.addItem("已匹配", OrderStatus.MATCHED)
        self._status_combo.addItem("已下单", OrderStatus.ORDERED)
        self._status_combo.addItem("已发货", OrderStatus.SHIPPED)
        self._status_combo.addItem("已完成", OrderStatus.COMPLETED)
        self._status_combo.currentIndexChanged.connect(self._on_filter_changed)
        layout.addWidget(self._status_combo)
        
        # 日期范围
        date_label = QLabel("日期:")
        layout.addWidget(date_label)
        
        self._start_date = QDateEdit()
        self._start_date.setCalendarPopup(True)
        self._start_date.setDate(QDate.currentDate().addDays(-30))
        self._start_date.setDisplayFormat("yyyy-MM-dd")
        self._start_date.dateChanged.connect(self._on_filter_changed)
        layout.addWidget(self._start_date)
        
        to_label = QLabel("至")
        layout.addWidget(to_label)
        
        self._end_date = QDateEdit()
        self._end_date.setCalendarPopup(True)
        self._end_date.setDate(QDate.currentDate())
        self._end_date.setDisplayFormat("yyyy-MM-dd")
        self._end_date.dateChanged.connect(self._on_filter_changed)
        layout.addWidget(self._end_date)
        
        # 关键词搜索
        self._keyword_input = QLineEdit()
        self._keyword_input.setPlaceholderText("搜索订单号/商品/买家...")
        self._keyword_input.setFixedWidth(200)
        self._keyword_input.textChanged.connect(self._on_filter_changed)
        layout.addWidget(self._keyword_input)
        
        layout.addStretch()
        
        # 重置按钮
        reset_btn = QPushButton("重置")
        reset_btn.setObjectName("resetBtn")
        reset_btn.clicked.connect(self._reset_filters)
        layout.addWidget(reset_btn)
        
        self._apply_styles()
    
    def set_stores(self, stores: List[Store]):
        """设置店铺列表"""
        self._stores = stores
        self._store_combo.clear()
        self._store_combo.addItem("全部店铺", None)
        for store in stores:
            self._store_combo.addItem(store.name, store.id)
    
    def get_filter(self) -> OrderFilter:
        """获取当前筛选条件"""
        store_id = self._store_combo.currentData()
        status = self._status_combo.currentData()
        
        start_date = self._start_date.date().toPyDate()
        start_datetime = datetime(start_date.year, start_date.month, start_date.day, 
                                  0, 0, 0, tzinfo=timezone.utc)
        
        end_date = self._end_date.date().toPyDate()
        end_datetime = datetime(end_date.year, end_date.month, end_date.day, 
                                23, 59, 59, tzinfo=timezone.utc)
        
        keyword = self._keyword_input.text().strip() or None
        
        return OrderFilter(
            store_id=store_id,
            status=status,
            start_date=start_datetime,
            end_date=end_datetime,
            keyword=keyword,
        )
    
    def _on_filter_changed(self):
        """筛选条件变更"""
        self.filter_changed.emit()
    
    def _reset_filters(self):
        """重置筛选条件"""
        self._store_combo.setCurrentIndex(0)
        self._status_combo.setCurrentIndex(0)
        self._start_date.setDate(QDate.currentDate().addDays(-30))
        self._end_date.setDate(QDate.currentDate())
        self._keyword_input.clear()
        self.filter_changed.emit()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #filterBar {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 4px;
            }
            QComboBox {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
                background-color: white;
            }
            QComboBox:focus {
                border-color: #3498db;
            }
            QDateEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
                background-color: white;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
            }
            #resetBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #resetBtn:hover {
                background-color: #bdc3c7;
            }
        """)


class OrderDetailPanel(QFrame):
    """订单详情侧边栏"""
    
    status_changed = pyqtSignal(str, OrderStatus)  # order_id, new_status
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_order: Optional[PddOrder] = None
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("detailPanel")
        self.setFixedWidth(350)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题
        self._title_label = QLabel("订单详情")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        layout.addWidget(self._title_label)
        
        # 分隔线
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #e0e0e0;")
        layout.addWidget(line)
        
        # 详情内容区域（可滚动）
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        self._detail_container = QWidget()
        self._detail_layout = QVBoxLayout(self._detail_container)
        self._detail_layout.setContentsMargins(0, 0, 0, 0)
        self._detail_layout.setSpacing(8)
        
        scroll_area.setWidget(self._detail_container)
        layout.addWidget(scroll_area, 1)
        
        # 操作按钮区域
        self._action_layout = QVBoxLayout()
        self._action_layout.setSpacing(8)
        layout.addLayout(self._action_layout)
        
        # 空状态
        self._empty_label = QLabel("选择一个订单查看详情")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #95a5a6; padding: 40px;")
        layout.addWidget(self._empty_label)
        
        self._apply_styles()
        self._show_empty_state()
    
    def set_order(self, order: Optional[PddOrder]):
        """设置当前订单"""
        self._current_order = order
        
        if order is None:
            self._show_empty_state()
            return
        
        self._empty_label.hide()
        self._title_label.setText(f"订单 {order.order_sn}")
        
        # 清除旧内容
        self._clear_detail_layout()
        self._clear_action_layout()
        
        # 添加详情信息
        self._add_detail_row("订单号", order.order_sn)
        self._add_detail_row("状态", self._get_status_text(order.status))
        self._add_detail_row("商品名称", order.product_name)
        if order.product_spec:
            self._add_detail_row("商品规格", order.product_spec)
        self._add_detail_row("数量", str(order.quantity))
        self._add_detail_row("售价", f"¥{order.sell_price:.2f}")
        self._add_detail_row("总金额", f"¥{order.sell_price * order.quantity:.2f}")
        
        # 分隔
        self._add_separator()
        
        # 买家信息
        self._add_section_title("买家信息")
        self._add_detail_row("姓名", order.buyer_name)
        self._add_detail_row("电话", order.buyer_phone)
        self._add_detail_row("地址", order.buyer_address)
        if order.buyer_remark:
            self._add_detail_row("备注", order.buyer_remark)
        
        # 分隔
        self._add_separator()
        
        # 时间信息
        self._add_section_title("时间信息")
        self._add_detail_row("创建时间", order.created_at.strftime("%Y-%m-%d %H:%M:%S"))
        self._add_detail_row("更新时间", order.updated_at.strftime("%Y-%m-%d %H:%M:%S"))
        
        # 添加弹性空间
        self._detail_layout.addStretch()
        
        # 添加操作按钮
        self._add_action_buttons(order)
    
    def _show_empty_state(self):
        """显示空状态"""
        self._title_label.setText("订单详情")
        self._clear_detail_layout()
        self._clear_action_layout()
        self._empty_label.show()
    
    def _clear_detail_layout(self):
        """清除详情布局"""
        while self._detail_layout.count():
            item = self._detail_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _clear_action_layout(self):
        """清除操作按钮布局"""
        while self._action_layout.count():
            item = self._action_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _add_detail_row(self, label: str, value: str):
        """添加详情行"""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 4, 0, 4)
        
        label_widget = QLabel(f"{label}:")
        label_widget.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        label_widget.setFixedWidth(70)
        row_layout.addWidget(label_widget)
        
        value_widget = QLabel(value)
        value_widget.setStyleSheet("color: #2c3e50; font-size: 12px;")
        value_widget.setWordWrap(True)
        row_layout.addWidget(value_widget, 1)
        
        self._detail_layout.addWidget(row)
    
    def _add_section_title(self, title: str):
        """添加分区标题"""
        label = QLabel(title)
        label.setStyleSheet("color: #2c3e50; font-weight: bold; font-size: 13px; margin-top: 8px;")
        self._detail_layout.addWidget(label)
    
    def _add_separator(self):
        """添加分隔线"""
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #e0e0e0; margin: 8px 0;")
        line.setFixedHeight(1)
        self._detail_layout.addWidget(line)
    
    def _add_action_buttons(self, order: PddOrder):
        """添加操作按钮"""
        from src.services.order_service import OrderService
        
        valid_next = OrderService.get_valid_next_statuses(order.status)
        
        if OrderStatus.MATCHED in valid_next:
            match_btn = QPushButton("匹配商品")
            match_btn.setObjectName("primaryBtn")
            match_btn.clicked.connect(lambda: self._on_status_change(OrderStatus.MATCHED))
            self._action_layout.addWidget(match_btn)
        
        if OrderStatus.ORDERED in valid_next:
            order_btn = QPushButton("确认下单")
            order_btn.setObjectName("primaryBtn")
            order_btn.clicked.connect(lambda: self._on_status_change(OrderStatus.ORDERED))
            self._action_layout.addWidget(order_btn)
        
        if OrderStatus.SHIPPED in valid_next:
            ship_btn = QPushButton("标记发货")
            ship_btn.setObjectName("successBtn")
            ship_btn.clicked.connect(lambda: self._on_status_change(OrderStatus.SHIPPED))
            self._action_layout.addWidget(ship_btn)
        
        if OrderStatus.COMPLETED in valid_next:
            complete_btn = QPushButton("完成订单")
            complete_btn.setObjectName("successBtn")
            complete_btn.clicked.connect(lambda: self._on_status_change(OrderStatus.COMPLETED))
            self._action_layout.addWidget(complete_btn)
        
        # 回退操作
        if OrderStatus.PENDING in valid_next:
            revert_btn = QPushButton("取消匹配")
            revert_btn.setObjectName("dangerBtn")
            revert_btn.clicked.connect(lambda: self._on_status_change(OrderStatus.PENDING))
            self._action_layout.addWidget(revert_btn)
    
    def _on_status_change(self, new_status: OrderStatus):
        """状态变更"""
        if self._current_order:
            self.status_changed.emit(self._current_order.id, new_status)
    
    def _get_status_text(self, status: OrderStatus) -> str:
        """获取状态文本"""
        status_map = {
            OrderStatus.PENDING: "待处理",
            OrderStatus.MATCHED: "已匹配",
            OrderStatus.ORDERED: "已下单",
            OrderStatus.SHIPPED: "已发货",
            OrderStatus.COMPLETED: "已完成",
        }
        return status_map.get(status, "未知")
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #detailPanel {
                background-color: white;
                border-left: 1px solid #e0e0e0;
            }
            #primaryBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 16px;
            }
            #primaryBtn:hover {
                background-color: #2980b9;
            }
            #successBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 16px;
            }
            #successBtn:hover {
                background-color: #219a52;
            }
            #dangerBtn {
                background-color: #e74c3c;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 16px;
            }
            #dangerBtn:hover {
                background-color: #c0392b;
            }
        """)


class OrderView(QWidget):
    """订单管理视图"""
    
    def __init__(self, order_service: OrderService, store_service: StoreService, parent=None):
        super().__init__(parent)
        self._order_service = order_service
        self._store_service = store_service
        self._current_page = 1
        self._page_size = 50
        self._total_count = 0
        
        self._setup_ui()
        self._load_stores()
        self._load_orders()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("订单管理")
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
        
        # 同步按钮
        sync_btn = QPushButton("🔄 同步订单")
        sync_btn.setObjectName("syncBtn")
        sync_btn.clicked.connect(self._on_sync_orders)
        header_layout.addWidget(sync_btn)
        
        layout.addLayout(header_layout)
        
        # 筛选栏
        self._filter_bar = OrderFilterBar()
        self._filter_bar.filter_changed.connect(self._on_filter_changed)
        layout.addWidget(self._filter_bar)
        
        # 主内容区域（表格 + 详情侧边栏）
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 订单表格
        table_container = QWidget()
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(8)
        
        self._table_model = OrderTableModel()
        self._table_view = QTableView()
        self._table_view.setModel(self._table_model)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.verticalHeader().setVisible(False)
        self._table_view.horizontalHeader().setStretchLastSection(True)
        self._table_view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._table_view.setColumnWidth(0, 150)  # 订单号
        self._table_view.setColumnWidth(1, 250)  # 商品名称
        self._table_view.setColumnWidth(2, 60)   # 数量
        self._table_view.setColumnWidth(3, 80)   # 售价
        self._table_view.setColumnWidth(4, 80)   # 买家
        self._table_view.setColumnWidth(5, 80)   # 状态
        self._table_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        
        table_layout.addWidget(self._table_view)
        
        # 分页控件
        pagination_layout = QHBoxLayout()
        pagination_layout.addStretch()
        
        self._prev_btn = QPushButton("上一页")
        self._prev_btn.setObjectName("paginationBtn")
        self._prev_btn.clicked.connect(self._on_prev_page)
        pagination_layout.addWidget(self._prev_btn)
        
        self._page_label = QLabel("第 1 页")
        self._page_label.setStyleSheet("padding: 0 16px;")
        pagination_layout.addWidget(self._page_label)
        
        self._next_btn = QPushButton("下一页")
        self._next_btn.setObjectName("paginationBtn")
        self._next_btn.clicked.connect(self._on_next_page)
        pagination_layout.addWidget(self._next_btn)
        
        pagination_layout.addStretch()
        table_layout.addLayout(pagination_layout)
        
        content_splitter.addWidget(table_container)
        
        # 详情侧边栏
        self._detail_panel = OrderDetailPanel()
        self._detail_panel.status_changed.connect(self._on_status_changed)
        content_splitter.addWidget(self._detail_panel)
        
        # 设置分割比例
        content_splitter.setSizes([700, 350])
        
        layout.addWidget(content_splitter, 1)
        
        self._apply_styles()
    
    def _load_stores(self):
        """加载店铺列表"""
        try:
            stores = self._store_service.list_stores()
            self._filter_bar.set_stores(stores)
            self._table_model.set_stores(stores)
        except Exception as e:
            QMessageBox.warning(self, "警告", f"加载店铺列表失败: {e}")
    
    def _load_orders(self):
        """加载订单列表"""
        try:
            filter_data = self._filter_bar.get_filter()
            orders, total = self._order_service.list_orders(
                filter=filter_data,
                page=self._current_page,
                page_size=self._page_size,
            )
            
            self._total_count = total
            self._table_model.set_orders(orders)
            self._update_pagination()
            self._update_stats()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载订单列表失败: {e}")
    
    def _update_pagination(self):
        """更新分页控件"""
        total_pages = max(1, (self._total_count + self._page_size - 1) // self._page_size)
        self._page_label.setText(f"第 {self._current_page} / {total_pages} 页")
        self._prev_btn.setEnabled(self._current_page > 1)
        self._next_btn.setEnabled(self._current_page < total_pages)
    
    def _update_stats(self):
        """更新统计信息"""
        try:
            status_counts = self._order_service.count_orders_by_status()
            pending = status_counts.get(OrderStatus.PENDING, 0)
            matched = status_counts.get(OrderStatus.MATCHED, 0)
            ordered = status_counts.get(OrderStatus.ORDERED, 0)
            
            self._stats_label.setText(
                f"共 {self._total_count} 条 | 待处理: {pending} | 已匹配: {matched} | 已下单: {ordered}"
            )
        except Exception:
            self._stats_label.setText(f"共 {self._total_count} 条")
    
    def _on_filter_changed(self):
        """筛选条件变更"""
        self._current_page = 1
        self._load_orders()
    
    def _on_prev_page(self):
        """上一页"""
        if self._current_page > 1:
            self._current_page -= 1
            self._load_orders()
    
    def _on_next_page(self):
        """下一页"""
        total_pages = max(1, (self._total_count + self._page_size - 1) // self._page_size)
        if self._current_page < total_pages:
            self._current_page += 1
            self._load_orders()
    
    def _on_selection_changed(self):
        """表格选择变更"""
        indexes = self._table_view.selectionModel().selectedRows()
        if indexes:
            row = indexes[0].row()
            order = self._table_model.get_order(row)
            self._detail_panel.set_order(order)
        else:
            self._detail_panel.set_order(None)
    
    def _on_status_changed(self, order_id: str, new_status: OrderStatus):
        """订单状态变更"""
        try:
            self._order_service.update_order_status(order_id, new_status)
            QMessageBox.information(self, "成功", "订单状态已更新")
            self._load_orders()
            
            # 重新选中该订单
            order = self._order_service.get_order(order_id)
            self._detail_panel.set_order(order)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"更新订单状态失败: {e}")
    
    def _on_sync_orders(self):
        """同步订单"""
        try:
            result = self._order_service.sync_orders()
            
            if result.errors:
                QMessageBox.warning(
                    self, "同步完成（有错误）",
                    f"同步完成\n新订单: {result.new_orders}\n更新: {result.updated_orders}\n"
                    f"错误: {len(result.errors)}\n\n{chr(10).join(result.errors[:5])}"
                )
            else:
                QMessageBox.information(
                    self, "同步完成",
                    f"同步完成\n新订单: {result.new_orders}\n更新: {result.updated_orders}"
                )
            
            self._load_orders()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"同步订单失败: {e}")
    
    def refresh(self):
        """刷新视图"""
        self._load_stores()
        self._load_orders()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #syncBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
            }
            #syncBtn:hover {
                background-color: #219a52;
            }
            #paginationBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }
            #paginationBtn:hover {
                background-color: #bdc3c7;
            }
            #paginationBtn:disabled {
                background-color: #f5f5f5;
                color: #bdc3c7;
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
            QTableView::item:alternate {
                background-color: #f9f9f9;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                border: none;
                border-bottom: 1px solid #e0e0e0;
                padding: 10px;
                font-weight: bold;
            }
        """)
