"""店铺管理视图 - 店铺列表、添加店铺、状态显示"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout, QDialog, QLineEdit,
    QFormLayout, QMessageBox, QDateTimeEdit, QSizePolicy,
    QSpacerItem
)
from PyQt6.QtCore import Qt, pyqtSignal, QDateTime
from PyQt6.QtGui import QFont

from src.services.store_service import StoreService, Store, StoreStats, StoreStatus


class StoreCard(QFrame):
    """店铺卡片组件"""
    
    clicked = pyqtSignal(str)  # 店铺ID
    edit_clicked = pyqtSignal(str)  # 店铺ID
    delete_clicked = pyqtSignal(str)  # 店铺ID
    refresh_clicked = pyqtSignal(str)  # 店铺ID
    
    def __init__(self, store: Store, stats: Optional[StoreStats] = None, parent=None):
        super().__init__(parent)
        self._store = store
        self._stats = stats
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("storeCard")
        self.setFixedHeight(180)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        
        # 顶部：店铺名称和状态
        top_layout = QHBoxLayout()
        
        name_label = QLabel(self._store.name)
        name_label.setObjectName("storeCardName")
        name_font = QFont()
        name_font.setPointSize(14)
        name_font.setBold(True)
        name_label.setFont(name_font)
        top_layout.addWidget(name_label)
        
        top_layout.addStretch()
        
        status_label = QLabel(self._get_status_text())
        status_label.setObjectName(f"storeStatus{self._store.status.value.capitalize()}")
        top_layout.addWidget(status_label)
        
        layout.addLayout(top_layout)
        
        # 过期时间
        expire_text = self._get_expire_text()
        expire_label = QLabel(expire_text)
        expire_label.setObjectName("storeCardExpire")
        layout.addWidget(expire_label)
        
        # 统计信息
        if self._stats:
            stats_layout = QGridLayout()
            stats_layout.setSpacing(12)
            
            stats_data = [
                ("总订单", str(self._stats.total_orders)),
                ("待处理", str(self._stats.pending_orders)),
                ("已完成", str(self._stats.completed_orders)),
                ("销售额", f"¥{self._stats.total_revenue:.2f}"),
            ]
            
            for i, (label, value) in enumerate(stats_data):
                stat_widget = self._create_stat_widget(label, value)
                stats_layout.addWidget(stat_widget, 0, i)
            
            layout.addLayout(stats_layout)
        
        layout.addStretch()
        
        # 底部按钮
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)
        
        refresh_btn = QPushButton("刷新Token")
        refresh_btn.setObjectName("storeCardBtn")
        refresh_btn.clicked.connect(lambda: self.refresh_clicked.emit(self._store.id))
        btn_layout.addWidget(refresh_btn)
        
        edit_btn = QPushButton("编辑")
        edit_btn.setObjectName("storeCardBtn")
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self._store.id))
        btn_layout.addWidget(edit_btn)
        
        delete_btn = QPushButton("删除")
        delete_btn.setObjectName("storeCardBtnDanger")
        delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self._store.id))
        btn_layout.addWidget(delete_btn)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        # 应用样式
        self._apply_styles()
    
    def _create_stat_widget(self, label: str, value: str) -> QWidget:
        """创建统计小部件"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        
        value_label = QLabel(value)
        value_label.setObjectName("storeStatValue")
        value_font = QFont()
        value_font.setPointSize(16)
        value_font.setBold(True)
        value_label.setFont(value_font)
        layout.addWidget(value_label)
        
        label_widget = QLabel(label)
        label_widget.setObjectName("storeStatLabel")
        layout.addWidget(label_widget)
        
        return widget
    
    def _get_status_text(self) -> str:
        """获取状态文本"""
        status_map = {
            StoreStatus.ACTIVE: "● 正常",
            StoreStatus.EXPIRED: "● 已过期",
            StoreStatus.ERROR: "● 错误",
        }
        return status_map.get(self._store.status, "● 未知")
    
    def _get_expire_text(self) -> str:
        """获取过期时间文本"""
        expire_at = self._store.token_expire_at
        if expire_at.tzinfo is None:
            expire_at = expire_at.replace(tzinfo=timezone.utc)
        
        now = datetime.now(timezone.utc)
        
        if expire_at <= now:
            return "Token已过期"
        
        days_left = (expire_at - now).days
        if days_left <= 0:
            hours_left = int((expire_at - now).total_seconds() / 3600)
            return f"Token将在 {hours_left} 小时后过期"
        elif days_left <= 3:
            return f"Token将在 {days_left} 天后过期 ⚠️"
        else:
            return f"Token有效期至: {expire_at.strftime('%Y-%m-%d')}"
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #storeCard {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #storeCard:hover {
                border-color: #3498db;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }
            #storeCardName {
                color: #2c3e50;
            }
            #storeStatusActive {
                color: #27ae60;
                font-weight: bold;
            }
            #storeStatusExpired {
                color: #e74c3c;
                font-weight: bold;
            }
            #storeStatusError {
                color: #e67e22;
                font-weight: bold;
            }
            #storeCardExpire {
                color: #7f8c8d;
                font-size: 12px;
            }
            #storeStatValue {
                color: #2c3e50;
            }
            #storeStatLabel {
                color: #95a5a6;
                font-size: 11px;
            }
            #storeCardBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
            }
            #storeCardBtn:hover {
                background-color: #bdc3c7;
            }
            #storeCardBtnDanger {
                background-color: #ecf0f1;
                color: #e74c3c;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
            }
            #storeCardBtnDanger:hover {
                background-color: #fadbd8;
            }
        """)
    
    def mousePressEvent(self, event):
        """鼠标点击事件"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._store.id)
        super().mousePressEvent(event)



