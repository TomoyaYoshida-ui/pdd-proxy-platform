"""平台配置目录管理器"""

from dataclasses import dataclass
from typing import Optional
from pathlib import Path
import os
import shutil

from src.crawlers.base_crawler import SourcePlatform


@dataclass
class ProfileInfo:
    """配置文件信息"""
    platform: SourcePlatform
    path: str
    exists: bool
    size_mb: float


class ProfileDirectoryManager:
    """用户数据目录管理器
    
    负责管理各平台的浏览器配置文件目录。
    每个平台使用独立的配置目录，确保登录状态和 Cookie 互不干扰。
    """
    
    # 默认基础目录名
    DEFAULT_BASE_DIR_NAME = "PddProxyPlatform"
    DEFAULT_PROFILES_SUBDIR = "browser_profiles"
    
    def __init__(self, base_dir: Optional[str] = None):
        """初始化管理器
        
        Args:
            base_dir: 基础目录，默认为 %APPDATA%/PddProxyPlatform/browser_profiles
        """
        if base_dir:
            self._base_dir = Path(base_dir)
        else:
            # 使用 %APPDATA%/PddProxyPlatform/browser_profiles
            appdata = os.environ.get("APPDATA")
            if appdata:
                self._base_dir = Path(appdata) / self.DEFAULT_BASE_DIR_NAME / self.DEFAULT_PROFILES_SUBDIR
            else:
                # 回退到用户主目录
                self._base_dir = Path.home() / f".{self.DEFAULT_BASE_DIR_NAME}" / self.DEFAULT_PROFILES_SUBDIR
    
    @property
    def base_dir(self) -> str:
        """获取基础目录路径"""
        return str(self._base_dir)
    
    def _get_platform_dir_name(self, platform: SourcePlatform) -> str:
        """获取平台对应的目录名
        
        Args:
            platform: 来源平台
            
        Returns:
            平台目录名，包含平台标识符
        """
        return f"profile_{platform.value}"
    
    def get_profile_dir(self, platform: SourcePlatform) -> str:
        """获取指定平台的配置文件目录路径
        
        Args:
            platform: 来源平台
            
        Returns:
            配置文件目录的完整路径
        """
        dir_name = self._get_platform_dir_name(platform)
        return str(self._base_dir / dir_name)
    
    def ensure_profile_dir(self, platform: SourcePlatform) -> str:
        """确保配置文件目录存在
        
        如果目录不存在则创建它。
        
        Args:
            platform: 来源平台
            
        Returns:
            配置文件目录的完整路径
        """
        profile_dir = self.get_profile_dir(platform)
        os.makedirs(profile_dir, exist_ok=True)
        return profile_dir
    
    def clear_profile(self, platform: SourcePlatform) -> bool:
        """清除指定平台的配置文件
        
        删除整个配置目录及其内容。
        
        Args:
            platform: 来源平台
            
        Returns:
            是否成功清除（目录不存在也返回 True）
        """
        profile_dir = self.get_profile_dir(platform)
        try:
            if os.path.exists(profile_dir):
                shutil.rmtree(profile_dir)
            return True
        except (OSError, shutil.Error):
            return False
    
    def get_profile_info(self, platform: SourcePlatform) -> ProfileInfo:
        """获取指定平台的配置文件信息
        
        Args:
            platform: 来源平台
            
        Returns:
            配置文件信息，包含路径、是否存在、大小等
        """
        profile_dir = self.get_profile_dir(platform)
        exists = os.path.exists(profile_dir)
        size_mb = 0.0
        
        if exists:
            size_mb = self._calculate_dir_size_mb(profile_dir)
        
        return ProfileInfo(
            platform=platform,
            path=profile_dir,
            exists=exists,
            size_mb=size_mb
        )
    
    def list_profiles(self) -> dict[SourcePlatform, ProfileInfo]:
        """列出所有平台的配置文件信息
        
        Returns:
            平台到配置文件信息的映射
        """
        result = {}
        for platform in SourcePlatform:
            result[platform] = self.get_profile_info(platform)
        return result
    
    def _calculate_dir_size_mb(self, dir_path: str) -> float:
        """计算目录大小（MB）
        
        Args:
            dir_path: 目录路径
            
        Returns:
            目录大小（MB），计算失败返回 0.0
        """
        total_size = 0
        try:
            for dirpath, dirnames, filenames in os.walk(dir_path):
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    try:
                        total_size += os.path.getsize(filepath)
                    except (OSError, IOError):
                        pass
        except (OSError, IOError):
            return 0.0
        
        return total_size / (1024 * 1024)  # Convert to MB
