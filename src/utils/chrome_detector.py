"""Chrome 浏览器路径检测器"""

from dataclasses import dataclass
from typing import Optional
from pathlib import Path
import os
import subprocess
import re


@dataclass
class ChromeDetectionResult:
    """Chrome 检测结果"""
    found: bool
    path: Optional[str]
    version: Optional[str]
    error: Optional[str]


class ChromePathDetector:
    """Chrome 浏览器路径检测器
    
    负责检测和验证本地 Chrome 浏览器路径。
    支持 Windows 系统上常见的 Chrome 安装路径检测。
    """
    
    # Windows 常见 Chrome 安装路径
    WINDOWS_PATHS = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
    ]
    
    def detect(self) -> ChromeDetectionResult:
        """自动检测 Chrome 路径
        
        遍历 Windows 常见安装路径，返回第一个有效的 Chrome 路径。
        
        Returns:
            ChromeDetectionResult: 检测结果，包含是否找到、路径、版本和错误信息
        """
        for path_template in self.WINDOWS_PATHS:
            # 展开环境变量
            expanded_path = os.path.expandvars(path_template)
            result = self.validate(expanded_path)
            if result.found:
                return result
        
        return ChromeDetectionResult(
            found=False,
            path=None,
            version=None,
            error="未在常见路径中找到 Chrome 浏览器，请手动配置路径"
        )
    
    def validate(self, path: str) -> ChromeDetectionResult:
        """验证指定路径是否为有效的 Chrome 可执行文件
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            ChromeDetectionResult: 验证结果
        """
        if not path:
            return ChromeDetectionResult(
                found=False,
                path=None,
                version=None,
                error="路径不能为空"
            )
        
        # 展开环境变量
        expanded_path = os.path.expandvars(path)
        
        # 检查文件是否存在
        if not os.path.isfile(expanded_path):
            return ChromeDetectionResult(
                found=False,
                path=expanded_path,
                version=None,
                error=f"文件不存在: {expanded_path}"
            )
        
        # 检查文件名是否为 chrome.exe
        file_name = os.path.basename(expanded_path).lower()
        if file_name != "chrome.exe":
            return ChromeDetectionResult(
                found=False,
                path=expanded_path,
                version=None,
                error=f"文件名不是 chrome.exe: {file_name}"
            )
        
        # 尝试获取版本号来验证是否为有效的 Chrome
        version = self.get_version(expanded_path)
        if version is None:
            return ChromeDetectionResult(
                found=False,
                path=expanded_path,
                version=None,
                error="无法获取 Chrome 版本，可能不是有效的 Chrome 可执行文件"
            )
        
        return ChromeDetectionResult(
            found=True,
            path=expanded_path,
            version=version,
            error=None
        )
    
    def get_version(self, path: str) -> Optional[str]:
        """获取 Chrome 版本号
        
        尝试多种方式获取版本信息：
        1. 从文件版本信息获取（Windows）
        2. 从同目录下的版本号文件夹获取
        3. 执行 chrome.exe --version 命令
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            版本号字符串，如 "120.0.6099.130"，获取失败返回 None
        """
        if not path:
            return None
        
        expanded_path = os.path.expandvars(path)
        
        if not os.path.isfile(expanded_path):
            return None
        
        # 方法1：从同目录下的版本号文件夹获取
        # Chrome 安装目录通常有类似 "120.0.6099.130" 的子文件夹
        chrome_dir = os.path.dirname(expanded_path)
        try:
            for item in os.listdir(chrome_dir):
                item_path = os.path.join(chrome_dir, item)
                if os.path.isdir(item_path):
                    # 检查是否是版本号格式的文件夹
                    version_match = re.match(r'^(\d+\.\d+\.\d+\.\d+)$', item)
                    if version_match:
                        return version_match.group(1)
        except (OSError, IOError):
            pass
        
        # 方法2：尝试从 Windows 文件版本信息获取
        if os.name == 'nt':
            try:
                import ctypes
                from ctypes import wintypes
                
                # 获取文件版本信息大小
                size = ctypes.windll.version.GetFileVersionInfoSizeW(expanded_path, None)
                if size > 0:
                    data = ctypes.create_string_buffer(size)
                    if ctypes.windll.version.GetFileVersionInfoW(expanded_path, 0, size, data):
                        # 获取固定版本信息
                        buf = ctypes.c_void_p()
                        length = wintypes.UINT()
                        if ctypes.windll.version.VerQueryValueW(
                            data, r"\StringFileInfo\040904B0\ProductVersion",
                            ctypes.byref(buf), ctypes.byref(length)
                        ):
                            version = ctypes.wstring_at(buf, length.value - 1)
                            if re.match(r'^\d+\.\d+\.\d+\.\d+$', version):
                                return version
            except Exception:
                pass
        
        # 方法3：执行 chrome --version 命令（作为后备）
        try:
            result = subprocess.run(
                [expanded_path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            
            if result.returncode == 0 and result.stdout:
                output = result.stdout.strip()
                version_match = re.search(r'(\d+\.\d+\.\d+\.\d+)', output)
                if version_match:
                    return version_match.group(1)
        except (subprocess.TimeoutExpired, subprocess.SubprocessError, OSError):
            pass
        
        # 如果所有方法都失败，但文件存在且是 chrome.exe，返回 "unknown"
        # 这样至少可以使用这个 Chrome
        return "unknown"