class AddStoreDialog(QDialog):
    """添加店铺对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setWindowTitle("添加店铺")
        self.setFixedSize(450, 350)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("添加新店铺")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 说明
        desc_label = QLabel("请输入拼多多店铺的授权信息")
        desc_label.setStyleSheet("color: #7f8c8d;")
        layout.addWidget(desc_label)
        
        # 表单
        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        
        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("输入店铺名称")
        form_layout.addRow("店铺名称:", self._name_input)
        
        self._access_token_input = QLineEdit()
        self._access_token_input.setPlaceholderText("输入Access Token")
        form_layout.addRow("Access Token:", self._access_token_input)
        
        self._refresh_token_input = QLineEdit()
        self._refresh_token_input.setPlaceholderText("输入Refresh Token")
        form_layout.addRow("Refresh Token:", self._refresh_token_input)
        
        self._expire_input = QDateTimeEdit()
        self._expire_input.setDateTime(QDateTime.currentDateTime().addDays(30))
        self._expire_input.setCalendarPopup(True)
        self._expire_input.setDisplayFormat("yyyy-MM-dd HH:mm")
        form_layout.addRow("过期时间:", self._expire_input)
        
        layout.addLayout(form_layout)
        
        layout.addStretch()
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        add_btn = QPushButton("添加")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._on_add)
        btn_layout.addWidget(add_btn)
        
        layout.addLayout(btn_layout)
        
        # 应用样式
        self._apply_styles()
    
    def _on_add(self):
        """添加按钮点击"""
        # 验证输入
        if not self._name_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入店铺名称")
            return
        
        if not self._access_token_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入Access Token")
            return
        
        if not self._refresh_token_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入Refresh Token")
            return
        
        self.accept()
    
    def get_store_data(self) -> dict:
        """获取店铺数据"""
        expire_dt = self._expire_input.dateTime().toPyDateTime()
        expire_dt = expire_dt.replace(tzinfo=timezone.utc)
        
        return {
            "name": self._name_input.text().strip(),
            "access_token": self._access_token_input.text().strip(),
            "refresh_token": self._refresh_token_input.text().strip(),
            "token_expire_at": expire_dt,
        }
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            QDialog {
                background-color: white;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            QDateTimeEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            #cancelBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #cancelBtn:hover {
                background-color: #bdc3c7;
            }
            #primaryBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #primaryBtn:hover {
                background-color: #2980b9;
            }
        """)


