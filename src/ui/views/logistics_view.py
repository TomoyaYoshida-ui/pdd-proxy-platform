"""物流跟踪视图 - 物流轨迹显示、同步状态指示、手动重试"""

from datetime import datetime, timezone
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QTableView, QHeaderView, QComboBox,
    QSplitter, QMessageBox, QAbstractItemView, QDialog,
    QDialogButtonBox, QTextEdit
)
from PyQt6.QtCore import Qt, QAbstractTableModel, QModelIndex, pyqtSignal
from PyQt6.QtGui import QFont, QColor

from src.services.logistics_service import (
    LogisticsService, LogisticsStatus, LogisticsInfo, LogisticsTrace
)
from src.services.proxy_order_service import ProxyOrderService, ProxyOrderStatus
from src.services.order_service import OrderService


class LogisticsTableModel(QAbstractTableModel):
    """物流信息表格数据模型"""
    
    HEADERS = ["物流单号", "物流公司", "状态", "同步状态", "最后同步时间", "操作"]
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._logistics_list: List[LogisticsInfo] = []
    
    def set_logistics_list(self, logistics_list: List[LogisticsInfo]):
        """设置物流数据"""
        self.beginResetModel()
        self._logistics_list = logistics_list
        self.endResetModel()
    
    def get_logistics(self, row: int) -> Optional[LogisticsInfo]:
        """获取指定行的物流信息"""
        if 0 <= row < len(self._logistics_list):
            return self._logistics_list[row]
        return None
    
    def rowCount(self, parent=QModelIndex()):
        return len(self._logistics_list)
    
    def columnCount(self, parent=QModelIndex()):
        return len(self.HEADERS)
    
    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None
    
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._logistics_list):
            return None
        
        logistics = self._logistics_list[index.row()]
        col = index.column()
        
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return logistics.tracking_number
            elif col == 1:
                return logistics.tracking_company
            elif col == 2:
                return self._get_status_text(logistics.status)
            elif col == 3:
                return "已同步" if logistics.synced_to_pdd else "待同步"
            elif col == 4:
                if logistics.last_sync_at:
                    return logistics.last_sync_at.strftime("%Y-%m-%d %H:%M")
                return "-"
            elif col == 5:
                return "重试" if not logistics.synced_to_pdd else ""
        
        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 2:
                return self._get_status_color(logistics.status)
            elif col == 3:
                return QColor("#27ae60") if logistics.synced_to_pdd else QColor("#e74c3c")
        
        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col in [2, 3, 4, 5]:
                return Qt.AlignmentFlag.AlignCenter
        
        elif role == Qt.ItemDataRole.ToolTipRole:
            if col == 3 and logistics.sync_error:
                return f"错误: {logistics.sync_error}"
        
        return None
    
    def _get_status_text(self, status: LogisticsStatus) -> str:
        """获取状态文本"""
        status_map = {
            LogisticsStatus.PENDING: "待发货",
            LogisticsStatus.SHIPPED: "已发货",
            LogisticsStatus.IN_TRANSIT: "运输中",
            LogisticsStatus.DELIVERED: "已签收",
            LogisticsStatus.EXCEPTION: "异常",
        }
        return status_map.get(status, "未知")
    
    def _get_status_color(self, status: LogisticsStatus) -> QColor:
        """获取状态颜色"""
        color_map = {
            LogisticsStatus.PENDING: QColor("#f39c12"),
            LogisticsStatus.SHIPPED: QColor("#3498db"),
            LogisticsStatus.IN_TRANSIT: QColor("#9b59b6"),
            LogisticsStatus.DELIVERED: QColor("#27ae60"),
            LogisticsStatus.EXCEPTION: QColor("#e74c3c"),
        }
        return color_map.get(status, QColor("#7f8c8d"))


