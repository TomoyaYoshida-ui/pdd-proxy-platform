"""系统设置视图 - 来源平台配置、自动同步设置、密码修改、Chrome配置"""

from typing import Optional, List
from dataclasses import dataclass
import asyncio

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QFormLayout, QDialog, QLineEdit,
    QMessageBox, QSpinBox, QCheckBox, QComboBox, QGroupBox,
    QTabWidget, QListWidget, QListWidgetItem, QSizePolicy,
    QTextEdit, QFileDialog, QProgressBar
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QThread
from PyQt6.QtGui import QFont, QColor

from src.services.security_service import SecurityService
from src.services.crawler_service import CrawlerService, PlatformConfig, PlatformLoginStatus
from src.services.order_service import OrderService
from src.crawlers import SourcePlatform
from src.utils.chrome_detector import ChromeDetectionResult


class PlatformConfigCard(QFrame):
    """平台配置卡片"""
    
    config_changed = pyqtSignal(SourcePlatform, dict)  # 平台, 配置数据
    login_requested = pyqtSignal(SourcePlatform)  # 平台
    
    def __init__(self, config: PlatformConfig, parent=None):
        super().__init__(parent)
        self._config = config
        self._setup_ui()

    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("platformCard")
        self.setFixedHeight(340)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        
        # 顶部：平台名称和启用开关
        top_layout = QHBoxLayout()
        
        platform_name = self._get_platform_display_name()
        name_label = QLabel(f"🏪 {platform_name}")
        name_font = QFont()
        name_font.setPointSize(14)
        name_font.setBold(True)
        name_label.setFont(name_font)
        top_layout.addWidget(name_label)
        
        top_layout.addStretch()
        
        self._enabled_checkbox = QCheckBox("启用")
        self._enabled_checkbox.setChecked(self._config.enabled)
        self._enabled_checkbox.stateChanged.connect(self._on_config_changed)
        top_layout.addWidget(self._enabled_checkbox)
        
        self._login_btn = QPushButton("打开登录页")
        self._login_btn.setObjectName("loginBtn")
        self._login_btn.clicked.connect(lambda: self.login_requested.emit(self._config.platform))
        top_layout.addWidget(self._login_btn)

        layout.addLayout(top_layout)
        
        # 配置表单
        form_layout = QFormLayout()
        form_layout.setSpacing(8)
        
        # 优先级
        self._priority_spin = QSpinBox()
        self._priority_spin.setRange(0, 10)
        self._priority_spin.setValue(self._config.priority)
        self._priority_spin.valueChanged.connect(self._on_config_changed)
        form_layout.addRow("优先级:", self._priority_spin)
        
        # 代理URL
        self._proxy_input = QLineEdit()
        self._proxy_input.setPlaceholderText("http://proxy:port (可选)")
        if self._config.proxy_url:
            self._proxy_input.setText(self._config.proxy_url)
        self._proxy_input.textChanged.connect(self._on_config_changed)
        form_layout.addRow("代理地址:", self._proxy_input)
        
        # 爬取间隔
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(500, 10000)
        self._interval_spin.setSingleStep(100)
        self._interval_spin.setSuffix(" ms")
        self._interval_spin.setValue(self._config.crawl_interval)
        self._interval_spin.valueChanged.connect(self._on_config_changed)
        form_layout.addRow("爬取间隔:", self._interval_spin)

        self._cookies_input = QTextEdit()
        self._cookies_input.setPlaceholderText("Cookies(JSON 数组，来自浏览器导出，可选)")
        self._cookies_input.setFixedHeight(90)
        if self._config.cookies:
            self._cookies_input.setPlainText(self._config.cookies)
        self._cookies_input.textChanged.connect(self._on_config_changed)
        form_layout.addRow("Cookies:", self._cookies_input)
        
        layout.addLayout(form_layout)
        layout.addStretch()
        
        self._apply_styles()

    def _get_platform_display_name(self) -> str:
        """获取平台显示名称"""
        names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
        }
        return names.get(self._config.platform, self._config.platform.value)
    
    def _on_config_changed(self):
        """配置变更"""
        cookies = self._cookies_input.toPlainText().strip() if hasattr(self, "_cookies_input") else ""
        config_data = {
            "enabled": self._enabled_checkbox.isChecked(),
            "priority": self._priority_spin.value(),
            "proxy_url": self._proxy_input.text().strip() or None,
            "crawl_interval": self._interval_spin.value(),
            "cookies": cookies or None,
        }
        self.config_changed.emit(self._config.platform, config_data)
    
    def get_config_data(self) -> dict:
        """获取当前配置数据"""
        cookies = self._cookies_input.toPlainText().strip() if hasattr(self, "_cookies_input") else ""
        return {
            "enabled": self._enabled_checkbox.isChecked(),
            "priority": self._priority_spin.value(),
            "proxy_url": self._proxy_input.text().strip() or None,
            "crawl_interval": self._interval_spin.value(),
            "cookies": cookies or None,
        }
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #platformCard {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            QSpinBox, QLineEdit, QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QSpinBox:focus, QLineEdit:focus, QTextEdit:focus {
                border-color: #3498db;
            }
            QCheckBox {
                font-size: 13px;
            }
            #loginBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
            }
            #loginBtn:hover {
                background-color: #dfe6e9;
            }
        """)


class PlatformLoginWorker(QThread):
    finished = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, crawler_service: CrawlerService, platform: SourcePlatform):
        super().__init__()
        self._crawler_service = crawler_service
        self._platform = platform

    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._crawler_service.open_platform_login(self._platform))
            loop.close()
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))


class ChangePasswordDialog(QDialog):
    """修改密码对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setWindowTitle("修改主密码")
        self.setFixedSize(400, 280)
        self.setModal(True)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("修改主密码")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 表单
        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        
        self._current_password = QLineEdit()
        self._current_password.setEchoMode(QLineEdit.EchoMode.Password)
        self._current_password.setPlaceholderText("输入当前密码")
        form_layout.addRow("当前密码:", self._current_password)
        
        self._new_password = QLineEdit()
        self._new_password.setEchoMode(QLineEdit.EchoMode.Password)
        self._new_password.setPlaceholderText("输入新密码")
        form_layout.addRow("新密码:", self._new_password)
        
        self._confirm_password = QLineEdit()
        self._confirm_password.setEchoMode(QLineEdit.EchoMode.Password)
        self._confirm_password.setPlaceholderText("确认新密码")
        form_layout.addRow("确认密码:", self._confirm_password)
        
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
        self._apply_styles()

    def _on_save(self):
        """保存按钮点击"""
        if not self._current_password.text():
            QMessageBox.warning(self, "验证错误", "请输入当前密码")
            return
        
        if not self._new_password.text():
            QMessageBox.warning(self, "验证错误", "请输入新密码")
            return
        
        if len(self._new_password.text()) < 6:
            QMessageBox.warning(self, "验证错误", "新密码长度至少6位")
            return
        
        if self._new_password.text() != self._confirm_password.text():
            QMessageBox.warning(self, "验证错误", "两次输入的密码不一致")
            return
        
        self.accept()
    
    def get_passwords(self) -> tuple:
        """获取密码数据"""
        return (
            self._current_password.text(),
            self._new_password.text(),
        )
    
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