class EditStoreDialog(QDialog):
    """编辑店铺对话框"""
    
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self._store = store
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setWindowTitle("编辑店铺")
        self.setFixedSize(450, 300)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("编辑店铺信息")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 表单
        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        
        self._name_input = QLineEdit()
        self._name_input.setText(self._store.name)
        form_layout.addRow("店铺名称:", self._name_input)
        
        # 显示店铺ID（只读）
        id_label = QLabel(self._store.id[:8] + "...")
        id_label.setStyleSheet("color: #7f8c8d;")
        form_layout.addRow("店铺ID:", id_label)
        
        # 显示状态
        status_label = QLabel(self._store.status.value)
        form_layout.addRow("状态:", status_label)
        
        layout.addLayout(form_layout)
        
        layout.addStretch()
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        save_btn = QPushButton("保存")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_layout.addWidget(save_btn)
        
        layout.addLayout(btn_layout)
        
        # 应用样式
        self._apply_styles()
    
    def _on_save(self):
        """保存按钮点击"""
        if not self._name_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入店铺名称")
            return
        self.accept()
    
    def get_updated_name(self) -> str:
        """获取更新后的名称"""
        return self._name_input.text().strip()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            QDialog {
                background-color: white;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            #cancelBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #cancelBtn:hover {
                background-color: #bdc3c7;
            }
            #primaryBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #primaryBtn:hover {
                background-color: #2980b9;
            }
        """)


class RefreshTokenDialog(QDialog):
    """刷新Token对话框"""
    
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self._store = store
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setWindowTitle("刷新Token")
        self.setFixedSize(450, 320)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel(f"刷新 {self._store.name} 的Token")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 说明
        desc_label = QLabel("请输入新的授权Token信息")
        desc_label.setStyleSheet("color: #7f8c8d;")
        layout.addWidget(desc_label)
        
        # 表单
        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        
        self._access_token_input = QLineEdit()
        self._access_token_input.setPlaceholderText("输入新的Access Token")
        form_layout.addRow("Access Token:", self._access_token_input)
        
        self._refresh_token_input = QLineEdit()
        self._refresh_token_input.setPlaceholderText("输入新的Refresh Token")
        form_layout.addRow("Refresh Token:", self._refresh_token_input)
        
        self._expire_input = QDateTimeEdit()
        self._expire_input.setDateTime(QDateTime.currentDateTime().addDays(30))
        self._expire_input.setCalendarPopup(True)
        self._expire_input.setDisplayFormat("yyyy-MM-dd HH:mm")
        form_layout.addRow("过期时间:", self._expire_input)
        
        layout.addLayout(form_layout)
        
        layout.addStretch()
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("cancelBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.setObjectName("primaryBtn")
        refresh_btn.clicked.connect(self._on_refresh)
        btn_layout.addWidget(refresh_btn)
        
        layout.addLayout(btn_layout)
        
        # 应用样式
        self._apply_styles()
    
    def _on_refresh(self):
        """刷新按钮点击"""
        if not self._access_token_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入Access Token")
            return
        
        if not self._refresh_token_input.text().strip():
            QMessageBox.warning(self, "验证错误", "请输入Refresh Token")
            return
        
        self.accept()
    
    def get_token_data(self) -> dict:
        """获取Token数据"""
        expire_dt = self._expire_input.dateTime().toPyDateTime()
        expire_dt = expire_dt.replace(tzinfo=timezone.utc)
        
        return {
            "access_token": self._access_token_input.text().strip(),
            "refresh_token": self._refresh_token_input.text().strip(),
            "token_expire_at": expire_dt,
        }
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            QDialog {
                background-color: white;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            QDateTimeEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            #cancelBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #cancelBtn:hover {
                background-color: #bdc3c7;
            }
            #primaryBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
            }
            #primaryBtn:hover {
                background-color: #2980b9;
            }
        """)



