# Design Document

## Overview

本设计文档描述了使用本地 Google Chrome 浏览器进行有头爬虫的实现方案。核心改动是将 Playwright 的内置 Chromium 替换为用户本地安装的 Chrome 浏览器，并优化用户数据目录管理、登录状态保持等功能。

### 设计目标

1. **利用本地 Chrome**: 使用用户已安装的 Chrome 浏览器，可以利用已有的浏览器指纹和配置
2. **登录状态持久化**: 通过独立的用户数据目录保存各平台的登录状态
3. **有头模式优先**: 默认使用有头模式，方便用户观察爬取过程和处理验证码
4. **向后兼容**: 保持现有 API 接口不变，仅修改底层实现

## Architecture

```mermaid
graph TB
    subgraph UI Layer
        SV[Settings View]
        SEV[Search View]
    end
    
    subgraph Service Layer
        CS[Crawler Service]
        CPS[Chrome Path Service]
    end
    
    subgraph Crawler Layer
        BC[Base Crawler]
        TC[Taobao Crawler]
        AC[Alibaba Crawler]
        JC[JD Crawler]
    end
    
    subgraph Browser Layer
        CPD[Chrome Path Detector]
        BM[Browser Manager]
        PDM[Profile Directory Manager]
    end
    
    subgraph External
        Chrome[Local Chrome Browser]
    end
    
    SV --> CPS
    SV --> CS
    SEV --> CS
    CS --> BC
    BC --> TC
    BC --> AC
    BC --> JC
    BC --> BM
    BM --> CPD
    BM --> PDM
    BM --> Chrome
    CPS --> CPD
```

### 组件职责

| 组件 | 职责 |
|------|------|
| Chrome Path Detector | 检测和验证本地 Chrome 浏览器路径 |
| Browser Manager | 管理浏览器实例的创建、配置和生命周期 |
| Profile Directory Manager | 管理各平台的用户数据目录 |
| Chrome Path Service | 提供 Chrome 路径配置的服务接口 |
| Base Crawler | 基础爬虫类，使用本地 Chrome 进行页面操作 |

## Components and Interfaces

### Chrome Path Detector

```python
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

@dataclass
class ChromeDetectionResult:
    """Chrome 检测结果"""
    found: bool
    path: Optional[str]
    version: Optional[str]
    error: Optional[str]

class ChromePathDetector:
    """Chrome 浏览器路径检测器"""
    
    # Windows 常见 Chrome 安装路径
    WINDOWS_PATHS = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
        r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
    ]
    
    def detect(self) -> ChromeDetectionResult:
        """自动检测 Chrome 路径"""
        pass
    
    def validate(self, path: str) -> ChromeDetectionResult:
        """验证指定路径是否为有效的 Chrome 可执行文件"""
        pass
    
    def get_version(self, path: str) -> Optional[str]:
        """获取 Chrome 版本号"""
        pass
```

### Profile Directory Manager

```python
from enum import Enum
from pathlib import Path

class ProfileDirectoryManager:
    """用户数据目录管理器"""
    
    def __init__(self, base_dir: Optional[str] = None):
        """
        初始化管理器
        
        Args:
            base_dir: 基础目录，默认为 %APPDATA%/PddProxyPlatform/browser_profiles
        """
        pass
    
    def get_profile_dir(self, platform: SourcePlatform) -> str:
        """获取指定平台的配置文件目录"""
        pass
    
    def ensure_profile_dir(self, platform: SourcePlatform) -> str:
        """确保配置文件目录存在"""
        pass
    
    def clear_profile(self, platform: SourcePlatform) -> bool:
        """清除指定平台的配置文件"""
        pass
    
    def list_profiles(self) -> dict[SourcePlatform, dict]:
        """列出所有平台的配置文件信息"""
        pass
```

### Browser Manager

