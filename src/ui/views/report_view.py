"""报表视图 - 日期范围选择器、报表数据表格、导出按钮"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QDateEdit, QComboBox, QMessageBox, QFileDialog,
    QSizePolicy, QSpacerItem
)
from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtGui import QFont

from src.services.report_service import (
    ReportService, ReportFilter, OrderReport
)


class DateRangeSelector(QFrame):
    """日期范围选择器"""
    
    date_changed = pyqtSignal(datetime, datetime)  # 开始日期, 结束日期
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("dateRangeSelector")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        
        # 快捷选择
        quick_label = QLabel("快捷选择:")
        layout.addWidget(quick_label)
        
        self._quick_combo = QComboBox()
        self._quick_combo.addItems([
            "今日", "昨日", "本周", "上周", "本月", "上月", "自定义"
        ])
        self._quick_combo.currentIndexChanged.connect(self._on_quick_select)
        layout.addWidget(self._quick_combo)
        
        layout.addSpacerItem(QSpacerItem(20, 0))
        
        # 开始日期
        start_label = QLabel("开始日期:")
        layout.addWidget(start_label)
        
        self._start_date = QDateEdit()
        self._start_date.setCalendarPopup(True)
        self._start_date.setDate(QDate.currentDate().addDays(-30))
        self._start_date.setDisplayFormat("yyyy-MM-dd")
        self._start_date.dateChanged.connect(self._on_date_changed)
        layout.addWidget(self._start_date)
        
        # 结束日期
        end_label = QLabel("结束日期:")
        layout.addWidget(end_label)
        
        self._end_date = QDateEdit()
        self._end_date.setCalendarPopup(True)
        self._end_date.setDate(QDate.currentDate())
        self._end_date.setDisplayFormat("yyyy-MM-dd")
        self._end_date.dateChanged.connect(self._on_date_changed)
        layout.addWidget(self._end_date)
        
        layout.addStretch()
        
        # 应用样式
        self.setStyleSheet("""
            #dateRangeSelector {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            QComboBox {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 12px;
                min-width: 100px;
            }
            QDateEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 12px;
            }
        """)
    
    def _on_quick_select(self, index: int):
        """快捷选择变更"""
        today = QDate.currentDate()
        
        if index == 0:  # 今日
            self._start_date.setDate(today)
            self._end_date.setDate(today)
        elif index == 1:  # 昨日
            yesterday = today.addDays(-1)
            self._start_date.setDate(yesterday)
            self._end_date.setDate(yesterday)
        elif index == 2:  # 本周
            days_to_monday = today.dayOfWeek() - 1
            monday = today.addDays(-days_to_monday)
            self._start_date.setDate(monday)
            self._end_date.setDate(today)
        elif index == 3:  # 上周
            days_to_monday = today.dayOfWeek() - 1
            this_monday = today.addDays(-days_to_monday)
            last_monday = this_monday.addDays(-7)
            last_sunday = this_monday.addDays(-1)
            self._start_date.setDate(last_monday)
            self._end_date.setDate(last_sunday)
        elif index == 4:  # 本月
            first_day = QDate(today.year(), today.month(), 1)
            self._start_date.setDate(first_day)
            self._end_date.setDate(today)
        elif index == 5:  # 上月
            first_day_this_month = QDate(today.year(), today.month(), 1)
            last_day_last_month = first_day_this_month.addDays(-1)
            first_day_last_month = QDate(
                last_day_last_month.year(),
                last_day_last_month.month(),
                1
            )
            self._start_date.setDate(first_day_last_month)
            self._end_date.setDate(last_day_last_month)
        # index == 6 是自定义，不做任何操作
    
    def _on_date_changed(self):
        """日期变更"""
        # 切换到自定义模式
        self._quick_combo.blockSignals(True)
        self._quick_combo.setCurrentIndex(6)  # 自定义
        self._quick_combo.blockSignals(False)
        
        start = self._start_date.date().toPyDate()
        end = self._end_date.date().toPyDate()
        
        start_dt = datetime(
            start.year, start.month, start.day,
            0, 0, 0, tzinfo=timezone.utc
        )
        end_dt = datetime(
            end.year, end.month, end.day,
            23, 59, 59, tzinfo=timezone.utc
        )
        
        self.date_changed.emit(start_dt, end_dt)
    
    def get_date_range(self) -> tuple:
        """获取日期范围"""
        start = self._start_date.date().toPyDate()
        end = self._end_date.date().toPyDate()
        
        start_dt = datetime(
            start.year, start.month, start.day,
            0, 0, 0, tzinfo=timezone.utc
        )
        end_dt = datetime(
            end.year, end.month, end.day,
            23, 59, 59, tzinfo=timezone.utc
        )
        
        return start_dt, end_dt


class ReportTable(QFrame):
    """报表数据表格"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._reports: List[OrderReport] = []
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("reportTable")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # 表格
        self._table = QTableWidget()
        self._table.setColumnCount(9)
        self._table.setHorizontalHeaderLabels([
            "订单号", "店铺", "商品名称", "售价",
            "成本", "利润", "利润率", "订单日期", "状态"
        ])
        
        # 设置列宽
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # 商品名称列拉伸
        
        self._table.setColumnWidth(0, 150)  # 订单号
        self._table.setColumnWidth(1, 100)  # 店铺
        self._table.setColumnWidth(3, 80)   # 售价
        self._table.setColumnWidth(4, 80)   # 成本
        self._table.setColumnWidth(5, 80)   # 利润
        self._table.setColumnWidth(6, 80)   # 利润率
        self._table.setColumnWidth(7, 150)  # 订单日期
        self._table.setColumnWidth(8, 80)   # 状态
        
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        
        layout.addWidget(self._table)
        
        # 应用样式
        self.setStyleSheet("""
            #reportTable {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            QTableWidget {
                border: none;
                background-color: white;
                alternate-background-color: #f9f9f9;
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
    
    def update_data(self, reports: List[OrderReport]):
        """更新表格数据"""
        self._reports = reports
        self._table.setRowCount(len(reports))
        
        status_map = {
            "pending": "待处理",
            "matched": "已匹配",
            "ordered": "已下单",
            "shipped": "已发货",
            "completed": "已完成",
        }
        
        for row, report in enumerate(reports):
            self._table.setItem(row, 0, QTableWidgetItem(report.order_sn))
            self._table.setItem(row, 1, QTableWidgetItem(report.store_name))
            self._table.setItem(row, 2, QTableWidgetItem(report.product_name))
            self._table.setItem(row, 3, QTableWidgetItem(f"¥{report.sell_price:.2f}"))
            self._table.setItem(row, 4, QTableWidgetItem(f"¥{report.cost_price:.2f}"))
            
            # 利润（根据正负显示不同颜色）
            profit_item = QTableWidgetItem(f"¥{report.profit:.2f}")
            if report.profit >= 0:
                profit_item.setForeground(Qt.GlobalColor.darkGreen)
            else:
                profit_item.setForeground(Qt.GlobalColor.red)
            self._table.setItem(row, 5, profit_item)
            
            # 利润率
            rate_item = QTableWidgetItem(f"{report.profit_rate:.1f}%")
            if report.profit_rate >= 0:
                rate_item.setForeground(Qt.GlobalColor.darkGreen)
            else:
                rate_item.setForeground(Qt.GlobalColor.red)
            self._table.setItem(row, 6, rate_item)
            
            self._table.setItem(
                row, 7,
                QTableWidgetItem(report.order_date.strftime("%Y-%m-%d %H:%M"))
            )
            self._table.setItem(
                row, 8,
                QTableWidgetItem(status_map.get(report.status, report.status))
            )
    
    def get_reports(self) -> List[OrderReport]:
        """获取当前报表数据"""
        return self._reports


class ReportSummary(QFrame):
    """报表汇总信息"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("reportSummary")
        self.setFixedHeight(80)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(32)
        
        # 订单数
        self._order_count_label = self._create_stat_widget("订单数", "0")
        layout.addWidget(self._order_count_label)
        
        # 总销售额
        self._revenue_label = self._create_stat_widget("总销售额", "¥0.00")
        layout.addWidget(self._revenue_label)
        
        # 总成本
        self._cost_label = self._create_stat_widget("总成本", "¥0.00")
        layout.addWidget(self._cost_label)
        
        # 总利润
        self._profit_label = self._create_stat_widget("总利润", "¥0.00")
        layout.addWidget(self._profit_label)
        
        # 平均利润率
        self._avg_rate_label = self._create_stat_widget("平均利润率", "0%")
        layout.addWidget(self._avg_rate_label)
        
        layout.addStretch()
        
        # 应用样式
        self.setStyleSheet("""
            #reportSummary {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
        """)
    
    def _create_stat_widget(self, label: str, value: str) -> QWidget:
        """创建统计小部件"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        
        value_label = QLabel(value)
        value_label.setObjectName(f"summaryValue_{label}")
        value_font = QFont()
        value_font.setPointSize(16)
        value_font.setBold(True)
        value_label.setFont(value_font)
        value_label.setStyleSheet("color: #2c3e50;")
        layout.addWidget(value_label)
        
        label_widget = QLabel(label)
        label_widget.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        layout.addWidget(label_widget)
        
        return widget
    
    def update_summary(self, reports: List[OrderReport]):
        """更新汇总信息"""
        order_count = len(reports)
        total_revenue = sum(r.sell_price for r in reports)
        total_cost = sum(r.cost_price for r in reports)
        total_profit = sum(r.profit for r in reports)
        avg_rate = (total_profit / total_cost * 100) if total_cost > 0 else 0
        
        # 更新标签
        self._update_label("订单数", str(order_count))
        self._update_label("总销售额", f"¥{total_revenue:.2f}")
        self._update_label("总成本", f"¥{total_cost:.2f}")
        self._update_label("总利润", f"¥{total_profit:.2f}")
        self._update_label("平均利润率", f"{avg_rate:.1f}%")
    
    def _update_label(self, name: str, value: str):
        """更新指定标签的值"""
        label = self.findChild(QLabel, f"summaryValue_{name}")
        if label:
            label.setText(value)


class ReportView(QWidget):
    """报表视图"""
    
    def __init__(self, report_service: ReportService, parent=None):
        super().__init__(parent)
        self._report_service = report_service
        self._current_filter: Optional[ReportFilter] = None
        self._setup_ui()
        self._load_data()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("报表统计")
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        # 导出按钮
        export_excel_btn = QPushButton("📊 导出Excel")
        export_excel_btn.setObjectName("exportBtn")
        export_excel_btn.clicked.connect(self._on_export_excel)
        header_layout.addWidget(export_excel_btn)
        
        export_csv_btn = QPushButton("📄 导出CSV")
        export_csv_btn.setObjectName("exportBtn")
        export_csv_btn.clicked.connect(self._on_export_csv)
        header_layout.addWidget(export_csv_btn)
        
        # 刷新按钮
        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.setObjectName("refreshBtn")
        refresh_btn.clicked.connect(self._load_data)
        header_layout.addWidget(refresh_btn)
        
        layout.addLayout(header_layout)
        
        # 日期范围选择器
        self._date_selector = DateRangeSelector()
        self._date_selector.date_changed.connect(self._on_date_changed)
        layout.addWidget(self._date_selector)
        
        # 汇总信息
        self._summary = ReportSummary()
        layout.addWidget(self._summary)
        
        # 报表表格
        self._report_table = ReportTable()
        layout.addWidget(self._report_table, 1)
        
        # 应用样式
        self._apply_styles()
    
    def _load_data(self):
        """加载数据"""
        try:
            start_date, end_date = self._date_selector.get_date_range()
            
            self._current_filter = ReportFilter(
                start_date=start_date,
                end_date=end_date,
            )
            
            reports = self._report_service.get_order_report(self._current_filter)
            
            # 更新表格
            self._report_table.update_data(reports)
            
            # 更新汇总
            self._summary.update_summary(reports)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载报表数据失败: {e}")
    
    def _on_date_changed(self, start_date: datetime, end_date: datetime):
        """日期变更"""
        self._load_data()
    
    def _on_export_excel(self):
        """导出Excel"""
        if not self._current_filter:
            QMessageBox.warning(self, "提示", "请先选择日期范围")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出Excel",
            f"order_report_{datetime.now().strftime('%Y%m%d')}.xlsx",
            "Excel Files (*.xlsx)"
        )
        
        if file_path:
            try:
                result_path = self._report_service.export_to_excel(
                    self._current_filter,
                    file_path
                )
                QMessageBox.information(
                    self, "成功", f"报表已导出到:\n{result_path}"
                )
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {e}")
    
    def _on_export_csv(self):
        """导出CSV"""
        if not self._current_filter:
            QMessageBox.warning(self, "提示", "请先选择日期范围")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出CSV",
            f"order_report_{datetime.now().strftime('%Y%m%d')}.csv",
            "CSV Files (*.csv)"
        )
        
        if file_path:
            try:
                result_path = self._report_service.export_to_csv(
                    self._current_filter,
                    file_path
                )
                QMessageBox.information(
                    self, "成功", f"报表已导出到:\n{result_path}"
                )
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {e}")
    
    def refresh(self):
        """刷新视图"""
        self._load_data()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #exportBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 13px;
            }
            #exportBtn:hover {
                background-color: #219a52;
            }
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
