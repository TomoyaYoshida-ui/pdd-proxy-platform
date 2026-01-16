"""仪表盘视图 - 统计卡片、店铺贡献饼图、待处理订单列表"""

from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QSizePolicy, QSpacerItem
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QColor, QPen
from PyQt6.QtCharts import QChart, QChartView, QPieSeries, QPieSlice

from src.services.report_service import (
    ReportService, DashboardStats, PeriodStats, StoreContribution
)


class StatsCard(QFrame):
    """统计卡片组件"""
    
    def __init__(
        self,
        title: str,
        value: str,
        subtitle: str = "",
        color: str = "#3498db",
        parent=None
    ):
        super().__init__(parent)
        self._title = title
        self._value = value
        self._subtitle = subtitle
        self._color = color
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("statsCard")
        self.setFixedHeight(120)
        self.setMinimumWidth(200)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        
        # 标题
        title_label = QLabel(self._title)
        title_label.setObjectName("statsCardTitle")
        title_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        layout.addWidget(title_label)
        
        # 数值
        value_label = QLabel(self._value)
        value_label.setObjectName("statsCardValue")
        value_font = QFont()
        value_font.setPointSize(24)
        value_font.setBold(True)
        value_label.setFont(value_font)
        value_label.setStyleSheet(f"color: {self._color};")
        layout.addWidget(value_label)
        
        # 副标题
        if self._subtitle:
            subtitle_label = QLabel(self._subtitle)
            subtitle_label.setObjectName("statsCardSubtitle")
            subtitle_label.setStyleSheet("color: #95a5a6; font-size: 11px;")
            layout.addWidget(subtitle_label)
        
        layout.addStretch()
        
        # 应用样式
        self.setStyleSheet("""
            #statsCard {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
        """)
    
    def update_value(self, value: str, subtitle: str = ""):
        """更新数值"""
        for child in self.findChildren(QLabel):
            if child.objectName() == "statsCardValue":
                child.setText(value)
            elif child.objectName() == "statsCardSubtitle" and subtitle:
                child.setText(subtitle)


class PeriodStatsPanel(QFrame):
    """时间段统计面板"""
    
    def __init__(self, title: str, stats: Optional[PeriodStats] = None, parent=None):
        super().__init__(parent)
        self._title = title
        self._stats = stats
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("periodStatsPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题
        title_label = QLabel(self._title)
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 统计卡片网格
        cards_layout = QGridLayout()
        cards_layout.setSpacing(12)
        
        if self._stats:
            self._order_card = StatsCard(
                "订单数", str(self._stats.order_count), "", "#3498db"
            )
            self._revenue_card = StatsCard(
                "销售额", f"¥{self._stats.revenue:.2f}", "", "#27ae60"
            )
            self._cost_card = StatsCard(
                "成本", f"¥{self._stats.cost:.2f}", "", "#e67e22"
            )
            self._profit_card = StatsCard(
                "利润", f"¥{self._stats.profit:.2f}",
                f"利润率: {self._stats.profit_rate:.1f}%",
                "#9b59b6"
            )
        else:
            self._order_card = StatsCard("订单数", "0", "", "#3498db")
            self._revenue_card = StatsCard("销售额", "¥0.00", "", "#27ae60")
            self._cost_card = StatsCard("成本", "¥0.00", "", "#e67e22")
            self._profit_card = StatsCard("利润", "¥0.00", "利润率: 0%", "#9b59b6")
        
        cards_layout.addWidget(self._order_card, 0, 0)
        cards_layout.addWidget(self._revenue_card, 0, 1)
        cards_layout.addWidget(self._cost_card, 0, 2)
        cards_layout.addWidget(self._profit_card, 0, 3)
        
        layout.addLayout(cards_layout)
        
        # 应用样式
        self.setStyleSheet("""
            #periodStatsPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
        """)
    
    def update_stats(self, stats: PeriodStats):
        """更新统计数据"""
        self._stats = stats
        self._order_card.update_value(str(stats.order_count))
        self._revenue_card.update_value(f"¥{stats.revenue:.2f}")
        self._cost_card.update_value(f"¥{stats.cost:.2f}")
        self._profit_card.update_value(
            f"¥{stats.profit:.2f}",
            f"利润率: {stats.profit_rate:.1f}%"
        )


class StoreContributionChart(QFrame):
    """店铺贡献饼图"""
    
    def __init__(self, contributions: List[StoreContribution] = None, parent=None):
        super().__init__(parent)
        self._contributions = contributions or []
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("contributionChart")
        self.setMinimumHeight(300)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题
        title_label = QLabel("店铺利润贡献")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 创建饼图
        self._chart = QChart()
        self._chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
        self._chart.legend().setVisible(True)
        self._chart.legend().setAlignment(Qt.AlignmentFlag.AlignRight)
        self._chart.setBackgroundVisible(False)
        
        self._series = QPieSeries()
        self._update_chart_data()
        
        self._chart.addSeries(self._series)
        
        chart_view = QChartView(self._chart)
        chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        layout.addWidget(chart_view)
        
        # 应用样式
        self.setStyleSheet("""
            #contributionChart {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
        """)
    
    def _update_chart_data(self):
        """更新图表数据"""
        self._series.clear()
        
        colors = [
            "#3498db", "#27ae60", "#e74c3c", "#9b59b6",
            "#f39c12", "#1abc9c", "#e67e22", "#34495e"
        ]
        
        if not self._contributions:
            # 显示空状态
            slice = self._series.append("暂无数据", 100)
            slice.setBrush(QColor("#bdc3c7"))
            return
        
        for i, contrib in enumerate(self._contributions):
            if contrib.percentage > 0:
                slice = self._series.append(
                    f"{contrib.store_name} ({contrib.percentage:.1f}%)",
                    contrib.percentage
                )
                slice.setBrush(QColor(colors[i % len(colors)]))
                slice.setLabelVisible(contrib.percentage >= 5)
    
    def update_contributions(self, contributions: List[StoreContribution]):
        """更新贡献数据"""
        self._contributions = contributions
        self._update_chart_data()


class PendingOrdersTable(QFrame):
    """待处理订单快捷列表"""
    
    order_clicked = pyqtSignal(str)  # 订单ID
    
    def __init__(self, orders: List[dict] = None, parent=None):
        super().__init__(parent)
        self._orders = orders or []
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("pendingOrdersTable")
        self.setMinimumHeight(300)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("待处理订单")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        self._count_label = QLabel(f"共 {len(self._orders)} 个")
        self._count_label.setStyleSheet("color: #7f8c8d;")
        header_layout.addWidget(self._count_label)
        
        layout.addLayout(header_layout)
        
        # 表格
        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["订单号", "店铺", "商品", "金额"])
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self._table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Fixed
        )
        self._table.setColumnWidth(0, 150)
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)
        
        self._update_table_data()
        
        layout.addWidget(self._table)
        
        # 应用样式
        self.setStyleSheet("""
            #pendingOrdersTable {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            QTableWidget {
                border: none;
                background-color: white;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QTableWidget::item:selected {
                background-color: #3498db;
                color: white;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                border: none;
                border-bottom: 1px solid #ddd;
                padding: 10px;
                font-weight: bold;
            }
        """)
    
    def _update_table_data(self):
        """更新表格数据"""
        self._table.setRowCount(len(self._orders))
        
        for row, order in enumerate(self._orders):
            self._table.setItem(
                row, 0, QTableWidgetItem(order.get("order_sn", ""))
            )
            self._table.setItem(
                row, 1, QTableWidgetItem(order.get("store_name", ""))
            )
            self._table.setItem(
                row, 2, QTableWidgetItem(order.get("product_name", ""))
            )
            self._table.setItem(
                row, 3, QTableWidgetItem(f"¥{order.get('sell_price', 0):.2f}")
            )
            
            # 存储订单ID
            self._table.item(row, 0).setData(
                Qt.ItemDataRole.UserRole, order.get("order_id")
            )
    
    def _on_row_double_clicked(self, row: int, col: int):
        """行双击事件"""
        item = self._table.item(row, 0)
        if item:
            order_id = item.data(Qt.ItemDataRole.UserRole)
            if order_id:
                self.order_clicked.emit(order_id)
    
    def update_orders(self, orders: List[dict]):
        """更新订单列表"""
        self._orders = orders
        self._count_label.setText(f"共 {len(orders)} 个")
        self._update_table_data()