```python
from dataclasses import dataclass
from typing import Optional
from playwright.async_api import Browser, BrowserContext, Page

@dataclass
class BrowserConfig:
    """浏览器配置"""
    chrome_path: str
    user_data_dir: str
    headless: bool = False
    viewport_width: int = 1920
    viewport_height: int = 1080
    locale: str = "zh-CN"
    timezone: str = "Asia/Shanghai"
    proxy: Optional[ProxyConfig] = None

class BrowserManager:
    """浏览器管理器"""
    
    def __init__(self, config: BrowserConfig):
        self._config = config
        self._playwright = None
        self._context = None
        self._page = None
    
    async def launch(self) -> Page:
        """启动浏览器并返回页面对象"""
        pass
    
    async def close(self) -> None:
        """关闭浏览器"""
        pass
    
    async def navigate(self, url: str) -> None:
        """导航到指定 URL"""
        pass
    
    async def wait_for_selector(self, selector: str, timeout: int = 30000) -> None:
        """等待元素出现"""
        pass
    
    async def get_cookies(self) -> list[dict]:
        """获取当前 Cookies"""
        pass
    
    async def is_page_closed(self) -> bool:
        """检查页面是否已关闭"""
        pass
```

### Chrome Path Service

```python
from typing import Optional

class ChromePathService:
    """Chrome 路径配置服务"""
    
    def __init__(self, session: Session):
        self._session = session
        self._detector = ChromePathDetector()
    
    async def get_chrome_path(self) -> Optional[str]:
        """获取已配置的 Chrome 路径，如果未配置则尝试自动检测"""
        pass
    
    async def set_chrome_path(self, path: str) -> ChromeDetectionResult:
        """设置 Chrome 路径"""
        pass
    
    async def auto_detect(self) -> ChromeDetectionResult:
        """自动检测 Chrome 路径"""
        pass
    
    async def validate_path(self, path: str) -> ChromeDetectionResult:
        """验证 Chrome 路径"""
        pass
```

### Updated Base Crawler

```python
class BaseCrawler(ABC):
    """基础爬虫抽象类 - 使用本地 Chrome"""
    
    def __init__(self, config: Optional[CrawlerConfig] = None):
        self.config = config or CrawlerConfig()
        self._browser_manager: Optional[BrowserManager] = None
        self._page = None
    
    async def initialize(self) -> None:
        """初始化浏览器 - 使用本地 Chrome"""
        # 获取 Chrome 路径
        chrome_path = await self._get_chrome_path()
        
        # 获取平台对应的用户数据目录
        profile_dir = self._get_profile_dir()
        
        # 创建浏览器配置
        browser_config = BrowserConfig(
            chrome_path=chrome_path,
            user_data_dir=profile_dir,
            headless=self.config.headless,
            proxy=self.config.proxy,
        )
        
        # 启动浏览器
        self._browser_manager = BrowserManager(browser_config)
        self._page = await self._browser_manager.launch()
        
        # 应用反检测脚本
        await self._apply_anti_detection()
    
    async def _get_chrome_path(self) -> str:
        """获取 Chrome 路径"""
        pass
    
    def _get_profile_dir(self) -> str:
        """获取当前平台的用户数据目录"""
        pass
    
    async def _apply_anti_detection(self) -> None:
        """应用反检测配置"""
        pass
```

### Updated Crawler Service

```python
class CrawlerService:
    """爬虫服务 - 支持本地 Chrome"""
    
    def __init__(
        self,
        session: Session,
        security_service: Optional[SecurityService] = None,
        chrome_path_service: Optional[ChromePathService] = None,
    ):
        self._session = session
        self._security_service = security_service
        self._chrome_path_service = chrome_path_service or ChromePathService(session)
        self._profile_manager = ProfileDirectoryManager()
    
    async def open_platform_login(self, platform: SourcePlatform) -> None:
        """打开平台登录页面"""
        pass
    
    async def check_login_status(self, platform: SourcePlatform) -> bool:
        """检查平台登录状态"""
        pass
    
    async def get_chrome_config(self) -> dict:
        """获取 Chrome 配置信息"""
        pass
    
    async def set_chrome_path(self, path: str) -> ChromeDetectionResult:
        """设置 Chrome 路径"""
        pass
```

## Data Models

### Chrome Configuration Model

```python
from sqlalchemy import Column, String, DateTime
from src.models.database import Base

class ChromeConfigModel(Base):
    """Chrome 配置数据模型"""
    __tablename__ = "chrome_config"
    
    id = Column(String, primary_key=True, default="default")
    chrome_path = Column(String, nullable=True)
    chrome_version = Column(String, nullable=True)
    updated_at = Column(DateTime, nullable=False)
```

### Platform Login Status

