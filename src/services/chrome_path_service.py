"""Chrome 路径配置服务

提供 Chrome 浏览器路径的获取、设置、自动检测功能。
集成 ChromePathDetector 和数据库存储。
"""

from typing import Optional
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from src.utils.chrome_detector import ChromePathDetector, ChromeDetectionResult
from src.models.config import ChromeConfigModel


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


class ChromePathServiceError(Exception):
    """Chrome 路径服务错误基类"""
    pass


class ChromeNotFoundError(ChromePathServiceError):
    """Chrome 浏览器未找到错误"""
    pass


class ChromePathInvalidError(ChromePathServiceError):
    """Chrome 路径无效错误"""
    pass


class ChromePathService:
    """Chrome 路径配置服务
    
    负责管理 Chrome 浏览器路径的配置，包括：
    - 获取已配置的 Chrome 路径
    - 设置 Chrome 路径（带验证）
    - 自动检测 Chrome 路径
    - 持久化存储配置到数据库
    """
    
    DEFAULT_CONFIG_ID = "default"
    
    def __init__(self, session: Session):
        """
        初始化 Chrome 路径服务
        
        Args:
            session: 数据库会话
        """
        self._session = session
        self._detector = ChromePathDetector()
    
    def get_chrome_path(self) -> Optional[str]:
        """获取已配置的 Chrome 路径
        
        如果数据库中有配置则返回配置的路径，
        否则尝试自动检测并保存。
        
        Returns:
            Chrome 路径，如果未配置且自动检测失败则返回 None
        """
        # 先从数据库获取配置
        config = self._get_config()
        if config and config.chrome_path:
            return config.chrome_path
        
        # 尝试自动检测
        result = self._detector.detect()
        if result.found and result.path:
            # 自动检测成功，保存到数据库
            self._save_config(result.path, result.version)
            return result.path
        
        return None
    
    def set_chrome_path(self, path: str) -> ChromeDetectionResult:
        """设置 Chrome 路径
        
        验证路径有效性后保存到数据库。
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            ChromeDetectionResult: 验证结果
            
        Raises:
            ChromePathInvalidError: 如果路径无效
        """
        if not path:
            return ChromeDetectionResult(
                found=False,
                path=None,
                version=None,
                error="路径不能为空"
            )
        
        # 验证路径
        result = self._detector.validate(path)
        
        if result.found:
            # 验证成功，保存到数据库
            self._save_config(result.path, result.version)
        
        return result
    
    def auto_detect(self) -> ChromeDetectionResult:
        """自动检测 Chrome 路径
        
        遍历常见安装路径，找到有效的 Chrome 后保存到数据库。
        
        Returns:
            ChromeDetectionResult: 检测结果
        """
        result = self._detector.detect()
        
        if result.found and result.path:
            # 检测成功，保存到数据库
            self._save_config(result.path, result.version)
        
        return result
    
    def validate_path(self, path: str) -> ChromeDetectionResult:
        """验证 Chrome 路径
        
        仅验证路径有效性，不保存到数据库。
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            ChromeDetectionResult: 验证结果
        """
        return self._detector.validate(path)
    
    def get_chrome_config(self) -> dict:
        """获取 Chrome 配置信息
        
        Returns:
            包含 chrome_path, chrome_version, updated_at 的字典
        """
        config = self._get_config()
        if config:
            return {
                "chrome_path": config.chrome_path,
                "chrome_version": config.chrome_version,
                "updated_at": config.updated_at,
            }
        return {
            "chrome_path": None,
            "chrome_version": None,
            "updated_at": None,
        }
    
    def clear_config(self) -> None:
        """清除 Chrome 配置"""
        config = self._get_config()
        if config:
            self._session.delete(config)
            self._session.commit()
    
    def _get_config(self) -> Optional[ChromeConfigModel]:
        """从数据库获取配置"""
        return self._session.query(ChromeConfigModel).filter_by(
            id=self.DEFAULT_CONFIG_ID
        ).first()
    
    def _save_config(self, path: str, version: Optional[str]) -> ChromeConfigModel:
        """保存配置到数据库
        
        Args:
            path: Chrome 路径
            version: Chrome 版本
            
        Returns:
            保存的配置模型
        """
        config = self._get_config()
        
        if config:
            # 更新现有配置
            config.chrome_path = path
            config.chrome_version = version
            config.updated_at = utc_now()
        else:
            # 创建新配置
            config = ChromeConfigModel(
                id=self.DEFAULT_CONFIG_ID,
                chrome_path=path,
                chrome_version=version,
                updated_at=utc_now(),
            )
            self._session.add(config)
        
        self._session.commit()
        return config