class StoreView(QWidget):
    """店铺管理视图"""
    
    def __init__(self, store_service: StoreService, parent=None):
        super().__init__(parent)
        self._store_service = store_service
        self._store_cards: List[StoreCard] = []
        self._setup_ui()
        self._load_stores()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("店铺管理")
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
        
        # 添加店铺按钮
        add_btn = QPushButton("+ 添加店铺")
        add_btn.setObjectName("addStoreBtn")
        add_btn.clicked.connect(self._on_add_store)
        header_layout.addWidget(add_btn)
        
        layout.addLayout(header_layout)
        
        # 店铺列表区域（可滚动）
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
            QScrollArea > QWidget > QWidget {
                background-color: transparent;
            }
        """)
        
        self._stores_container = QWidget()
        self._stores_layout = QGridLayout(self._stores_container)
        self._stores_layout.setSpacing(16)
        self._stores_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        
        scroll_area.setWidget(self._stores_container)
        layout.addWidget(scroll_area)
        
        # 空状态提示
        self._empty_label = QLabel("暂无店铺，点击上方按钮添加")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #95a5a6; font-size: 14px; padding: 40px;")
        self._empty_label.hide()
        layout.addWidget(self._empty_label)
        
        # 应用样式
        self._apply_styles()
    
    def _load_stores(self):
        """加载店铺列表"""
        # 清除现有卡片
        for card in self._store_cards:
            card.deleteLater()
        self._store_cards.clear()
        
        # 清除布局中的所有项
        while self._stores_layout.count():
            item = self._stores_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        try:
            stores = self._store_service.list_stores()
            
            if not stores:
                self._empty_label.show()
                self._stats_label.setText("共 0 个店铺")
                return
            
            self._empty_label.hide()
            
            # 统计信息
            active_count = sum(1 for s in stores if s.status == StoreStatus.ACTIVE)
            expired_count = sum(1 for s in stores if s.status == StoreStatus.EXPIRED)
            self._stats_label.setText(
                f"共 {len(stores)} 个店铺 | 正常: {active_count} | 过期: {expired_count}"
            )
            
            # 创建店铺卡片
            for i, store in enumerate(stores):
                try:
                    stats = self._store_service.get_store_stats(store.id)
                except Exception:
                    stats = None
                
                card = StoreCard(store, stats)
                card.setFixedWidth(320)
                card.clicked.connect(self._on_store_clicked)
                card.edit_clicked.connect(self._on_edit_store)
                card.delete_clicked.connect(self._on_delete_store)
                card.refresh_clicked.connect(self._on_refresh_token)
                
                row = i // 3
                col = i % 3
                self._stores_layout.addWidget(card, row, col)
                self._store_cards.append(card)
            
            # 添加弹性空间
            spacer = QSpacerItem(0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self._stores_layout.addItem(spacer, (len(stores) // 3) + 1, 0, 1, 3)
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载店铺列表失败: {e}")
    
    def _on_add_store(self):
        """添加店铺"""
        dialog = AddStoreDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_store_data()
            try:
                self._store_service.add_store(
                    name=data["name"],
                    access_token=data["access_token"],
                    refresh_token=data["refresh_token"],
                    token_expire_at=data["token_expire_at"],
                )
                QMessageBox.information(self, "成功", "店铺添加成功")
                self._load_stores()
            except Exception as e:
                QMessageBox.critical(self, "错误", f"添加店铺失败: {e}")
    
    def _on_store_clicked(self, store_id: str):
        """店铺卡片点击"""
        # 可以在这里实现店铺详情展示
        pass
    
    def _on_edit_store(self, store_id: str):
        """编辑店铺"""
        try:
            store = self._store_service.get_store(store_id)
            dialog = EditStoreDialog(store, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                new_name = dialog.get_updated_name()
                self._store_service.update_store(store_id, name=new_name)
                QMessageBox.information(self, "成功", "店铺信息已更新")
                self._load_stores()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"编辑店铺失败: {e}")
    
    def _on_delete_store(self, store_id: str):
        """删除店铺"""
        reply = QMessageBox.question(
            self,
            "确认删除",
            "确定要删除这个店铺吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                self._store_service.remove_store(store_id)
                QMessageBox.information(self, "成功", "店铺已删除")
                self._load_stores()
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除店铺失败: {e}")
    
    def _on_refresh_token(self, store_id: str):
        """刷新Token"""
        try:
            store = self._store_service.get_store(store_id)
            dialog = RefreshTokenDialog(store, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                data = dialog.get_token_data()
                self._store_service.refresh_token(
                    store_id=store_id,
                    new_access_token=data["access_token"],
                    new_refresh_token=data["refresh_token"],
                    new_expire_at=data["token_expire_at"],
                )
                QMessageBox.information(self, "成功", "Token已刷新")
                self._load_stores()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"刷新Token失败: {e}")
    
    def refresh(self):
        """刷新视图"""
        self._load_stores()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #addStoreBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            #addStoreBtn:hover {
                background-color: #219a52;
            }
        """)