class SyncSettingsPanel(QFrame):
    """自动同步设置面板"""
    
    settings_changed = pyqtSignal(dict)  # 设置数据
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("syncSettingsPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("🔄 自动同步设置")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 启用自动同步
        self._auto_sync_checkbox = QCheckBox("启用自动同步订单")
        self._auto_sync_checkbox.stateChanged.connect(self._on_settings_changed)
        layout.addWidget(self._auto_sync_checkbox)
        
        # 同步间隔
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("同步间隔:"))
        
        self._interval_spin = QSpinBox()
        self._interval_spin.setRange(1, 60)
        self._interval_spin.setValue(5)
        self._interval_spin.setSuffix(" 分钟")
        self._interval_spin.valueChanged.connect(self._on_settings_changed)
        interval_layout.addWidget(self._interval_spin)
        interval_layout.addStretch()
        
        layout.addLayout(interval_layout)
        
        # 同步选项
        self._sync_pending_checkbox = QCheckBox("仅同步待处理订单")
        self._sync_pending_checkbox.stateChanged.connect(self._on_settings_changed)
        layout.addWidget(self._sync_pending_checkbox)
        
        self._notify_new_checkbox = QCheckBox("新订单通知")
        self._notify_new_checkbox.setChecked(True)
        self._notify_new_checkbox.stateChanged.connect(self._on_settings_changed)
        layout.addWidget(self._notify_new_checkbox)
        
        layout.addStretch()
        self._apply_styles()

    def _on_settings_changed(self):
        """设置变更"""
        self.settings_changed.emit(self.get_settings())
    
    def get_settings(self) -> dict:
        """获取当前设置"""
        return {
            "auto_sync_enabled": self._auto_sync_checkbox.isChecked(),
            "sync_interval_minutes": self._interval_spin.value(),
            "sync_pending_only": self._sync_pending_checkbox.isChecked(),
            "notify_new_orders": self._notify_new_checkbox.isChecked(),
        }
    
    def set_settings(self, settings: dict):
        """设置当前值"""
        if "auto_sync_enabled" in settings:
            self._auto_sync_checkbox.setChecked(settings["auto_sync_enabled"])
        if "sync_interval_minutes" in settings:
            self._interval_spin.setValue(settings["sync_interval_minutes"])
        if "sync_pending_only" in settings:
            self._sync_pending_checkbox.setChecked(settings["sync_pending_only"])
        if "notify_new_orders" in settings:
            self._notify_new_checkbox.setChecked(settings["notify_new_orders"])
    
    def is_auto_sync_enabled(self) -> bool:
        """是否启用自动同步"""
        return self._auto_sync_checkbox.isChecked()
    
    def get_sync_interval_ms(self) -> int:
        """获取同步间隔（毫秒）"""
        return self._interval_spin.value() * 60 * 1000
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #syncSettingsPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            QSpinBox {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 12px;
                min-width: 100px;
            }
            QSpinBox:focus {
                border-color: #3498db;
            }
            QCheckBox {
                font-size: 13px;
            }
        """)


class SecuritySettingsPanel(QFrame):
    """安全设置面板"""
    
    change_password_clicked = pyqtSignal()
    
    def __init__(self, security_service: SecurityService, parent=None):
        super().__init__(parent)
        self._security_service = security_service
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("securityPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("🔒 安全设置")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 密码状态
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("主密码状态:"))
        
        self._status_label = QLabel("已设置 ✓")
        self._status_label.setStyleSheet("color: #27ae60; font-weight: bold;")
        status_layout.addWidget(self._status_label)
        status_layout.addStretch()
        
        layout.addLayout(status_layout)
        
        # 锁定信息
        threshold = self._security_service.get_lockout_threshold()
        info_label = QLabel(f"连续 {threshold} 次密码错误将锁定账户")
        info_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        layout.addWidget(info_label)
        
        # 修改密码按钮
        change_pwd_btn = QPushButton("修改主密码")
        change_pwd_btn.setObjectName("changePwdBtn")
        change_pwd_btn.clicked.connect(self.change_password_clicked.emit)
        layout.addWidget(change_pwd_btn)
        
        layout.addStretch()
        self._apply_styles()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #securityPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #changePwdBtn {
                background-color: #e74c3c;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
            }
            #changePwdBtn:hover {
                background-color: #c0392b;
            }
        """)