class LogisticsTraceWidget(QFrame):
    """物流轨迹显示组件"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._traces: List[LogisticsTrace] = []
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("traceWidget")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(0)
        
        # 标题
        title_label = QLabel("物流轨迹")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 分隔线
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #e0e0e0; margin: 8px 0;")
        layout.addWidget(line)
        
        # 轨迹内容区域（可滚动）
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        self._trace_container = QWidget()
        self._trace_layout = QVBoxLayout(self._trace_container)
        self._trace_layout.setContentsMargins(0, 8, 0, 8)
        self._trace_layout.setSpacing(0)
        
        scroll_area.setWidget(self._trace_container)
        layout.addWidget(scroll_area, 1)
        
        # 空状态
        self._empty_label = QLabel("暂无物流轨迹")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #95a5a6; padding: 40px;")
        self._trace_layout.addWidget(self._empty_label)
        
        self._apply_styles()
    
    def set_traces(self, traces: List[LogisticsTrace]):
        """设置物流轨迹"""
        self._traces = traces
        self._update_traces()
    
    def _update_traces(self):
        """更新轨迹显示"""
        # 清除旧内容
        while self._trace_layout.count():
            item = self._trace_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        if not self._traces:
            self._empty_label = QLabel("暂无物流轨迹")
            self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._empty_label.setStyleSheet("color: #95a5a6; padding: 40px;")
            self._trace_layout.addWidget(self._empty_label)
            return
        
        # 按时间倒序显示轨迹
        sorted_traces = sorted(self._traces, key=lambda t: t.time, reverse=True)
        
        for i, trace in enumerate(sorted_traces):
            trace_item = self._create_trace_item(trace, is_first=(i == 0))
            self._trace_layout.addWidget(trace_item)
        
        self._trace_layout.addStretch()
    
    def _create_trace_item(self, trace: LogisticsTrace, is_first: bool = False) -> QWidget:
        """创建轨迹项"""
        item = QWidget()
        item_layout = QHBoxLayout(item)
        item_layout.setContentsMargins(0, 8, 0, 8)
        item_layout.setSpacing(12)
        
        # 时间线指示器
        indicator = QLabel("●")
        indicator.setFixedWidth(20)
        indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if is_first:
            indicator.setStyleSheet("color: #27ae60; font-size: 14px;")
        else:
            indicator.setStyleSheet("color: #bdc3c7; font-size: 12px;")
        item_layout.addWidget(indicator)
        
        # 内容区域
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(4)
        
        # 状态
        status_label = QLabel(trace.status)
        if is_first:
            status_label.setStyleSheet("color: #2c3e50; font-weight: bold; font-size: 13px;")
        else:
            status_label.setStyleSheet("color: #7f8c8d; font-size: 13px;")
        content_layout.addWidget(status_label)
        
        # 时间和地点
        time_str = trace.time.strftime("%Y-%m-%d %H:%M:%S")
        location_str = trace.location if trace.location else ""
        info_text = f"{time_str}"
        if location_str:
            info_text += f" | {location_str}"
        
        info_label = QLabel(info_text)
        info_label.setStyleSheet("color: #95a5a6; font-size: 11px;")
        content_layout.addWidget(info_label)
        
        item_layout.addWidget(content, 1)
        
        return item
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #traceWidget {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 4px;
            }
        """)


