"""安全服务 - 加密和访问控制"""

import os
import base64
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional
from dataclasses import dataclass

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlalchemy.orm import Session

from src.models.config import SecurityConfigModel


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


@dataclass
class SecurityConfig:
    """安全配置数据类"""
    master_password_hash: str
    salt: str
    lockout_threshold: int
    lockout_duration: int
    failed_attempts: int
    locked_until: Optional[datetime]


class SecurityService:
    """安全服务 - 处理加密和密码验证"""
    
    DEFAULT_LOCKOUT_THRESHOLD = 5
    DEFAULT_LOCKOUT_DURATION = 300  # 秒
    
    def __init__(self, session: Session, encryption_key: Optional[bytes] = None):
        """
        初始化安全服务
        
        Args:
            session: 数据库会话
            encryption_key: 加密密钥，如果不提供则从主密码派生
        """
        self._session = session
        self._encryption_key = encryption_key
        self._fernet: Optional[Fernet] = None
        
        if encryption_key:
            self._fernet = Fernet(encryption_key)
    
    def _derive_key_from_password(self, password: str, salt: bytes) -> bytes:
        """从密码派生加密密钥"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=480000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def _hash_password(self, password: str, salt: bytes) -> str:
        """哈希密码"""
        return hashlib.pbkdf2_hmac(
            'sha256',
            password.encode(),
            salt,
            iterations=480000
        ).hex()
    
    def _get_security_config(self) -> Optional[SecurityConfigModel]:
        """获取安全配置"""
        return self._session.query(SecurityConfigModel).first()
    
    def encrypt(self, data: str) -> str:
        """
        加密数据
        
        Args:
            data: 要加密的明文字符串
            
        Returns:
            加密后的base64编码字符串
            
        Raises:
            ValueError: 如果加密密钥未设置
        """
        if self._fernet is None:
            raise ValueError("Encryption key not set. Please set master password first.")
        
        encrypted = self._fernet.encrypt(data.encode())
        return base64.urlsafe_b64encode(encrypted).decode()
    
    def decrypt(self, encrypted_data: str) -> str:
        """
        解密数据
        
        Args:
            encrypted_data: 加密的base64编码字符串
            
        Returns:
            解密后的明文字符串
            
        Raises:
            ValueError: 如果加密密钥未设置或解密失败
        """
        if self._fernet is None:
            raise ValueError("Encryption key not set. Please set master password first.")
        
        try:
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_data.encode())
            decrypted = self._fernet.decrypt(encrypted_bytes)
            return decrypted.decode()
        except Exception as e:
            raise ValueError(f"Decryption failed: {e}")
    
    def is_first_launch(self) -> bool:
        """检查是否首次启动（没有设置主密码）"""
        config = self._get_security_config()
        return config is None
    
    def set_master_password(self, password: str) -> None:
        """
        设置主密码
        
        Args:
            password: 主密码
            
        Raises:
            ValueError: 如果密码已设置
        """
        if not self.is_first_launch():
            raise ValueError("Master password already set. Use change_password instead.")
        
        # 生成随机盐
        salt = os.urandom(32)
        salt_str = base64.urlsafe_b64encode(salt).decode()
        
        # 哈希密码
        password_hash = self._hash_password(password, salt)
        
        # 保存配置
        config = SecurityConfigModel(
            master_password_hash=password_hash,
            salt=salt_str,
            lockout_threshold=self.DEFAULT_LOCKOUT_THRESHOLD,
            lockout_duration=self.DEFAULT_LOCKOUT_DURATION,
            failed_attempts=0,
            locked_until=None
        )
        self._session.add(config)
        self._session.commit()
        
        # 派生加密密钥
        self._encryption_key = self._derive_key_from_password(password, salt)
        self._fernet = Fernet(self._encryption_key)
    
    def verify_password(self, password: str) -> bool:
        """
        验证密码
        
        Args:
            password: 要验证的密码
            
        Returns:
            密码是否正确
            
        Raises:
            ValueError: 如果账户被锁定
        """
        config = self._get_security_config()
        if config is None:
            raise ValueError("Master password not set.")
        
        # 检查是否被锁定
        if self.is_locked():
            remaining = self.get_lockout_remaining_time()
            raise ValueError(f"Account locked. Please wait {remaining} seconds.")
        
        # 获取盐
        salt = base64.urlsafe_b64decode(config.salt.encode())
        
        # 验证密码
        password_hash = self._hash_password(password, salt)
        
        if password_hash == config.master_password_hash:
            # 密码正确，重置失败次数
            config.failed_attempts = 0
            config.locked_until = None
            self._session.commit()
            
            # 派生加密密钥
            self._encryption_key = self._derive_key_from_password(password, salt)
            self._fernet = Fernet(self._encryption_key)
            return True
        else:
            # 密码错误，增加失败次数
            config.failed_attempts += 1
            
            # 检查是否需要锁定
            if config.failed_attempts >= config.lockout_threshold:
                config.locked_until = utc_now() + timedelta(seconds=config.lockout_duration)
            
            self._session.commit()
            return False
    
    def is_locked(self) -> bool:
        """检查账户是否被锁定"""
        config = self._get_security_config()
        if config is None:
            return False
        
        if config.locked_until is None:
            return False
        
        # 确保时区一致性比较
        locked_until = config.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        
        return utc_now() < locked_until
    
    def get_lockout_remaining_time(self) -> int:
        """获取锁定剩余时间（秒）"""
        config = self._get_security_config()
        if config is None or config.locked_until is None:
            return 0
        
        locked_until = config.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        
        remaining = (locked_until - utc_now()).total_seconds()
        return max(0, int(remaining))
    
    def reset_failed_attempts(self) -> None:
        """重置失败次数（管理员功能）"""
        config = self._get_security_config()
        if config:
            config.failed_attempts = 0
            config.locked_until = None
            self._session.commit()
    
    def get_failed_attempts(self) -> int:
        """获取当前失败次数"""
        config = self._get_security_config()
        if config is None:
            return 0
        return config.failed_attempts
    
    def get_lockout_threshold(self) -> int:
        """获取锁定阈值"""
        config = self._get_security_config()
        if config is None:
            return self.DEFAULT_LOCKOUT_THRESHOLD
        return config.lockout_threshold