class ChromeDetectWorker(QThread):
    """Chrome 自动检测工作线程"""
    finished = pyqtSignal(object)  # ChromeDetectionResult
    error = pyqtSignal(str)

    def __init__(self, crawler_service: CrawlerService):
        super().__init__()
        self._crawler_service = crawler_service

    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self._crawler_service.auto_detect_chrome())
            loop.close()
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class ChromeValidateWorker(QThread):
    """Chrome 路径验证工作线程"""
    finished = pyqtSignal(object)  # ChromeDetectionResult
    error = pyqtSignal(str)

    def __init__(self, crawler_service: CrawlerService, path: str):
        super().__init__()
        self._crawler_service = crawler_service
        self._path = path

    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self._crawler_service.set_chrome_path(self._path))
            loop.close()
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class ChromeConfigPanel(QFrame):
    """Chrome 浏览器配置面板
    
    提供 Chrome 路径配置选项，包括：
    - 显示当前配置的 Chrome 路径
    - 浏览按钮选择 Chrome 可执行文件
    - 自动检测按钮
    - 路径验证反馈
    
    Requirements: 8.1, 8.2
    """
    
    config_changed = pyqtSignal(dict)  # 配置数据
    
    def __init__(self, crawler_service: CrawlerService, parent=None):
        super().__init__(parent)
        self._crawler_service = crawler_service
        self._detect_worker: Optional[ChromeDetectWorker] = None
        self._validate_worker: Optional[ChromeValidateWorker] = None
        self._setup_ui()
        self._load_chrome_config()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("chromeConfigPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        
        # 标题
        title_label = QLabel("🌐 Chrome 浏览器配置")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 说明
        desc_label = QLabel("配置本地 Chrome 浏览器路径，用于有头爬虫模式")
        desc_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        layout.addWidget(desc_label)
        
        # Chrome 路径输入区域
        path_layout = QHBoxLayout()
        
        path_label = QLabel("Chrome 路径:")
        path_layout.addWidget(path_label)
        
        self._path_input = QLineEdit()
        self._path_input.setPlaceholderText("请选择或输入 Chrome 可执行文件路径")
        self._path_input.setMinimumWidth(400)
        self._path_input.textChanged.connect(self._on_path_changed)
        path_layout.addWidget(self._path_input, 1)
        
        # 浏览按钮
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("browseBtn")
        browse_btn.clicked.connect(self._on_browse_clicked)
        path_layout.addWidget(browse_btn)
        
        layout.addLayout(path_layout)
        
        # 操作按钮区域
        btn_layout = QHBoxLayout()
        
        # 自动检测按钮
        self._detect_btn = QPushButton("🔍 自动检测")
        self._detect_btn.setObjectName("detectBtn")
        self._detect_btn.clicked.connect(self._on_auto_detect)
        btn_layout.addWidget(self._detect_btn)
        
        # 验证按钮
        self._validate_btn = QPushButton("✓ 验证路径")
        self._validate_btn.setObjectName("validateBtn")
        self._validate_btn.clicked.connect(self._on_validate_path)
        btn_layout.addWidget(self._validate_btn)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        # 验证状态显示区域
        status_frame = QFrame()
        status_frame.setObjectName("statusFrame")
        status_layout = QVBoxLayout(status_frame)
        status_layout.setContentsMargins(12, 12, 12, 12)
        status_layout.setSpacing(8)
        
        # 状态图标和文字
        status_header = QHBoxLayout()
        self._status_icon = QLabel("⚪")
        self._status_icon.setStyleSheet("font-size: 16px;")
        status_header.addWidget(self._status_icon)
        
        self._status_label = QLabel("未配置")
        self._status_label.setStyleSheet("font-weight: bold;")
        status_header.addWidget(self._status_label)
        status_header.addStretch()
        status_layout.addLayout(status_header)
        
        # 版本信息
        self._version_label = QLabel("")
        self._version_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        status_layout.addWidget(self._version_label)
        
        # 错误信息
        self._error_label = QLabel("")
        self._error_label.setStyleSheet("color: #e74c3c; font-size: 12px;")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        status_layout.addWidget(self._error_label)
        
        layout.addWidget(status_frame)
        layout.addStretch()
        
        self._apply_styles()
    
    def _load_chrome_config(self):
        """加载 Chrome 配置
        
        如果数据库中有配置则加载，否则自动检测并保存。
        """
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            config = loop.run_until_complete(self._crawler_service.get_chrome_config())
            
            if config.get("chrome_path"):
                self._path_input.setText(config["chrome_path"])
                self._update_status(True, config.get("chrome_version"))
                loop.close()
            else:
                # 没有配置，尝试自动检测
                result = loop.run_until_complete(self._crawler_service.auto_detect_chrome())
                loop.close()
                
                if result.found and result.path:
                    self._path_input.setText(result.path)
                    self._update_status(True, result.version)
                else:
                    self._update_status(False, None, result.error or "未找到 Chrome 浏览器，请手动配置路径")
        except Exception as e:
            self._update_status(False, None, f"加载配置失败: {e}")
    
    def _on_path_changed(self, text: str):
        """路径输入变更"""
        if not text.strip():
            self._update_status(False, None, "请输入 Chrome 路径")
        else:
            # 路径变更时，显示待验证状态
            self._status_icon.setText("⚪")
            self._status_label.setText("待验证")
            self._status_label.setStyleSheet("font-weight: bold; color: #f39c12;")
            self._version_label.setText("")
            self._error_label.hide()
    
    def _on_browse_clicked(self):
        """浏览按钮点击"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Chrome 可执行文件",
            "",
            "可执行文件 (*.exe);;所有文件 (*.*)"
        )
        if file_path:
            self._path_input.setText(file_path)
            # 自动验证选择的路径
            self._on_validate_path()
    
    def _on_auto_detect(self):
        """自动检测 Chrome"""
        self._detect_btn.setEnabled(False)
        self._detect_btn.setText("检测中...")
        self._status_icon.setText("⏳")
        self._status_label.setText("正在检测...")
        self._status_label.setStyleSheet("font-weight: bold; color: #3498db;")
        
        self._detect_worker = ChromeDetectWorker(self._crawler_service)
        self._detect_worker.finished.connect(self._on_detect_finished)
        self._detect_worker.error.connect(self._on_detect_error)
        self._detect_worker.start()
    
    def _on_detect_finished(self, result: ChromeDetectionResult):
        """自动检测完成"""
        self._detect_btn.setEnabled(True)
        self._detect_btn.setText("🔍 自动检测")
        
        if result.found and result.path:
            self._path_input.setText(result.path)
            self._update_status(True, result.version)
            self.config_changed.emit({
                "chrome_path": result.path,
                "chrome_version": result.version,
            })
        else:
            self._update_status(False, None, result.error or "未找到 Chrome 浏览器")
    
    def _on_detect_error(self, error: str):
        """自动检测错误"""
        self._detect_btn.setEnabled(True)
        self._detect_btn.setText("🔍 自动检测")
        self._update_status(False, None, f"检测失败: {error}")
    
    def _on_validate_path(self):
        """验证路径"""
        path = self._path_input.text().strip()
        if not path:
            self._update_status(False, None, "请输入 Chrome 路径")
            return
        
        self._validate_btn.setEnabled(False)
        self._validate_btn.setText("验证中...")
        self._status_icon.setText("⏳")
        self._status_label.setText("正在验证...")
        self._status_label.setStyleSheet("font-weight: bold; color: #3498db;")
        
        self._validate_worker = ChromeValidateWorker(self._crawler_service, path)
        self._validate_worker.finished.connect(self._on_validate_finished)
        self._validate_worker.error.connect(self._on_validate_error)
        self._validate_worker.start()
    
    def _on_validate_finished(self, result: ChromeDetectionResult):
        """验证完成"""
        self._validate_btn.setEnabled(True)
        self._validate_btn.setText("✓ 验证路径")
        
        if result.found:
            self._update_status(True, result.version)
            self.config_changed.emit({
                "chrome_path": result.path,
                "chrome_version": result.version,
            })
        else:
            self._update_status(False, None, result.error or "路径无效")
    
    def _on_validate_error(self, error: str):
        """验证错误"""
        self._validate_btn.setEnabled(True)
        self._validate_btn.setText("✓ 验证路径")
        self._update_status(False, None, f"验证失败: {error}")
    
    def _update_status(self, valid: bool, version: Optional[str], error: Optional[str] = None):
        """更新状态显示
        
        Args:
            valid: 是否有效
            version: Chrome 版本
            error: 错误信息
        """
        if valid:
            self._status_icon.setText("✅")
            self._status_label.setText("已配置")
            self._status_label.setStyleSheet("font-weight: bold; color: #27ae60;")
            if version:
                self._version_label.setText(f"Chrome 版本: {version}")
            else:
                self._version_label.setText("")
            self._error_label.hide()
        else:
            self._status_icon.setText("❌")
            self._status_label.setText("未配置")
            self._status_label.setStyleSheet("font-weight: bold; color: #e74c3c;")
            self._version_label.setText("")
            if error:
                self._error_label.setText(error)
                self._error_label.show()
            else:
                self._error_label.hide()
    
    def get_chrome_path(self) -> str:
        """获取当前配置的 Chrome 路径"""
        return self._path_input.text().strip()
    
    def refresh(self):
        """刷新配置"""
        self._load_chrome_config()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #chromeConfigPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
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
            #browseBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
            }
            #browseBtn:hover {
                background-color: #dfe6e9;
            }
            #detectBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
            }
            #detectBtn:hover {
                background-color: #2980b9;
            }
            #detectBtn:disabled {
                background-color: #bdc3c7;
            }
            #validateBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
            }
            #validateBtn:hover {
                background-color: #219a52;
            }
            #validateBtn:disabled {
                background-color: #bdc3c7;
            }
            #statusFrame {
                background-color: #f8f9fa;
                border: 1px solid #e9ecef;
                border-radius: 4px;
            }
        """)


