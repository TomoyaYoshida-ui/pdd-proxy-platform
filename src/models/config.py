"""配置数据模型"""

from sqlalchemy import Column, String, DateTime, Integer, Boolean, Text
from datetime import datetime, timezone

from .database import Base


def utc_now():
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class PlatformConfigModel(Base):
    """平台配置模型"""
    __tablename__ = "platform_configs"
    
    platform = Column(String, primary_key=True)
    enabled = Column(Boolean, default=True)
    priority = Column(Integer, default=0)
    proxy_url = Column(String)
    cookies_encrypted = Column(Text)
    crawl_interval = Column(Integer, default=1000)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    
    def __repr__(self):
        return f"<PlatformConfig(platform={self.platform}, enabled={self.enabled})>"


class SecurityConfigModel(Base):
    """安全配置模型"""
    __tablename__ = "security_config"
    
    id = Column(Integer, primary_key=True)
    master_password_hash = Column(String, nullable=False)
    salt = Column(String, nullable=False)
    lockout_threshold = Column(Integer, default=5)
    lockout_duration = Column(Integer, default=300)
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime)
    
    def __repr__(self):
        return f"<SecurityConfig(id={self.id}, failed_attempts={self.failed_attempts})>"


class ChromeConfigModel(Base):
    """Chrome 配置数据模型
    
    存储 Chrome 浏览器路径配置，支持持久化和自动检测。
    """
    __tablename__ = "chrome_config"
    
    id = Column(String, primary_key=True, default="default")
    chrome_path = Column(String, nullable=True)
    chrome_version = Column(String, nullable=True)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    
    def __repr__(self):
        return f"<ChromeConfig(id={self.id}, chrome_path={self.chrome_path}, version={self.chrome_version})>"