class LogisticsDetailPanel(QFrame):
    """物流详情侧边栏"""
    
    sync_requested = pyqtSignal(str)  # logistics_id
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_logistics: Optional[LogisticsInfo] = None
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("detailPanel")
        self.setFixedWidth(400)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题
        self._title_label = QLabel("物流详情")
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
        
        # 基本信息区域
        self._info_container = QWidget()
        self._info_layout = QVBoxLayout(self._info_container)
        self._info_layout.setContentsMargins(0, 0, 0, 0)
        self._info_layout.setSpacing(8)
        layout.addWidget(self._info_container)
        
        # 物流轨迹
        self._trace_widget = LogisticsTraceWidget()
        layout.addWidget(self._trace_widget, 1)
        
        # 操作按钮区域
        self._action_layout = QVBoxLayout()
        self._action_layout.setSpacing(8)
        layout.addLayout(self._action_layout)
        
        # 空状态
        self._empty_label = QLabel("选择一条物流记录查看详情")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #95a5a6; padding: 40px;")
        layout.addWidget(self._empty_label)
        
        self._apply_styles()
        self._show_empty_state()
    
    def set_logistics(self, logistics: Optional[LogisticsInfo]):
        """设置当前物流信息"""
        self._current_logistics = logistics
        
        if logistics is None:
            self._show_empty_state()
            return
        
        self._empty_label.hide()
        self._info_container.show()
        self._trace_widget.show()
        
        self._title_label.setText(f"物流 {logistics.tracking_number}")
        
        # 清除旧内容
        self._clear_info_layout()
        self._clear_action_layout()
        
        # 添加基本信息
        self._add_info_row("物流单号", logistics.tracking_number)
        self._add_info_row("物流公司", logistics.tracking_company)
        self._add_info_row("物流状态", self._get_status_text(logistics.status))
        self._add_info_row("同步状态", "已同步" if logistics.synced_to_pdd else "待同步")
        
        if logistics.last_sync_at:
            self._add_info_row("最后同步", logistics.last_sync_at.strftime("%Y-%m-%d %H:%M:%S"))
        
        if logistics.sync_error:
            self._add_info_row("同步错误", logistics.sync_error, is_error=True)
        
        # 设置物流轨迹
        self._trace_widget.set_traces(logistics.traces)
        
        # 添加操作按钮
        self._add_action_buttons(logistics)
    
    def _show_empty_state(self):
        """显示空状态"""
        self._title_label.setText("物流详情")
        self._clear_info_layout()
        self._clear_action_layout()
        self._info_container.hide()
        self._trace_widget.hide()
        self._empty_label.show()
    
    def _clear_info_layout(self):
        """清除信息布局"""
        while self._info_layout.count():
            item = self._info_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _clear_action_layout(self):
        """清除操作按钮布局"""
        while self._action_layout.count():
            item = self._action_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _add_info_row(self, label: str, value: str, is_error: bool = False):
        """添加信息行"""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 4, 0, 4)
        
        label_widget = QLabel(f"{label}:")
        label_widget.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        label_widget.setFixedWidth(70)
        row_layout.addWidget(label_widget)
        
        value_widget = QLabel(value)
        if is_error:
            value_widget.setStyleSheet("color: #e74c3c; font-size: 12px;")
        else:
            value_widget.setStyleSheet("color: #2c3e50; font-size: 12px;")
        value_widget.setWordWrap(True)
        row_layout.addWidget(value_widget, 1)
        
        self._info_layout.addWidget(row)
    
    def _add_action_buttons(self, logistics: LogisticsInfo):
        """添加操作按钮"""
        if not logistics.synced_to_pdd:
            sync_btn = QPushButton("🔄 同步到拼多多")
            sync_btn.setObjectName("primaryBtn")
            sync_btn.clicked.connect(lambda: self.sync_requested.emit(logistics.id))
            self._action_layout.addWidget(sync_btn)
    
    def _get_status_text(self, status: LogisticsStatus) -> str:
        """获取状态文本"""
        status_map = {
            LogisticsStatus.PENDING: "待发货",
            LogisticsStatus.SHIPPED: "已发货",
            LogisticsStatus.IN_TRANSIT: "运输中",
            LogisticsStatus.DELIVERED: "已签收",
            LogisticsStatus.EXCEPTION: "异常",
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
        """)


class LogisticsFilterBar(QFrame):
    """物流筛选栏组件"""
    
    filter_changed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("filterBar")
        self.setFixedHeight(60)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)
        
        # 同步状态筛选
        sync_label = QLabel("同步状态:")
        layout.addWidget(sync_label)
        
        self._sync_combo = QComboBox()
        self._sync_combo.setFixedWidth(120)
        self._sync_combo.addItem("全部", None)
        self._sync_combo.addItem("待同步", False)
        self._sync_combo.addItem("已同步", True)
        self._sync_combo.currentIndexChanged.connect(self._on_filter_changed)
        layout.addWidget(self._sync_combo)
        
        # 物流状态筛选
        status_label = QLabel("物流状态:")
        layout.addWidget(status_label)
        
        self._status_combo = QComboBox()
        self._status_combo.setFixedWidth(120)
        self._status_combo.addItem("全部状态", None)
        self._status_combo.addItem("待发货", LogisticsStatus.PENDING)
        self._status_combo.addItem("已发货", LogisticsStatus.SHIPPED)
        self._status_combo.addItem("运输中", LogisticsStatus.IN_TRANSIT)
        self._status_combo.addItem("已签收", LogisticsStatus.DELIVERED)
        self._status_combo.addItem("异常", LogisticsStatus.EXCEPTION)
        self._status_combo.currentIndexChanged.connect(self._on_filter_changed)
        layout.addWidget(self._status_combo)
        
        layout.addStretch()
        
        # 重置按钮
        reset_btn = QPushButton("重置")
        reset_btn.setObjectName("resetBtn")
        reset_btn.clicked.connect(self._reset_filters)
        layout.addWidget(reset_btn)
        
        self._apply_styles()
    
    def get_sync_filter(self) -> Optional[bool]:
        """获取同步状态筛选"""
        return self._sync_combo.currentData()
    
    def get_status_filter(self) -> Optional[LogisticsStatus]:
        """获取物流状态筛选"""
        return self._status_combo.currentData()
    
    def _on_filter_changed(self):
        """筛选条件变更"""
        self.filter_changed.emit()
    
    def _reset_filters(self):
        """重置筛选条件"""
        self._sync_combo.setCurrentIndex(0)
        self._status_combo.setCurrentIndex(0)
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


class LogisticsView(QWidget):
    """物流跟踪视图"""
    
    def __init__(
        self,
        logistics_service: LogisticsService,
        proxy_order_service: ProxyOrderService,
        order_service: OrderService,
        parent=None
    ):
        super().__init__(parent)
        self._logistics_service = logistics_service
        self._proxy_order_service = proxy_order_service
        self._order_service = order_service
        
        self._setup_ui()
        self._load_logistics()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("物流跟踪")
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
        
        # 批量同步按钮
        batch_sync_btn = QPushButton("🔄 批量同步")
        batch_sync_btn.setObjectName("syncBtn")
        batch_sync_btn.clicked.connect(self._on_batch_sync)
        header_layout.addWidget(batch_sync_btn)
        
        # 刷新按钮
        refresh_btn = QPushButton("🔃 刷新")
        refresh_btn.setObjectName("refreshBtn")
        refresh_btn.clicked.connect(self._load_logistics)
        header_layout.addWidget(refresh_btn)
        
        layout.addLayout(header_layout)
        
        # 筛选栏
        self._filter_bar = LogisticsFilterBar()
        self._filter_bar.filter_changed.connect(self._on_filter_changed)
        layout.addWidget(self._filter_bar)
        
        # 主内容区域（表格 + 详情侧边栏）
        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 物流表格
        table_container = QWidget()
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(8)
        
        self._table_model = LogisticsTableModel()
        self._table_view = QTableView()
        self._table_view.setModel(self._table_model)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.verticalHeader().setVisible(False)
        self._table_view.horizontalHeader().setStretchLastSection(True)
        self._table_view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._table_view.setColumnWidth(0, 180)  # 物流单号
        self._table_view.setColumnWidth(1, 120)  # 物流公司
        self._table_view.setColumnWidth(2, 80)   # 状态
        self._table_view.setColumnWidth(3, 80)   # 同步状态
        self._table_view.setColumnWidth(4, 150)  # 最后同步时间
        self._table_view.setColumnWidth(5, 80)   # 操作
        self._table_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self._table_view.clicked.connect(self._on_table_clicked)
        
        table_layout.addWidget(self._table_view)
        
        content_splitter.addWidget(table_container)
        
        # 详情侧边栏
        self._detail_panel = LogisticsDetailPanel()
        self._detail_panel.sync_requested.connect(self._on_sync_single)
        content_splitter.addWidget(self._detail_panel)
        
        # 设置分割比例
        content_splitter.setSizes([600, 400])
        
        layout.addWidget(content_splitter, 1)
        
        self._apply_styles()
    
    def _load_logistics(self):
        """加载物流列表"""
        try:
            # 获取筛选条件
            sync_filter = self._filter_bar.get_sync_filter()
            status_filter = self._filter_bar.get_status_filter()
            
            # 获取所有物流信息（带筛选）
            all_logistics = self._logistics_service.list_all(
                synced_filter=sync_filter,
                status_filter=status_filter
            )
            
            self._table_model.set_logistics_list(all_logistics)
            self._update_stats(all_logistics)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载物流列表失败: {e}")
    
    def _update_stats(self, logistics_list: List[LogisticsInfo]):
        """更新统计信息"""
        total = len(logistics_list)
        pending_sync = sum(1 for l in logistics_list if not l.synced_to_pdd)
        synced = sum(1 for l in logistics_list if l.synced_to_pdd)
        
        self._stats_label.setText(
            f"共 {total} 条 | 待同步: {pending_sync} | 已同步: {synced}"
        )
    
    def _on_filter_changed(self):
        """筛选条件变更"""
        self._load_logistics()
    
    def _on_selection_changed(self):
        """表格选择变更"""
        indexes = self._table_view.selectionModel().selectedRows()
        if indexes:
            row = indexes[0].row()
            logistics = self._table_model.get_logistics(row)
            self._detail_panel.set_logistics(logistics)
        else:
            self._detail_panel.set_logistics(None)
    
    def _on_table_clicked(self, index: QModelIndex):
        """表格点击事件"""
        if index.column() == 5:  # 操作列
            logistics = self._table_model.get_logistics(index.row())
            if logistics and not logistics.synced_to_pdd:
                self._on_sync_single(logistics.id)
    
    def _on_sync_single(self, logistics_id: str):
        """同步单条物流"""
        try:
            result = self._logistics_service.sync_to_pdd(logistics_id)
            
            if result.success:
                QMessageBox.information(self, "成功", "物流信息已同步到拼多多")
            else:
                QMessageBox.warning(self, "同步失败", f"同步失败: {result.error}")
            
            self._load_logistics()
            
            # 刷新详情面板
            logistics = self._logistics_service.get_logistics_by_id(logistics_id)
            self._detail_panel.set_logistics(logistics)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"同步失败: {e}")
    
    def _on_batch_sync(self):
        """批量同步"""
        try:
            # 获取所有待同步的物流
            pending_list = self._logistics_service.list_pending_sync()
            
            if not pending_list:
                QMessageBox.information(self, "提示", "没有待同步的物流信息")
                return
            
            # 确认对话框
            reply = QMessageBox.question(
                self, "确认批量同步",
                f"确定要同步 {len(pending_list)} 条物流信息到拼多多吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            
            if reply != QMessageBox.StandardButton.Yes:
                return
            
            # 执行批量同步
            logistics_ids = [l.id for l in pending_list]
            result = self._logistics_service.batch_sync_to_pdd(logistics_ids)
            
            # 显示结果
            success_count = len(result.success)
            failed_count = len(result.failed)
            
            if failed_count == 0:
                QMessageBox.information(
                    self, "同步完成",
                    f"成功同步 {success_count} 条物流信息"
                )
            else:
                error_details = "\n".join([
                    f"- {f['logistics_id'][:8]}...: {f['error']}"
                    for f in result.failed[:5]
                ])
                if len(result.failed) > 5:
                    error_details += f"\n... 还有 {len(result.failed) - 5} 条失败"
                
                QMessageBox.warning(
                    self, "同步完成（有错误）",
                    f"成功: {success_count}\n失败: {failed_count}\n\n失败详情:\n{error_details}"
                )
            
            self._load_logistics()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"批量同步失败: {e}")
    
    def refresh(self):
        """刷新视图"""
        self._load_logistics()
    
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
            #refreshBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
            }
            #refreshBtn:hover {
                background-color: #2980b9;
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
