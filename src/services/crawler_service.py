"""爬虫服务 - 商品搜索聚合、价格差计算、平台优先级配置

支持本地 Chrome 浏览器进行有头爬虫。
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
import asyncio
import json
import os

from sqlalchemy.orm import Session

from src.crawlers import (
    BaseCrawler,
    SourcePlatform,
    SourceProduct,
    ProductSpec,
    SearchParams,
    PriceDiff,
    ProxyConfig,
    CrawlerConfig,
    CrawlerError,
    AntiCrawlDetectedError,
    TaobaoCrawler,
    AlibabaCrawler,
    JDCrawler,
)
from src.models.config import PlatformConfigModel
from src.services.security_service import SecurityService
from src.services.chrome_path_service import ChromePathService
from src.utils.chrome_detector import ChromeDetectionResult
from src.utils.profile_manager import ProfileDirectoryManager


class CrawlerServiceError(Exception):
    """爬虫服务错误基类"""
    pass


class NoPlatformEnabledError(CrawlerServiceError):
    """没有启用的平台错误"""
    pass


class SearchFailedError(CrawlerServiceError):
    """搜索失败错误"""
    pass


class ChromeNotConfiguredError(CrawlerServiceError):
    """Chrome 未配置错误"""
    pass


@dataclass
class PlatformConfig:
    """平台配置"""
    platform: SourcePlatform
    enabled: bool
    priority: int
    proxy_url: Optional[str] = None
    cookies: Optional[str] = None
    crawl_interval: int = 1000


@dataclass
class PlatformLoginStatus:
    """平台登录状态"""
    platform: SourcePlatform
    logged_in: bool
    username: Optional[str]
    last_check_at: Optional[datetime]
    profile_dir: str
    profile_size_mb: float
    expired: bool = False


class CrawlerService:
    """爬虫服务 - 支持本地 Chrome
    
    集成 ChromePathService 和 ProfileDirectoryManager，
    使用本地 Chrome 浏览器进行有头爬虫。
    """
    
    # 平台到爬虫类的映射
    CRAWLER_CLASSES = {
        SourcePlatform.TAOBAO: TaobaoCrawler,
        SourcePlatform.ALIBABA_1688: AlibabaCrawler,
        SourcePlatform.JD: JDCrawler,
    }
    
    def __init__(
        self,
        session: Session,
        security_service: Optional[SecurityService] = None,
        chrome_path_service: Optional[ChromePathService] = None,
    ):
        """初始化爬虫服务
        
        Args:
            session: 数据库会话
            security_service: 安全服务（可选）
            chrome_path_service: Chrome 路径服务（可选，如果不提供则自动创建）
        """
        self._session = session
        self._security_service = security_service
        self._chrome_path_service = chrome_path_service or ChromePathService(session)
        self._profile_manager = ProfileDirectoryManager()
        self._crawlers: dict[SourcePlatform, BaseCrawler] = {}
    
    def _get_platform_config(self, platform: SourcePlatform) -> Optional[PlatformConfigModel]:
        """获取平台配置"""
        return self._session.query(PlatformConfigModel).filter_by(
            platform=platform.value
        ).first()
    
    def _create_default_config(self, platform: SourcePlatform) -> PlatformConfigModel:
        """创建默认平台配置"""
        config = PlatformConfigModel(
            platform=platform.value,
            enabled=True,
            priority=list(SourcePlatform).index(platform),
            crawl_interval=1000,
        )
        self._session.add(config)
        self._session.commit()
        return config

    def _get_platform_user_data_dir(self, platform: SourcePlatform) -> str:
        """获取平台对应的用户数据目录
        
        使用 ProfileDirectoryManager 获取平台配置目录。
        
        Args:
            platform: 来源平台
            
        Returns:
            用户数据目录路径
        """
        return self._profile_manager.ensure_profile_dir(platform)
    
    def _get_platform_login_url(self, platform: SourcePlatform) -> str:
        if platform == SourcePlatform.TAOBAO:
            return "https://login.taobao.com/member/login.jhtml"
        if platform == SourcePlatform.ALIBABA_1688:
            return "https://login.1688.com/member/signin.htm"
        if platform == SourcePlatform.JD:
            return "https://passport.jd.com/new/login.aspx"
        return "about:blank"

    async def get_platform_configs(self) -> list[PlatformConfig]:
        """获取所有平台配置"""
        configs = []
        for platform in self.CRAWLER_CLASSES.keys():
            db_config = self._get_platform_config(platform)
            if not db_config:
                db_config = self._create_default_config(platform)
            
            # 解密cookies
            cookies = None
            if db_config.cookies_encrypted and self._security_service:
                try:
                    cookies = self._security_service.decrypt(db_config.cookies_encrypted)
                except Exception:
                    pass
            
            configs.append(PlatformConfig(
                platform=platform,
                enabled=db_config.enabled,
                priority=db_config.priority,
                proxy_url=db_config.proxy_url,
                cookies=cookies,
                crawl_interval=db_config.crawl_interval,
            ))
        
        # 按优先级排序
        configs.sort(key=lambda x: x.priority)
        return configs
    
    async def configure_platform(
        self,
        platform: SourcePlatform,
        enabled: Optional[bool] = None,
        priority: Optional[int] = None,
        proxy_url: Optional[str] = None,
        cookies: Optional[str] = None,
        crawl_interval: Optional[int] = None,
    ) -> PlatformConfig:
        """配置平台"""
        db_config = self._get_platform_config(platform)
        if not db_config:
            db_config = self._create_default_config(platform)
        
        if enabled is not None:
            db_config.enabled = enabled
        if priority is not None:
            db_config.priority = priority
        if proxy_url is not None:
            db_config.proxy_url = proxy_url
        if cookies is not None and self._security_service:
            db_config.cookies_encrypted = self._security_service.encrypt(cookies)
        if crawl_interval is not None:
            db_config.crawl_interval = crawl_interval
        
        db_config.updated_at = datetime.now(timezone.utc)
        self._session.commit()
        
        # 解密cookies用于返回
        decrypted_cookies = None
        if db_config.cookies_encrypted and self._security_service:
            try:
                decrypted_cookies = self._security_service.decrypt(db_config.cookies_encrypted)
            except Exception:
                pass
        
        return PlatformConfig(
            platform=platform,
            enabled=db_config.enabled,
            priority=db_config.priority,
            proxy_url=db_config.proxy_url,
            cookies=decrypted_cookies,
            crawl_interval=db_config.crawl_interval,
        )
    
    async def get_platform_priority(self) -> list[SourcePlatform]:
        """获取平台优先级列表"""
        configs = await self.get_platform_configs()
        return [c.platform for c in configs if c.enabled]
    
    async def set_platform_priority(self, platforms: list[SourcePlatform]) -> list[SourcePlatform]:
        """设置平台优先级"""
        for i, platform in enumerate(platforms):
            db_config = self._get_platform_config(platform)
            if not db_config:
                db_config = self._create_default_config(platform)
            db_config.priority = i
            db_config.updated_at = datetime.now(timezone.utc)
        
        self._session.commit()
        return await self.get_platform_priority()
    
    def calculate_price_diff(self, sell_price: float, source_price: float) -> PriceDiff:
        """计算价格差
        
        Args:
            sell_price: 拼多多售价
            source_price: 来源平台采购价
            
        Returns:
            PriceDiff: 包含差价和利润率的对象
        """
        diff = sell_price - source_price
        
        # 计算利润率：(售价 - 成本) / 成本 * 100
        if source_price > 0:
            profit_rate = (diff / source_price) * 100
        else:
            profit_rate = 0.0 if diff == 0 else float('inf') if diff > 0 else float('-inf')
        
        return PriceDiff(
            sell_price=sell_price,
            source_price=source_price,
            diff=diff,
            profit_rate=profit_rate,
        )
    
    async def _create_crawler(
        self,
        platform: SourcePlatform,
        headless_override: Optional[bool] = None,
        crawl_interval_override: Optional[int] = None,
    ) -> BaseCrawler:
        """创建爬虫实例
        
        使用 ChromePathService 获取 Chrome 路径，
        使用 ProfileDirectoryManager 获取用户数据目录。
        
        Args:
            platform: 来源平台
            headless_override: 是否覆盖无头模式设置
            crawl_interval_override: 是否覆盖爬取间隔设置
            
        Returns:
            BaseCrawler: 爬虫实例
            
        Raises:
            CrawlerServiceError: 平台不支持
            ChromeNotConfiguredError: Chrome 路径未配置
        """
        crawler_class = self.CRAWLER_CLASSES.get(platform)
        if not crawler_class:
            raise CrawlerServiceError(f"Unsupported platform: {platform}")
        
        # 获取 Chrome 路径
        chrome_path = self._chrome_path_service.get_chrome_path()
        if not chrome_path:
            raise ChromeNotConfiguredError(
                "Chrome 浏览器路径未配置，请在设置中配置 Chrome 路径或确保 Chrome 已安装"
            )
        
        # 获取平台配置
        db_config = self._get_platform_config(platform)
        
        # 获取用户数据目录
        user_data_dir = self._get_platform_user_data_dir(platform)
        
        # 构建爬虫配置
        config = CrawlerConfig(
            crawl_interval=crawl_interval_override
            if crawl_interval_override is not None
            else (db_config.crawl_interval if db_config else 1000),
            headless=headless_override if headless_override is not None else False,
            user_data_dir=user_data_dir,
            chrome_path=chrome_path,
        )
        
        # 设置代理
        if db_config and db_config.proxy_url:
            config.proxy = ProxyConfig(server=db_config.proxy_url)
        
        # 设置cookies
        if db_config and db_config.cookies_encrypted and self._security_service:
            try:
                cookies_str = self._security_service.decrypt(db_config.cookies_encrypted)
                config.cookies = json.loads(cookies_str)
            except Exception:
                pass
        
        return crawler_class(config)
    
    async def search_products(self, params: SearchParams) -> list[SourceProduct]:
        """搜索商品（聚合多平台结果）
        
        Args:
            params: 搜索参数
            
        Returns:
            list[SourceProduct]: 商品列表，按平台优先级排序
        """
        if not params.keyword and not params.url:
            raise CrawlerServiceError("Must provide keyword or url")
        
        # 获取要搜索的平台
        if params.platforms:
            platforms = params.platforms
        else:
            platforms = await self.get_platform_priority()
        
        if not platforms:
            raise NoPlatformEnabledError("No platform enabled for search")
        
        all_products = []
        errors = []
        
        # 并发搜索各平台
        async def run_with_crawler(platform: SourcePlatform, headless: bool) -> list[SourceProduct]:
            crawler = await self._create_crawler(
                platform,
                headless_override=headless,
                crawl_interval_override=8000 if not headless else 5000,  # 大幅增加爬取间隔
            )
            try:
                await crawler.initialize()
                if params.url:
                    product = await crawler.get_product_detail(params.url)
                    if headless:
                        await crawler.close()
                    return [product]

                products = await crawler.search(
                    params.keyword,
                    sort_by=params.sort_by,
                    min_price=params.min_price,
                    max_price=params.max_price,
                )

                if params.min_price is not None:
                    products = [p for p in products if p.price >= params.min_price]
                if params.max_price is not None:
                    products = [p for p in products if p.price <= params.max_price]
                
                # 有头模式下不关闭浏览器，让用户可以查看结果
                if headless:
                    await crawler.close()
                else:
                    print(f"[{platform.value}] 搜索完成，浏览器保持打开状态")

                return products
            except Exception as e:
                # 出错时关闭浏览器
                try:
                    await crawler.close()
                except Exception:
                    pass
                raise

        async def search_platform(platform: SourcePlatform) -> list[SourceProduct]:
            try:
                return await run_with_crawler(platform, headless=False)
            except AntiCrawlDetectedError as e:
                errors.append(f"{platform.value}: {str(e)}")
                return []
            except CrawlerError as e:
                try:
                    return await run_with_crawler(platform, headless=True)
                except Exception as e2:
                    errors.append(f"{platform.value}: {str(e2)}")
                    return []
            except Exception as e:
                errors.append(f"{platform.value}: Unexpected error - {str(e)}")
                return []
        
        # 并发执行搜索
        tasks = [search_platform(p) for p in platforms]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 按平台优先级顺序合并结果
        for i, result in enumerate(results):
            if isinstance(result, list):
                all_products.extend(result)
            elif isinstance(result, Exception):
                errors.append(f"{platforms[i].value}: {str(result)}")
        
        if not all_products and errors:
            raise SearchFailedError(f"All platforms failed: {'; '.join(errors)}")
        
        return all_products

    async def open_platform_login(self, platform: SourcePlatform) -> None:
        """打开平台登录页面
        
        打开 Chrome 浏览器并导航到平台登录页面，
        等待用户完成登录操作。当用户关闭浏览器窗口时，
        登录状态会自动保存到用户数据目录。
        
        Args:
            platform: 来源平台
            
        Raises:
            ChromeNotConfiguredError: Chrome 路径未配置
            CrawlerServiceError: 浏览器启动失败
        """
        crawler = await self._create_crawler(platform, headless_override=False)
        await crawler.initialize()
        try:
            # 导航到登录页面
            login_url = self._get_platform_login_url(platform)
            await crawler._navigate(login_url)
            
            # 等待用户完成登录（等待浏览器窗口关闭）
            if crawler._page:
                while not crawler._page.is_closed():
                    await asyncio.sleep(0.5)
        finally:
            # 关闭浏览器，登录状态会自动保存到用户数据目录
            await crawler.close()
    
    async def check_login_status(self, platform: SourcePlatform) -> PlatformLoginStatus:
        """检查平台登录状态
        
        通过检查用户数据目录中的 Cookie 来判断登录状态。
        
        Args:
            platform: 来源平台
            
        Returns:
            PlatformLoginStatus: 登录状态信息
        """
        # 获取配置目录信息
        profile_info = self._profile_manager.get_profile_info(platform)
        
        # 默认状态
        status = PlatformLoginStatus(
            platform=platform,
            logged_in=False,
            username=None,
            last_check_at=datetime.now(timezone.utc),
            profile_dir=profile_info.path,
            profile_size_mb=profile_info.size_mb,
            expired=False,
        )
        
        # 如果配置目录不存在，说明从未登录
        if not profile_info.exists:
            return status
        
        # 检查是否有登录相关的 Cookie
        try:
            logged_in, username, expired = await self._check_platform_cookies(platform)
            status.logged_in = logged_in
            status.username = username
            status.expired = expired
        except Exception:
            # 检查失败，返回默认状态
            pass
        
        return status
    
    async def _check_platform_cookies(self, platform: SourcePlatform) -> tuple[bool, Optional[str], bool]:
        """检查平台 Cookie 判断登录状态
        
        Args:
            platform: 来源平台
            
        Returns:
            tuple: (是否登录, 用户名, 是否过期)
        """
        # 平台特定的登录 Cookie 名称
        login_cookie_names = {
            SourcePlatform.TAOBAO: ["_tb_token_", "cookie2", "sgcookie"],
            SourcePlatform.ALIBABA_1688: ["_tb_token_", "cookie2", "cna"],
            SourcePlatform.JD: ["pt_key", "pt_pin", "pwdt_id"],
        }
        
        # 用户名 Cookie 名称
        username_cookie_names = {
            SourcePlatform.TAOBAO: "lgc",
            SourcePlatform.ALIBABA_1688: "lgc",
            SourcePlatform.JD: "pt_pin",
        }
        
        cookie_names = login_cookie_names.get(platform, [])
        username_cookie = username_cookie_names.get(platform)
        
        if not cookie_names:
            return False, None, False
        
        try:
            # 创建爬虫实例来读取 Cookie
            crawler = await self._create_crawler(platform, headless_override=True)
            await crawler.initialize()
            
            try:
                cookies = await crawler.get_cookies()
                
                # 检查是否有登录 Cookie
                cookie_dict = {c.get("name"): c for c in cookies}
                has_login_cookies = any(name in cookie_dict for name in cookie_names)
                
                # 获取用户名
                username = None
                if username_cookie and username_cookie in cookie_dict:
                    username = cookie_dict[username_cookie].get("value")
                    # URL 解码用户名
                    if username:
                        try:
                            from urllib.parse import unquote
                            username = unquote(username)
                        except Exception:
                            pass
                
                # 检查 Cookie 是否过期
                expired = False
                if has_login_cookies:
                    for name in cookie_names:
                        if name in cookie_dict:
                            cookie = cookie_dict[name]
                            expires = cookie.get("expires", -1)
                            if expires > 0:
                                # expires 是 Unix 时间戳
                                expire_time = datetime.fromtimestamp(expires, tz=timezone.utc)
                                if expire_time < datetime.now(timezone.utc):
                                    expired = True
                                    break
                
                return has_login_cookies, username, expired
                
            finally:
                await crawler.close()
                
        except Exception:
            return False, None, False
    
    async def get_all_login_status(self) -> list[PlatformLoginStatus]:
        """获取所有平台的登录状态
        
        Returns:
            list[PlatformLoginStatus]: 所有平台的登录状态列表
        """
        statuses = []
        for platform in self.CRAWLER_CLASSES.keys():
            status = await self.check_login_status(platform)
            statuses.append(status)
        return statuses
    
    async def clear_platform_login(self, platform: SourcePlatform) -> bool:
        """清除平台登录状态
        
        删除平台的用户数据目录，清除所有登录状态和 Cookie。
        
        Args:
            platform: 来源平台
            
        Returns:
            bool: 是否成功清除
        """
        return self._profile_manager.clear_profile(platform)
    
    async def get_chrome_config(self) -> dict:
        """获取 Chrome 配置信息
        
        Returns:
            包含 chrome_path, chrome_version, updated_at 的字典
        """
        return self._chrome_path_service.get_chrome_config()
    
    async def set_chrome_path(self, path: str) -> ChromeDetectionResult:
        """设置 Chrome 路径
        
        验证路径有效性后保存到数据库。
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            ChromeDetectionResult: 验证结果
        """
        return self._chrome_path_service.set_chrome_path(path)
    
    async def auto_detect_chrome(self) -> ChromeDetectionResult:
        """自动检测 Chrome 路径
        
        遍历常见安装路径，找到有效的 Chrome 后保存到数据库。
        
        Returns:
            ChromeDetectionResult: 检测结果
        """
        return self._chrome_path_service.auto_detect()
    
    async def validate_chrome_path(self, path: str) -> ChromeDetectionResult:
        """验证 Chrome 路径
        
        仅验证路径有效性，不保存到数据库。
        
        Args:
            path: Chrome 可执行文件路径
            
        Returns:
            ChromeDetectionResult: 验证结果
        """
        return self._chrome_path_service.validate_path(path)
    
    async def get_product_detail(
        self,
        url: str,
        platform: SourcePlatform
    ) -> SourceProduct:
        """获取商品详情
        
        Args:
            url: 商品URL
            platform: 平台类型
            
        Returns:
            SourceProduct: 商品详情
        """
        crawler = await self._create_crawler(platform)
        async with crawler:
            return await crawler.get_product_detail(url)