class DashboardView(QWidget):
    """仪表盘视图"""
    
    navigate_to_orders = pyqtSignal()  # 导航到订单管理
    
    def __init__(self, report_service: ReportService, parent=None):
        super().__init__(parent)
        self._report_service = report_service
        self._setup_ui()
        self._load_data()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("仪表盘")
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        # 刷新按钮
        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.setObjectName("refreshBtn")
        refresh_btn.clicked.connect(self._load_data)
        header_layout.addWidget(refresh_btn)
        
        layout.addLayout(header_layout)
        
        # 滚动区域
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(16)
        
        # 今日统计
        self._today_panel = PeriodStatsPanel("今日统计")
        content_layout.addWidget(self._today_panel)
        
        # 本周和本月统计
        period_layout = QHBoxLayout()
        period_layout.setSpacing(16)
        
        self._week_panel = PeriodStatsPanel("本周统计")
        period_layout.addWidget(self._week_panel)
        
        self._month_panel = PeriodStatsPanel("本月统计")
        period_layout.addWidget(self._month_panel)
        
        content_layout.addLayout(period_layout)
        
        # 下半部分：饼图和待处理订单
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(16)
        
        # 店铺贡献饼图
        self._contribution_chart = StoreContributionChart()
        self._contribution_chart.setMinimumWidth(400)
        bottom_layout.addWidget(self._contribution_chart, 1)
        
        # 待处理订单列表
        self._pending_orders_table = PendingOrdersTable()
        self._pending_orders_table.setMinimumWidth(400)
        self._pending_orders_table.order_clicked.connect(self._on_order_clicked)
        bottom_layout.addWidget(self._pending_orders_table, 1)
        
        content_layout.addLayout(bottom_layout)
        
        content_layout.addStretch()
        
        scroll_area.setWidget(content_widget)
        layout.addWidget(scroll_area)
        
        # 应用样式
        self._apply_styles()
    
    def _load_data(self):
        """加载数据"""
        try:
            stats = self._report_service.get_dashboard_stats()
            
            # 更新今日统计
            self._today_panel.update_stats(stats.today)
            
            # 更新本周统计
            self._week_panel.update_stats(stats.this_week)
            
            # 更新本月统计
            self._month_panel.update_stats(stats.this_month)
            
            # 更新店铺贡献
            self._contribution_chart.update_contributions(stats.store_contributions)
            
            # 更新待处理订单
            pending_orders = self._report_service.get_pending_orders(limit=10)
            self._pending_orders_table.update_orders(pending_orders)
            
        except Exception as e:
            print(f"加载仪表盘数据失败: {e}")
    
    def _on_order_clicked(self, order_id: str):
        """订单点击事件"""
        self.navigate_to_orders.emit()
    
    def refresh(self):
        """刷新视图"""
        self._load_data()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #refreshBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 13px;
            }
            #refreshBtn:hover {
                background-color: #bdc3c7;
            }
        """)
