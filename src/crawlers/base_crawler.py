"""基础爬虫框架 - 抽象基类

使用本地 Chrome 浏览器进行有头爬虫。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Any, TYPE_CHECKING
import asyncio
import json
import os

if TYPE_CHECKING:
    from src.utils.browser_manager import BrowserManager
    from src.utils.profile_manager import ProfileDirectoryManager


class SourcePlatform(Enum):
    """来源平台枚举"""
    TAOBAO = "taobao"
    ALIBABA_1688 = "1688"
    JD = "jd"
    PDD_WHOLESALE = "pdd_wholesale"


@dataclass
class ProductSpec:
    """商品规格"""
    name: str
    value: str
    price: Optional[float] = None


@dataclass
class SourceProduct:
    """来源平台商品信息"""
    id: str
    platform: SourcePlatform
    product_url: str
    title: str
    price: float
    original_price: float
    sales: int
    shop_name: str
    shop_rating: float
    image_url: str
    specs: list[ProductSpec] = field(default_factory=list)
    crawled_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class SearchParams:
    """搜索参数"""
    keyword: Optional[str] = None
    url: Optional[str] = None
    platforms: Optional[list[SourcePlatform]] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    sort_by: str = "price"  # price, sales, rating


@dataclass
class PriceDiff:
    """价格差信息"""
    sell_price: float
    source_price: float
    diff: float
    profit_rate: float  # 利润率百分比


@dataclass
class ProxyConfig:
    """代理配置"""
    server: str
    username: Optional[str] = None
    password: Optional[str] = None
    
    def to_playwright_proxy(self) -> dict:
        """转换为Playwright代理配置"""
        proxy = {"server": self.server}
        if self.username and self.password:
            proxy["username"] = self.username
            proxy["password"] = self.password
        return proxy


@dataclass
class CrawlerConfig:
    """爬虫配置"""
    proxy: Optional[ProxyConfig] = None
    cookies: Optional[list[dict]] = None
    crawl_interval: int = 1000  # 爬取间隔(ms)
    timeout: int = 30000  # 超时时间(ms)
    headless: bool = False  # 默认有头模式
    user_agent: Optional[str] = None
    user_data_dir: Optional[str] = None
    chrome_path: Optional[str] = None  # 本地 Chrome 路径


class CrawlerError(Exception):
    """爬虫错误基类"""
    pass


class AntiCrawlDetectedError(CrawlerError):
    """反爬检测错误"""
    pass


class PageStructureChangedError(CrawlerError):
    """页面结构变化错误"""
    pass


class NetworkError(CrawlerError):
    """网络错误"""
    pass


class BaseCrawler(ABC):
    """基础爬虫抽象类 - 使用本地 Chrome
    
    集成 BrowserManager 和 ProfileDirectoryManager，
    使用本地 Chrome 浏览器进行有头爬虫。
    """
    
    def __init__(self, config: Optional[CrawlerConfig] = None):
        self.config = config or CrawlerConfig()
        self._browser = None
        self._context = None
        self._page = None
        self._playwright = None
        self._browser_manager: Optional["BrowserManager"] = None
        self._profile_manager: Optional["ProfileDirectoryManager"] = None
    
    @property
    @abstractmethod
    def platform(self) -> SourcePlatform:
        """返回平台类型"""
        pass
    
    @property
    @abstractmethod
    def base_url(self) -> str:
        """返回平台基础URL"""
        pass
    
    def _get_profile_dir(self) -> str:
        """获取当前平台的用户数据目录
        
        使用 ProfileDirectoryManager 获取平台对应的配置目录。
        
        Returns:
            配置目录路径
        """
        from src.utils.profile_manager import ProfileDirectoryManager
        
        if self._profile_manager is None:
            self._profile_manager = ProfileDirectoryManager()
        
        return self._profile_manager.ensure_profile_dir(self.platform)
    
    async def _get_chrome_path(self) -> str:
        """获取 Chrome 路径
        
        优先使用配置中的路径，否则自动检测。
        
        Returns:
            Chrome 可执行文件路径
            
        Raises:
            CrawlerError: Chrome 路径无效或未找到
        """
        from src.utils.chrome_detector import ChromePathDetector
        
        # 优先使用配置中的路径
        if self.config.chrome_path:
            expanded_path = os.path.expandvars(self.config.chrome_path)
            if os.path.isfile(expanded_path):
                return expanded_path
            raise CrawlerError(f"配置的 Chrome 路径无效: {self.config.chrome_path}")
        
        # 自动检测 Chrome 路径
        detector = ChromePathDetector()
        result = detector.detect()
        
        if result.found and result.path:
            return result.path
        
        raise CrawlerError(
            result.error or "未找到 Chrome 浏览器，请手动配置路径"
        )
    
    async def initialize(self) -> None:
        """初始化浏览器 - 使用本地 Chrome
        
        集成 BrowserManager 和 ProfileDirectoryManager，
        使用本地 Chrome 浏览器启动有头爬虫。
        """
        from src.utils.browser_manager import BrowserManager, BrowserConfig, BrowserLaunchError
        
        try:
            # 获取 Chrome 路径
            chrome_path = await self._get_chrome_path()
            
            # 获取平台对应的用户数据目录
            profile_dir = self._get_profile_dir()
            
            # 创建浏览器配置
            browser_config = BrowserConfig(
                chrome_path=chrome_path,
                user_data_dir=profile_dir,
                headless=self.config.headless,
                timeout=self.config.timeout,
                proxy=self.config.proxy,
                user_agent=self.config.user_agent,
            )
            
            # 启动浏览器
            self._browser_manager = BrowserManager(browser_config)
            self._page = await self._browser_manager.launch()
            
            # 保存上下文引用以保持兼容性
            self._context = self._browser_manager.context
            
            # 添加 Cookies（如果有）
            if self.config.cookies:
                await self._browser_manager.add_cookies(self.config.cookies)
                
        except BrowserLaunchError as e:
            raise CrawlerError(str(e)) from e
        except Exception as e:
            error_text = str(e)
            error_lower = error_text.lower()
            if "executable doesn't exist" in error_lower or "playwright install" in error_lower:
                raise CrawlerError(
                    "Playwright 浏览器未安装或不可用。"
                    "请执行：python -m playwright install chromium"
                ) from e
            raise CrawlerError(f"Failed to initialize browser: {e}") from e
    
    async def close(self) -> None:
        """关闭浏览器"""
        # 优先使用 BrowserManager 关闭
        if self._browser_manager:
            await self._browser_manager.close()
            self._browser_manager = None
            self._page = None
            self._context = None
            return
        
        # 兼容旧的关闭逻辑
        if self._page:
            await self._page.close()
            self._page = None
        if self._context:
            await self._context.close()
            self._context = None
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None
    
    async def __aenter__(self):
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    def update_proxy(self, proxy: Optional[ProxyConfig]) -> None:
        """更新代理配置"""
        self.config.proxy = proxy
    
    def update_cookies(self, cookies: Optional[list[dict]]) -> None:
        """更新Cookie配置"""
        self.config.cookies = cookies
    
    async def add_cookies_to_context(self, cookies: list[dict]) -> None:
        """向当前上下文添加Cookies"""
        if self._browser_manager:
            await self._browser_manager.add_cookies(cookies)
            self.config.cookies = cookies
        elif self._context:
            await self._context.add_cookies(cookies)
            self.config.cookies = cookies
    
    async def get_cookies(self) -> list[dict]:
        """获取当前Cookies"""
        if self._browser_manager:
            return await self._browser_manager.get_cookies()
        if self._context:
            return await self._context.cookies()
        return []
    
    async def _wait_for_interval(self) -> None:
        """等待爬取间隔"""
        await asyncio.sleep(self.config.crawl_interval / 1000)
    
    async def _navigate(self, url: str) -> None:
        """导航到指定URL"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        try:
            response = await self._page.goto(url, wait_until="domcontentloaded")
            if response and response.status >= 400:
                raise NetworkError(f"HTTP {response.status} for {url}")
        except Exception as e:
            if "timeout" in str(e).lower():
                raise NetworkError(f"Timeout navigating to {url}")
            raise CrawlerError(f"Navigation failed: {e}")

    async def _is_selector_visible(self, selector: str) -> bool:
        if not self._page:
            return False
        try:
            elem = await self._page.query_selector(selector)
            if not elem:
                return False
            return await elem.is_visible()
        except Exception:
            return False

    async def wait_for_manual_verification(self, timeout_ms: int = 60000) -> bool:
        if self.config.headless:
            return False
        if not self._page:
            return False

        try:
            loop = asyncio.get_running_loop()
            deadline = loop.time() + (timeout_ms / 1000)
        except RuntimeError:
            return False

        while loop.time() < deadline:
            try:
                if not await self.check_anti_crawl():
                    return True
            except Exception:
                return False
            await asyncio.sleep(1)

        return False
    
    @abstractmethod
    async def search(self, keyword: str, **kwargs) -> list[SourceProduct]:
        """搜索商品"""
        pass
    
    @abstractmethod
    async def get_product_detail(self, url: str) -> SourceProduct:
        """获取商品详情"""
        pass
    
    @abstractmethod
    async def check_anti_crawl(self) -> bool:
        """检查是否触发反爬"""
        pass
    
    def _parse_price(self, price_str: str) -> float:
        """解析价格字符串"""
        if not price_str:
            return 0.0
        # 移除货币符号和空格
        cleaned = price_str.replace("¥", "").replace("￥", "").replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return 0.0
    
    def _parse_sales(self, sales_str: str) -> int:
        """解析销量字符串"""
        if not sales_str:
            return 0
        # 处理 "1.2万" 这样的格式
        cleaned = sales_str.replace("+", "").replace("人付款", "").replace("人收货", "").strip()
        try:
            if "万" in cleaned:
                return int(float(cleaned.replace("万", "")) * 10000)
            return int(cleaned)
        except ValueError:
            return 0
