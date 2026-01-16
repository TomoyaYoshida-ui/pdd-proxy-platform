"""主窗口 - 侧边栏导航 + 内容区域"""

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QListWidget, QListWidgetItem, QLabel,
    QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QFont, QIcon

from src.services.security_service import SecurityService


class PlaceholderView(QWidget):
    """占位视图 - 用于尚未实现的功能模块"""
    
    def __init__(self, title: str, description: str = "", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        title_label = QLabel(title)
        title_font = QFont()
        title_font.setPointSize(24)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        if description:
            desc_label = QLabel(description)
            desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            desc_label.setStyleSheet("color: #666;")
            layout.addWidget(desc_label)


class MainWindow(QMainWindow):
    """主窗口 - 侧边栏导航 + 内容区域"""
    
    NAV_ITEMS = [
        ("dashboard", "仪表盘", "📊"),
        ("stores", "店铺管理", "🏪"),
        ("orders", "订单管理", "📦"),
        ("search", "商品搜索", "🔍"),
        ("match", "订单匹配", "🔗"),
        ("logistics", "物流跟踪", "🚚"),
        ("reports", "报表统计", "📈"),
        ("settings", "系统设置", "⚙️"),
    ]
    
    def __init__(self, security_service: SecurityService, parent=None):
        super().__init__(parent)
        self._security_service = security_service
        self._views = {}
        
        self._setup_ui()
        self._apply_styles()
        self._setup_views()
        
        # 默认选中仪表盘
        self._nav_list.setCurrentRow(0)

    def _setup_ui(self):
        """设置UI布局"""
        self.setWindowTitle("拼多多代买管理平台")
        self.setMinimumSize(1200, 800)
        
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # 侧边栏
        sidebar = self._create_sidebar()
        main_layout.addWidget(sidebar)
        
        # 内容区域
        self._content_stack = QStackedWidget()
        self._content_stack.setObjectName("contentStack")
        main_layout.addWidget(self._content_stack, 1)
    
    def _create_sidebar(self) -> QFrame:
        """创建侧边栏"""
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)
        
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Logo/标题区域
        header = QFrame()
        header.setObjectName("sidebarHeader")
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        
        logo_label = QLabel("🛒")
        logo_label.setFont(QFont("", 24))
        header_layout.addWidget(logo_label)
        
        title_label = QLabel("代买平台")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        
        layout.addWidget(header)
        
        # 导航列表
        self._nav_list = QListWidget()
        self._nav_list.setObjectName("navList")
        self._nav_list.setSpacing(2)
        
        for key, name, icon in self.NAV_ITEMS:
            item = QListWidgetItem(f"  {icon}  {name}")
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setSizeHint(QSize(0, 45))
            self._nav_list.addItem(item)
        
        self._nav_list.currentRowChanged.connect(self._on_nav_changed)
        layout.addWidget(self._nav_list)
        
        # 底部空间
        layout.addStretch()
        
        # 版本信息
        version_label = QLabel("v0.1.0")
        version_label.setObjectName("versionLabel")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version_label)
        
        return sidebar

    def _setup_views(self):
        """设置各功能视图（占位）"""
        view_configs = [
            ("dashboard", "仪表盘", "查看今日订单、销售额和利润统计"),
            ("stores", "店铺管理", "管理拼多多店铺账号和授权"),
            ("orders", "订单管理", "查看和处理所有店铺的订单"),
            ("search", "商品搜索", "从来源平台搜索商品并匹配订单"),
            ("match", "订单匹配", "将拼多多订单与来源商品匹配并代下单"),
            ("logistics", "物流跟踪", "跟踪物流信息并同步到拼多多"),
            ("reports", "报表统计", "查看利润报表和导出数据"),
            ("settings", "系统设置", "配置来源平台、同步设置和安全选项"),
        ]
        
        for key, title, desc in view_configs:
            view = PlaceholderView(title, desc)
            self._views[key] = view
            self._content_stack.addWidget(view)
    
    def _on_nav_changed(self, index: int):
        """导航切换处理"""
        if 0 <= index < len(self.NAV_ITEMS):
            self._content_stack.setCurrentIndex(index)
    
    def set_view(self, key: str, view: QWidget):
        """设置指定的视图（用于后续替换占位视图）"""
        if key in self._views:
            old_view = self._views[key]
            index = self._content_stack.indexOf(old_view)
            if index >= 0:
                self._content_stack.removeWidget(old_view)
                self._content_stack.insertWidget(index, view)
                old_view.deleteLater()
        else:
            self._content_stack.addWidget(view)
        
        self._views[key] = view
    
    def get_security_service(self) -> SecurityService:
        """获取安全服务实例"""
        return self._security_service

    def _apply_styles(self):
        """应用样式表"""
        self.setStyleSheet(MAIN_WINDOW_STYLE)


# 基础样式表 (QSS)
MAIN_WINDOW_STYLE = """
/* 主窗口 */
QMainWindow {
    background-color: #f5f5f5;
}

/* 侧边栏 */
#sidebar {
    background-color: #2c3e50;
    border: none;
}

#sidebarHeader {
    background-color: #34495e;
    border-bottom: 1px solid #3d566e;
}

#sidebarHeader QLabel {
    color: white;
}

/* 导航列表 */
#navList {
    background-color: transparent;
    border: none;
    outline: none;
    padding: 10px 5px;
}

#navList::item {
    color: #bdc3c7;
    background-color: transparent;
    border-radius: 5px;
    padding: 5px 10px;
    margin: 2px 5px;
}

#navList::item:hover {
    background-color: #34495e;
    color: white;
}

#navList::item:selected {
    background-color: #3498db;
    color: white;
}

/* 版本标签 */
#versionLabel {
    color: #7f8c8d;
    padding: 10px;
    font-size: 11px;
}

/* 内容区域 */
#contentStack {
    background-color: #f5f5f5;
}

/* 通用按钮样式 */
QPushButton {
    background-color: #3498db;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 8px 16px;
    font-size: 13px;
}

QPushButton:hover {
    background-color: #2980b9;
}

QPushButton:pressed {
    background-color: #2472a4;
}

QPushButton:disabled {
    background-color: #bdc3c7;
}

/* 输入框样式 */
QLineEdit {
    border: 1px solid #ddd;
    border-radius: 4px;
    padding: 8px 12px;
    font-size: 13px;
    background-color: white;
}

QLineEdit:focus {
    border-color: #3498db;
}

QLineEdit:disabled {
    background-color: #ecf0f1;
}

/* 表格样式 */
QTableView {
    background-color: white;
    border: 1px solid #ddd;
    border-radius: 4px;
    gridline-color: #ecf0f1;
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
    border-bottom: 1px solid #ddd;
    padding: 10px;
    font-weight: bold;
}

/* 滚动条样式 */
QScrollBar:vertical {
    background-color: #f5f5f5;
    width: 10px;
    border-radius: 5px;
}

QScrollBar::handle:vertical {
    background-color: #bdc3c7;
    border-radius: 5px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background-color: #95a5a6;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
