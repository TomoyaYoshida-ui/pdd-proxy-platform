"""配置管理"""

from pathlib import Path
from dataclasses import dataclass
from typing import Optional


@dataclass
class AppConfig:
    """应用配置"""
    db_path: Path = Path.home() / ".pdd_proxy_platform" / "data.db"
    log_path: Path = Path.home() / ".pdd_proxy_platform" / "logs"
    sync_interval: int = 300  # 自动同步间隔（秒）
    max_retry: int = 3  # 最大重试次数
    lockout_threshold: int = 5  # 密码错误锁定阈值
    lockout_duration: int = 300  # 锁定时长（秒）


def get_config() -> AppConfig:
    """获取应用配置"""
    return AppConfig()
