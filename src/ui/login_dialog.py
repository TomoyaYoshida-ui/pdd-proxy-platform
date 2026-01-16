"""登录对话框 - 首次启动设置主密码，后续启动验证密码"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
    QLineEdit, QPushButton, QMessageBox, QFrame
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

from src.services.security_service import SecurityService
from sqlalchemy.orm import Session


class LoginDialog(QDialog):
    """登录对话框"""
    
    def __init__(self, session: Session, parent=None):
        super().__init__(parent)
        self._session = session
        self._security_service = SecurityService(session)
        self._lockout_timer: QTimer = None
        
        self._setup_ui()
        self._update_ui_state()
    
    def _setup_ui(self):
        """设置UI"""
        self.setWindowTitle("拼多多代买管理平台")
        self.setFixedSize(400, 300)
        self.setWindowFlags(
            Qt.WindowType.Dialog | 
            Qt.WindowType.WindowTitleHint |
            Qt.WindowType.CustomizeWindowHint
        )
        
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(40, 40, 40, 40)
        
        # 标题
        self._title_label = QLabel()
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        layout.addWidget(self._title_label)
        
        # 提示信息
        self._info_label = QLabel()
        self._info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._info_label.setWordWrap(True)
        layout.addWidget(self._info_label)

        # 密码输入区域
        password_frame = QFrame()
        password_layout = QVBoxLayout(password_frame)
        password_layout.setSpacing(10)
        
        # 密码输入框
        self._password_input = QLineEdit()
        self._password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._password_input.setPlaceholderText("请输入密码")
        self._password_input.returnPressed.connect(self._on_submit)
        password_layout.addWidget(self._password_input)
        
        # 确认密码输入框（仅首次启动显示）
        self._confirm_password_input = QLineEdit()
        self._confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._confirm_password_input.setPlaceholderText("请确认密码")
        self._confirm_password_input.returnPressed.connect(self._on_submit)
        password_layout.addWidget(self._confirm_password_input)
        
        layout.addWidget(password_frame)
        
        # 锁定状态标签
        self._lockout_label = QLabel()
        self._lockout_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lockout_label.setStyleSheet("color: red;")
        self._lockout_label.hide()
        layout.addWidget(self._lockout_label)
        
        # 按钮区域
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        self._submit_button = QPushButton()
        self._submit_button.setMinimumWidth(100)
        self._submit_button.clicked.connect(self._on_submit)
        button_layout.addWidget(self._submit_button)
        
        self._cancel_button = QPushButton("退出")
        self._cancel_button.setMinimumWidth(100)
        self._cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self._cancel_button)
        
        button_layout.addStretch()
        layout.addLayout(button_layout)
        
        layout.addStretch()
    
    def _update_ui_state(self):
        """根据状态更新UI"""
        is_first_launch = self._security_service.is_first_launch()
        is_locked = self._security_service.is_locked()
        
        if is_first_launch:
            self._title_label.setText("设置主密码")
            self._info_label.setText("首次使用，请设置主密码以保护您的数据安全")
            self._confirm_password_input.show()
            self._submit_button.setText("设置密码")
            self._password_input.setPlaceholderText("请输入主密码")
        else:
            self._title_label.setText("验证密码")
            self._info_label.setText("请输入主密码以访问系统")
            self._confirm_password_input.hide()
            self._submit_button.setText("登录")
            self._password_input.setPlaceholderText("请输入主密码")
        
        if is_locked:
            self._show_lockout_state()
        else:
            self._hide_lockout_state()

    def _show_lockout_state(self):
        """显示锁定状态"""
        self._password_input.setEnabled(False)
        self._confirm_password_input.setEnabled(False)
        self._submit_button.setEnabled(False)
        self._lockout_label.show()
        
        # 启动定时器更新剩余时间
        if self._lockout_timer is None:
            self._lockout_timer = QTimer(self)
            self._lockout_timer.timeout.connect(self._update_lockout_time)
        
        self._lockout_timer.start(1000)  # 每秒更新
        self._update_lockout_time()
    
    def _hide_lockout_state(self):
        """隐藏锁定状态"""
        self._password_input.setEnabled(True)
        self._confirm_password_input.setEnabled(True)
        self._submit_button.setEnabled(True)
        self._lockout_label.hide()
        
        if self._lockout_timer:
            self._lockout_timer.stop()
    
    def _update_lockout_time(self):
        """更新锁定剩余时间显示"""
        remaining = self._security_service.get_lockout_remaining_time()
        
        if remaining <= 0:
            self._hide_lockout_state()
            self._update_ui_state()
        else:
            minutes = remaining // 60
            seconds = remaining % 60
            if minutes > 0:
                self._lockout_label.setText(f"账户已锁定，请等待 {minutes}分{seconds}秒 后重试")
            else:
                self._lockout_label.setText(f"账户已锁定，请等待 {seconds}秒 后重试")
    
    def _on_submit(self):
        """提交按钮点击处理"""
        if self._security_service.is_first_launch():
            self._handle_set_password()
        else:
            self._handle_verify_password()
    
    def _handle_set_password(self):
        """处理设置密码"""
        password = self._password_input.text()
        confirm_password = self._confirm_password_input.text()
        
        # 验证密码
        if not password:
            QMessageBox.warning(self, "错误", "请输入密码")
            return
        
        if len(password) < 6:
            QMessageBox.warning(self, "错误", "密码长度至少6位")
            return
        
        if password != confirm_password:
            QMessageBox.warning(self, "错误", "两次输入的密码不一致")
            return
        
        try:
            self._security_service.set_master_password(password)
            QMessageBox.information(self, "成功", "主密码设置成功！")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"设置密码失败: {e}")

    def _handle_verify_password(self):
        """处理验证密码"""
        password = self._password_input.text()
        
        if not password:
            QMessageBox.warning(self, "错误", "请输入密码")
            return
        
        try:
            if self._security_service.verify_password(password):
                self.accept()
            else:
                # 显示剩余尝试次数
                failed = self._security_service.get_failed_attempts()
                threshold = self._security_service.get_lockout_threshold()
                remaining_attempts = threshold - failed
                
                if remaining_attempts > 0:
                    QMessageBox.warning(
                        self, "错误", 
                        f"密码错误，还剩 {remaining_attempts} 次尝试机会"
                    )
                
                self._password_input.clear()
                self._update_ui_state()
        except ValueError as e:
            # 账户被锁定
            self._update_ui_state()
            QMessageBox.warning(self, "账户锁定", str(e))
    
    def get_security_service(self) -> SecurityService:
        """获取安全服务实例（登录成功后使用）"""
        return self._security_service
    
    def closeEvent(self, event):
        """关闭事件处理"""
        if self._lockout_timer:
            self._lockout_timer.stop()
        super().closeEvent(event)