class LoginStatusCheckWorker(QThread):
    """登录状态检查工作线程"""
    finished = pyqtSignal(list)  # list[PlatformLoginStatus]
    error = pyqtSignal(str)

    def __init__(self, crawler_service: CrawlerService):
        super().__init__()
        self._crawler_service = crawler_service

    def run(self):
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            statuses = loop.run_until_complete(self._crawler_service.get_all_login_status())
            loop.close()
            self.finished.emit(statuses)
        except Exception as e:
            self.error.emit(str(e))


class PlatformLoginCard(QFrame):
    """平台登录状态卡片
    
    显示单个平台的登录状态，包括：
    - 平台名称
    - 登录状态（已登录/未登录/已过期）
    - 用户名（如果已登录）
    - 登录按钮
    - 清除登录按钮
    
    Requirements: 8.3, 8.4
    """
    
    login_requested = pyqtSignal(SourcePlatform)
    clear_requested = pyqtSignal(SourcePlatform)
    
    def __init__(self, status: PlatformLoginStatus, parent=None):
        super().__init__(parent)
        self._status = status
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("loginCard")
        self.setFixedHeight(100)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(16)
        
        # 左侧：平台信息
        info_layout = QVBoxLayout()
        info_layout.setSpacing(4)
        
        # 平台名称
        platform_name = self._get_platform_display_name()
        name_label = QLabel(f"🏪 {platform_name}")
        name_font = QFont()
        name_font.setPointSize(13)
        name_font.setBold(True)
        name_label.setFont(name_font)
        info_layout.addWidget(name_label)
        
        # 登录状态
        status_layout = QHBoxLayout()
        status_layout.setSpacing(8)
        
        self._status_icon = QLabel()
        self._status_text = QLabel()
        self._update_status_display()
        
        status_layout.addWidget(self._status_icon)
        status_layout.addWidget(self._status_text)
        status_layout.addStretch()
        info_layout.addLayout(status_layout)
        
        # 用户名（如果已登录）
        self._username_label = QLabel()
        self._username_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        if self._status.logged_in and self._status.username:
            self._username_label.setText(f"用户: {self._status.username}")
        else:
            self._username_label.hide()
        info_layout.addWidget(self._username_label)
        
        layout.addLayout(info_layout, 1)
        
        # 右侧：操作按钮
        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(8)
        
        # 登录按钮
        self._login_btn = QPushButton("🔑 登录")
        self._login_btn.setObjectName("loginBtn")
        self._login_btn.clicked.connect(lambda: self.login_requested.emit(self._status.platform))
        btn_layout.addWidget(self._login_btn)
        
        # 清除登录按钮
        self._clear_btn = QPushButton("🗑️ 清除")
        self._clear_btn.setObjectName("clearBtn")
        self._clear_btn.clicked.connect(lambda: self.clear_requested.emit(self._status.platform))
        self._clear_btn.setEnabled(self._status.logged_in)
        btn_layout.addWidget(self._clear_btn)
        
        layout.addLayout(btn_layout)
        
        self._apply_styles()
    
    def _get_platform_display_name(self) -> str:
        """获取平台显示名称"""
        names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
        }
        return names.get(self._status.platform, self._status.platform.value)
    
    def _update_status_display(self):
        """更新状态显示"""
        if self._status.logged_in:
            if self._status.expired:
                self._status_icon.setText("⚠️")
                self._status_text.setText("已过期")
                self._status_text.setStyleSheet("color: #f39c12; font-weight: bold;")
            else:
                self._status_icon.setText("✅")
                self._status_text.setText("已登录")
                self._status_text.setStyleSheet("color: #27ae60; font-weight: bold;")
        else:
            self._status_icon.setText("❌")
            self._status_text.setText("未登录")
            self._status_text.setStyleSheet("color: #e74c3c; font-weight: bold;")
    
    def update_status(self, status: PlatformLoginStatus):
        """更新登录状态"""
        self._status = status
        self._update_status_display()
        
        if self._status.logged_in and self._status.username:
            self._username_label.setText(f"用户: {self._status.username}")
            self._username_label.show()
        else:
            self._username_label.hide()
        
        self._clear_btn.setEnabled(self._status.logged_in)
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #loginCard {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #loginBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 16px;
                font-size: 12px;
                min-width: 80px;
            }
            #loginBtn:hover {
                background-color: #2980b9;
            }
            #clearBtn {
                background-color: #ecf0f1;
                color: #7f8c8d;
                border: none;
                border-radius: 4px;
                padding: 6px 16px;
                font-size: 12px;
                min-width: 80px;
            }
            #clearBtn:hover {
                background-color: #dfe6e9;
                color: #e74c3c;
            }
            #clearBtn:disabled {
                background-color: #f5f5f5;
                color: #bdc3c7;
            }
        """)


class PlatformLoginStatusPanel(QFrame):
    """平台登录状态面板
    
    显示所有平台的登录状态，包括：
    - 各平台登录状态卡片
    - 刷新按钮
    - 一键登录所有平台按钮
    
    Requirements: 8.3, 8.4, 8.5
    """
    
    login_requested = pyqtSignal(SourcePlatform)
    
    def __init__(self, crawler_service: CrawlerService, parent=None):
        super().__init__(parent)
        self._crawler_service = crawler_service
        self._login_cards: List[PlatformLoginCard] = []
        self._check_worker: Optional[LoginStatusCheckWorker] = None
        self._login_workers: List[PlatformLoginWorker] = []
        self._setup_ui()
        self._load_login_status()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("loginStatusPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)
        
        # 标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("🔐 平台登录状态")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        # 刷新按钮
        self._refresh_btn = QPushButton("🔄 刷新状态")
        self._refresh_btn.setObjectName("refreshBtn")
        self._refresh_btn.clicked.connect(self._load_login_status)
        header_layout.addWidget(self._refresh_btn)
        
        layout.addLayout(header_layout)
        
        # 说明
        desc_label = QLabel("登录各平台账号后，爬虫可以使用登录状态访问需要登录的页面")
        desc_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        layout.addWidget(desc_label)
        
        # 登录卡片容器
        self._cards_container = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setSpacing(12)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        
        layout.addWidget(self._cards_container)
        layout.addStretch()
        
        self._apply_styles()
    
    def _load_login_status(self):
        """加载登录状态"""
        self._refresh_btn.setEnabled(False)
        self._refresh_btn.setText("检查中...")
        
        self._check_worker = LoginStatusCheckWorker(self._crawler_service)
        self._check_worker.finished.connect(self._on_status_loaded)
        self._check_worker.error.connect(self._on_status_error)
        self._check_worker.start()
    
    def _on_status_loaded(self, statuses: list):
        """登录状态加载完成"""
        self._refresh_btn.setEnabled(True)
        self._refresh_btn.setText("🔄 刷新状态")
        
        # 清除现有卡片
        for card in self._login_cards:
            card.deleteLater()
        self._login_cards.clear()
        
        # 创建新卡片
        for status in statuses:
            card = PlatformLoginCard(status)
            card.login_requested.connect(self._on_login_requested)
            card.clear_requested.connect(self._on_clear_requested)
            self._cards_layout.addWidget(card)
            self._login_cards.append(card)
    
    def _on_status_error(self, error: str):
        """登录状态加载错误"""
        self._refresh_btn.setEnabled(True)
        self._refresh_btn.setText("🔄 刷新状态")
        QMessageBox.warning(self, "警告", f"加载登录状态失败: {error}")
    
    def _on_login_requested(self, platform: SourcePlatform):
        """登录请求"""
        worker = PlatformLoginWorker(self._crawler_service, platform)
        self._login_workers.append(worker)
        
        platform_name = self._get_platform_display_name(platform)
        QMessageBox.information(
            self, "提示",
            f"已打开 {platform_name} 登录页面，请在浏览器中完成登录后关闭窗口"
        )
        
        def cleanup():
            try:
                self._login_workers.remove(worker)
            except ValueError:
                pass
            # 登录完成后刷新状态
            self._load_login_status()
        
        worker.finished.connect(cleanup)
        worker.error.connect(lambda msg: (
            cleanup(),
            QMessageBox.critical(self, "错误", f"打开登录页失败: {msg}")
        ))
        worker.start()
    
    def _on_clear_requested(self, platform: SourcePlatform):
        """清除登录请求"""
        platform_name = self._get_platform_display_name(platform)
        
        reply = QMessageBox.question(
            self, "确认清除",
            f"确定要清除 {platform_name} 的登录状态吗？\n这将删除所有保存的 Cookie 和登录信息。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                success = loop.run_until_complete(
                    self._crawler_service.clear_platform_login(platform)
                )
                loop.close()
                
                if success:
                    QMessageBox.information(self, "成功", f"{platform_name} 登录状态已清除")
                    self._load_login_status()
                else:
                    QMessageBox.warning(self, "警告", f"清除 {platform_name} 登录状态失败")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"清除登录状态失败: {e}")
    
    def _get_platform_display_name(self, platform: SourcePlatform) -> str:
        """获取平台显示名称"""
        names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
        }
        return names.get(platform, platform.value)
    
    def refresh(self):
        """刷新状态"""
        self._load_login_status()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #loginStatusPanel {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #refreshBtn {
                background-color: #ecf0f1;
                color: #2c3e50;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                font-size: 12px;
            }
            #refreshBtn:hover {
                background-color: #dfe6e9;
            }
            #refreshBtn:disabled {
                background-color: #f5f5f5;
                color: #bdc3c7;
            }
        """)