```python
@dataclass
class PlatformLoginStatus:
    """平台登录状态"""
    platform: SourcePlatform
    logged_in: bool
    username: Optional[str]
    last_login_at: Optional[datetime]
    profile_dir: str
    profile_size_mb: float
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Chrome 路径验证一致性

*For any* 文件路径字符串，Chrome 路径验证器应该返回一致的结果：如果路径指向有效的 Chrome 可执行文件则返回成功，否则返回包含错误信息的失败结果。

**Validates: Requirements 1.3, 1.4**

### Property 2: Chrome 配置持久化 Round-Trip

*For any* 有效的 Chrome 路径配置，保存配置后再读取应该得到相同的路径值。

**Validates: Requirements 1.5, 8.5**

### Property 3: 平台配置目录唯一性

*For any* 两个不同的来源平台，它们的配置目录路径应该不同，且每个目录路径应该包含对应平台的标识符。

**Validates: Requirements 3.1**

### Property 4: 配置目录位置正确性

*For any* 来源平台，其配置目录应该位于用户应用数据目录（%APPDATA%）下的 PddProxyPlatform/browser_profiles 子目录中。

**Validates: Requirements 3.5**

### Property 5: 商品数据完整性

*For any* 有效的 SourceProduct 对象，它应该包含所有必需字段（id、platform、product_url、title、price、shop_name、image_url），且这些字段不为空。

**Validates: Requirements 5.4, 6.2**

## Error Handling

### Chrome 路径错误

| 错误类型 | 错误码 | 描述 | 处理方式 |
|---------|--------|------|---------|
| ChromeNotFoundError | CHROME_NOT_FOUND | Chrome 浏览器未找到 | 提示用户手动配置路径 |
| ChromePathInvalidError | CHROME_PATH_INVALID | 指定路径不是有效的 Chrome | 提示用户重新选择 |
| ChromeVersionError | CHROME_VERSION_ERROR | Chrome 版本不兼容 | 提示用户更新 Chrome |

### 浏览器启动错误

| 错误类型 | 错误码 | 描述 | 处理方式 |
|---------|--------|------|---------|
| BrowserLaunchError | BROWSER_LAUNCH_FAILED | 浏览器启动失败 | 显示具体错误信息 |
| ProfileCorruptedError | PROFILE_CORRUPTED | 用户配置文件损坏 | 提示清除配置文件 |
| PortInUseError | PORT_IN_USE | 调试端口被占用 | 自动选择其他端口 |

### 爬取错误

| 错误类型 | 错误码 | 描述 | 处理方式 |
|---------|--------|------|---------|
| AntiCrawlDetectedError | ANTI_CRAWL_DETECTED | 触发反爬检测 | 等待用户手动验证 |
| LoginRequiredError | LOGIN_REQUIRED | 需要登录 | 提示用户登录 |
| PageStructureChangedError | PAGE_CHANGED | 页面结构变化 | 返回错误信息 |
| TimeoutError | TIMEOUT | 操作超时 | 重试或返回错误 |

## Testing Strategy

### 测试框架

- **单元测试**: pytest
- **属性测试**: hypothesis
- **测试覆盖率**: pytest-cov

### 单元测试

单元测试用于验证具体示例和边界情况：

1. **Chrome 路径检测测试**
   - 测试常见安装路径的检测
   - 测试环境变量展开
   - 测试无效路径的处理

2. **配置目录管理测试**
   - 测试目录创建
   - 测试目录清除
   - 测试目录列表

3. **浏览器配置测试**
   - 测试默认配置值
   - 测试配置合并

### 属性测试

属性测试用于验证通用属性在所有输入上的正确性：

1. **Property 1**: Chrome 路径验证一致性
   - 生成随机路径字符串
   - 验证返回结果的一致性

2. **Property 2**: Chrome 配置持久化 Round-Trip
   - 生成随机有效路径
   - 验证保存后读取的一致性

3. **Property 3**: 平台配置目录唯一性
   - 对所有平台组合进行测试
   - 验证目录路径的唯一性

4. **Property 4**: 配置目录位置正确性
   - 对所有平台进行测试
   - 验证目录位置

5. **Property 5**: 商品数据完整性
   - 生成随机 SourceProduct 对象
   - 验证必需字段的存在性

### 测试配置

```python
# conftest.py 配置
import pytest
from hypothesis import settings

# 属性测试配置：最少 100 次迭代
settings.register_profile("default", max_examples=100)
settings.load_profile("default")
```

### 测试标注格式

每个属性测试必须包含以下标注：

```python
# Feature: chrome-headed-crawler, Property 1: Chrome 路径验证一致性
# Validates: Requirements 1.3, 1.4
```