class SettingsView(QWidget):
    """系统设置视图"""
    
    # 同步触发信号
    sync_triggered = pyqtSignal()
    
    def __init__(
        self,
        security_service: SecurityService,
        crawler_service: CrawlerService,
        order_service: Optional[OrderService] = None,
        parent=None
    ):
        super().__init__(parent)
        self._security_service = security_service
        self._crawler_service = crawler_service
        self._order_service = order_service
        
        # 自动同步定时器
        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._on_auto_sync)
        
        # 同步设置
        self._sync_settings = {
            "auto_sync_enabled": False,
            "sync_interval_minutes": 5,
            "sync_pending_only": False,
            "notify_new_orders": True,
        }
        
        self._platform_cards: List[PlatformConfigCard] = []
        self._login_workers: List[PlatformLoginWorker] = []
        self._setup_ui()
        self._load_platform_configs()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题栏
        header_layout = QHBoxLayout()
        
        title_label = QLabel("系统设置")
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)
        
        header_layout.addStretch()
        
        # 保存按钮
        save_btn = QPushButton("💾 保存设置")
        save_btn.setObjectName("saveBtn")
        save_btn.clicked.connect(self._on_save_settings)
        header_layout.addWidget(save_btn)
        
        layout.addLayout(header_layout)
        
        # 使用Tab组织设置
        tab_widget = QTabWidget()
        tab_widget.setObjectName("settingsTabs")
        
        # 平台配置Tab
        platform_tab = self._create_platform_tab()
        tab_widget.addTab(platform_tab, "🏪 来源平台")
        
        # 同步设置Tab
        sync_tab = self._create_sync_tab()
        tab_widget.addTab(sync_tab, "🔄 自动同步")
        
        # 安全设置Tab
        security_tab = self._create_security_tab()
        tab_widget.addTab(security_tab, "🔒 安全设置")
        
        # Chrome 配置Tab
        chrome_tab = self._create_chrome_tab()
        tab_widget.addTab(chrome_tab, "🌐 Chrome 配置")
        
        layout.addWidget(tab_widget)
        self._apply_styles()
    
    def _create_platform_tab(self) -> QWidget:
        """创建平台配置Tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        
        # 说明
        desc_label = QLabel("配置商品来源平台的爬取参数，优先级数字越小越优先")
        desc_label.setStyleSheet("color: #7f8c8d; font-size: 13px;")
        layout.addWidget(desc_label)
        
        # 平台卡片容器
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        self._platforms_container = QWidget()
        self._platforms_layout = QVBoxLayout(self._platforms_container)
        self._platforms_layout.setSpacing(12)
        self._platforms_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        scroll_area.setWidget(self._platforms_container)
        layout.addWidget(scroll_area)
        
        return widget

    def _create_sync_tab(self) -> QWidget:
        """创建同步设置Tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        
        # 同步设置面板
        self._sync_panel = SyncSettingsPanel()
        self._sync_panel.settings_changed.connect(self._on_sync_settings_changed)
        layout.addWidget(self._sync_panel)
        
        # 手动同步按钮
        manual_sync_layout = QHBoxLayout()
        
        manual_sync_btn = QPushButton("🔄 立即同步订单")
        manual_sync_btn.setObjectName("manualSyncBtn")
        manual_sync_btn.clicked.connect(self._on_manual_sync)
        manual_sync_layout.addWidget(manual_sync_btn)
        
        manual_sync_layout.addStretch()
        
        # 同步状态
        self._sync_status_label = QLabel("上次同步: 未同步")
        self._sync_status_label.setStyleSheet("color: #7f8c8d; font-size: 12px;")
        manual_sync_layout.addWidget(self._sync_status_label)
        
        layout.addLayout(manual_sync_layout)
        layout.addStretch()
        
        return widget
    
    def _create_security_tab(self) -> QWidget:
        """创建安全设置Tab"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        
        # 安全设置面板
        self._security_panel = SecuritySettingsPanel(self._security_service)
        self._security_panel.change_password_clicked.connect(self._on_change_password)
        layout.addWidget(self._security_panel)
        
        layout.addStretch()
        
        return widget
    
    def _create_chrome_tab(self) -> QWidget:
        """创建 Chrome 配置Tab
        
        Requirements: 8.1, 8.2, 8.3, 8.4, 8.5
        """
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        
        # 使用滚动区域以支持更多内容
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setSpacing(16)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        
        # Chrome 配置面板
        self._chrome_panel = ChromeConfigPanel(self._crawler_service)
        self._chrome_panel.config_changed.connect(self._on_chrome_config_changed)
        scroll_layout.addWidget(self._chrome_panel)
        
        # 平台登录状态面板
        self._login_status_panel = PlatformLoginStatusPanel(self._crawler_service)
        scroll_layout.addWidget(self._login_status_panel)
        
        scroll_layout.addStretch()
        scroll_area.setWidget(scroll_content)
        layout.addWidget(scroll_area)
        
        return widget
    
    def _on_chrome_config_changed(self, config: dict):
        """Chrome 配置变更"""
        # 配置已在 ChromeConfigPanel 中保存，这里可以做额外处理
        pass
    
    def _load_platform_configs(self):
        """加载平台配置"""
        # 清除现有卡片
        for card in self._platform_cards:
            card.deleteLater()
        self._platform_cards.clear()
        
        try:
            import asyncio
            
            # 获取或创建事件循环
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            configs = loop.run_until_complete(
                self._crawler_service.get_platform_configs()
            )
            
            for config in configs:
                card = PlatformConfigCard(config)
                card.config_changed.connect(self._on_platform_config_changed)
                card.login_requested.connect(self._on_platform_login_requested)
                self._platforms_layout.addWidget(card)
                self._platform_cards.append(card)
            
        except Exception as e:
            QMessageBox.warning(self, "警告", f"加载平台配置失败: {e}")
    
    def _on_platform_config_changed(self, platform: SourcePlatform, config_data: dict):
        """平台配置变更"""
        # 配置变更时不立即保存，等用户点击保存按钮
        pass

    def _on_platform_login_requested(self, platform: SourcePlatform):
        worker = PlatformLoginWorker(self._crawler_service, platform)
        self._login_workers.append(worker)

        QMessageBox.information(self, "提示", "已打开浏览器登录页，请完成登录后关闭浏览器窗口")

        def cleanup():
            try:
                self._login_workers.remove(worker)
            except ValueError:
                pass

        worker.finished.connect(lambda: (cleanup(), QMessageBox.information(self, "完成", "登录窗口已关闭，可开始搜索")))
        worker.error.connect(lambda msg: (cleanup(), QMessageBox.critical(self, "错误", f"打开登录页失败: {msg}")))
        worker.start()
    
    def _on_sync_settings_changed(self, settings: dict):
        """同步设置变更"""
        self._sync_settings = settings
        
        # 更新定时器
        if settings["auto_sync_enabled"]:
            interval_ms = settings["sync_interval_minutes"] * 60 * 1000
            self._sync_timer.start(interval_ms)
        else:
            self._sync_timer.stop()

    def _on_save_settings(self):
        """保存所有设置"""
        try:
            import asyncio
            
            # 获取或创建事件循环
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            # 保存平台配置
            for card in self._platform_cards:
                config_data = card.get_config_data()
                platform = card._config.platform
                
                loop.run_until_complete(
                    self._crawler_service.configure_platform(
                        platform=platform,
                        enabled=config_data["enabled"],
                        priority=config_data["priority"],
                        proxy_url=config_data["proxy_url"],
                        cookies=config_data.get("cookies"),
                        crawl_interval=config_data["crawl_interval"],
                    )
                )
            
            # 应用同步设置
            self._apply_sync_settings()
            
            QMessageBox.information(self, "成功", "设置已保存")
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存设置失败: {e}")
    
    def _apply_sync_settings(self):
        """应用同步设置"""
        settings = self._sync_panel.get_settings()
        self._sync_settings = settings
        
        if settings["auto_sync_enabled"]:
            interval_ms = settings["sync_interval_minutes"] * 60 * 1000
            self._sync_timer.start(interval_ms)
        else:
            self._sync_timer.stop()
    
    def _on_manual_sync(self):
        """手动同步"""
        self._do_sync()
    
    def _on_auto_sync(self):
        """自动同步触发"""
        self._do_sync()
    
    def _do_sync(self):
        """执行同步"""
        if not self._order_service:
            QMessageBox.warning(self, "警告", "订单服务未初始化")
            return
        
        try:
            from datetime import datetime
            
            result = self._order_service.sync_orders()
            
            # 更新状态
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._sync_status_label.setText(f"上次同步: {now}")
            
            # 发送同步完成信号
            self.sync_triggered.emit()
            
            if result.errors:
                QMessageBox.warning(
                    self, "同步完成",
                    f"同步完成，但有 {len(result.errors)} 个错误:\n" + 
                    "\n".join(result.errors[:3])
                )
            elif self._sync_settings.get("notify_new_orders") and result.new_orders > 0:
                QMessageBox.information(
                    self, "同步完成",
                    f"同步完成！新增 {result.new_orders} 个订单"
                )
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"同步失败: {e}")
    
    def _on_change_password(self):
        """修改密码"""
        dialog = ChangePasswordDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            current_pwd, new_pwd = dialog.get_passwords()
            
            try:
                # 验证当前密码
                if not self._security_service.verify_password(current_pwd):
                    QMessageBox.warning(self, "错误", "当前密码不正确")
                    return
                
                # 注意：实际实现中需要添加修改密码的方法
                # 这里简化处理，提示用户
                QMessageBox.information(
                    self, "提示",
                    "密码修改功能需要重新设置主密码。\n"
                    "请删除数据库中的安全配置后重新启动应用。"
                )
                
            except ValueError as e:
                QMessageBox.warning(self, "错误", str(e))

    def start_auto_sync(self):
        """启动自动同步（如果已启用）"""
        if self._sync_settings.get("auto_sync_enabled"):
            interval_ms = self._sync_settings["sync_interval_minutes"] * 60 * 1000
            self._sync_timer.start(interval_ms)
    
    def stop_auto_sync(self):
        """停止自动同步"""
        self._sync_timer.stop()
    
    def is_auto_sync_running(self) -> bool:
        """检查自动同步是否运行中"""
        return self._sync_timer.isActive()
    
    def get_sync_settings(self) -> dict:
        """获取同步设置"""
        return self._sync_settings.copy()
    
    def set_sync_settings(self, settings: dict):
        """设置同步配置"""
        self._sync_settings.update(settings)
        self._sync_panel.set_settings(settings)
        self._apply_sync_settings()
    
    def refresh(self):
        """刷新视图"""
        self._load_platform_configs()
        # 刷新 Chrome 配置和登录状态
        if hasattr(self, '_chrome_panel'):
            self._chrome_panel.refresh()
        if hasattr(self, '_login_status_panel'):
            self._login_status_panel.refresh()
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #saveBtn {
                background-color: #27ae60;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            #saveBtn:hover {
                background-color: #219a52;
            }
            #manualSyncBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 20px;
                font-size: 13px;
            }
            #manualSyncBtn:hover {
                background-color: #2980b9;
            }
            #settingsTabs {
                background-color: transparent;
            }
            #settingsTabs::pane {
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: #f9f9f9;
            }
            #settingsTabs::tab-bar {
                alignment: left;
            }
            QTabBar::tab {
                background-color: #ecf0f1;
                border: 1px solid #ddd;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                padding: 10px 20px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #f9f9f9;
                border-bottom: 1px solid #f9f9f9;
            }
            QTabBar::tab:hover:!selected {
                background-color: #ddd;
            }
        """)
