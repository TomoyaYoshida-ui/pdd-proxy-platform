"""浏览器管理器 - 使用本地 Chrome 浏览器"""

from dataclasses import dataclass, field
from typing import Optional, Any
import asyncio
import os

from src.crawlers.base_crawler import ProxyConfig, CrawlerError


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
    timeout: int = 30000
    proxy: Optional[ProxyConfig] = None
    user_agent: Optional[str] = None


class BrowserLaunchError(CrawlerError):
    """浏览器启动错误"""
    pass


class BrowserManager:
    """浏览器管理器
    
    负责管理本地 Chrome 浏览器实例的创建、配置和生命周期。
    使用 Playwright 的 launch_persistent_context 方法启动本地 Chrome。
    """
    
    # 默认 User-Agent
    DEFAULT_USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
    
    # 反检测启动参数
    ANTI_DETECTION_ARGS = [
        "--disable-blink-features=AutomationControlled",
        "--no-default-browser-check",
        "--no-first-run",
        "--disable-infobars",
        "--disable-extensions",
        "--disable-popup-blocking",
        "--disable-translate",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-default-apps",
        "--metrics-recording-only",
        "--mute-audio",
        "--no-pings",
        "--password-store=basic",
        "--use-mock-keychain",
    ]
    
    def __init__(self, config: BrowserConfig):
        """初始化浏览器管理器
        
        Args:
            config: 浏览器配置
        """
        self._config = config
        self._playwright = None
        self._context = None
        self._page = None
    
    @property
    def config(self) -> BrowserConfig:
        """获取浏览器配置"""
        return self._config
    
    @property
    def page(self):
        """获取当前页面对象"""
        return self._page
    
    @property
    def context(self):
        """获取当前浏览器上下文"""
        return self._context

    async def launch(self):
        """启动浏览器并返回页面对象
        
        使用本地 Chrome 浏览器启动，应用反检测配置。
        
        Returns:
            Page: Playwright 页面对象
            
        Raises:
            BrowserLaunchError: 浏览器启动失败时抛出
        """
        try:
            from playwright.async_api import async_playwright
        except ModuleNotFoundError as e:
            raise BrowserLaunchError(
                "缺少 Playwright 依赖，无法启动浏览器。"
                "请先安装：pip install playwright"
            ) from e
        
        # 验证 Chrome 路径
        if not self._config.chrome_path:
            raise BrowserLaunchError("Chrome 路径未配置")
        
        chrome_path = os.path.expandvars(self._config.chrome_path)
        if not os.path.isfile(chrome_path):
            raise BrowserLaunchError(f"Chrome 可执行文件不存在: {chrome_path}")
        
        # 确保用户数据目录存在
        if not self._config.user_data_dir:
            raise BrowserLaunchError("用户数据目录未配置")
        
        user_data_dir = os.path.expandvars(self._config.user_data_dir)
        os.makedirs(user_data_dir, exist_ok=True)
        
        # 检查是否有锁文件，如果有则等待或清理
        lock_file = os.path.join(user_data_dir, "SingletonLock")
        if os.path.exists(lock_file):
            try:
                os.remove(lock_file)
            except (OSError, PermissionError):
                # 锁文件被占用，说明有 Chrome 实例在运行
                pass
        
        try:
            self._playwright = await async_playwright().start()
            
            # 构建启动参数
            launch_args = list(self.ANTI_DETECTION_ARGS)
            
            # 构建上下文选项
            context_options = {
                "viewport": {
                    "width": self._config.viewport_width,
                    "height": self._config.viewport_height
                },
                "locale": self._config.locale,
                "timezone_id": self._config.timezone,
                "extra_http_headers": {
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            }
            
            # 设置 User-Agent
            context_options["user_agent"] = (
                self._config.user_agent or self.DEFAULT_USER_AGENT
            )
            
            # 设置代理
            if self._config.proxy:
                context_options["proxy"] = self._config.proxy.to_playwright_proxy()
            
            # 尝试启动，如果失败则重试一次
            max_retries = 2
            last_error = None
            
            for attempt in range(max_retries):
                try:
                    # 使用本地 Chrome 启动持久化上下文
                    self._context = await self._playwright.chromium.launch_persistent_context(
                        user_data_dir,
                        executable_path=chrome_path,
                        headless=self._config.headless,
                        args=launch_args,
                        **context_options,
                    )
                    break  # 成功启动
                except Exception as e:
                    last_error = e
                    error_text = str(e).lower()
                    if "already in use" in error_text or "target closed" in error_text:
                        if attempt < max_retries - 1:
                            # 等待一下再重试
                            await asyncio.sleep(1)
                            continue
                    raise
            
            if self._context is None:
                raise last_error or BrowserLaunchError("浏览器启动失败")
            
            # 获取或创建页面
            pages = self._context.pages
            self._page = pages[0] if pages else await self._context.new_page()
            
            # 应用反检测脚本
            await self._apply_anti_detection()
            
            # 设置默认超时
            self._page.set_default_timeout(self._config.timeout)
            
            return self._page
            
        except Exception as e:
            # 清理资源
            await self._cleanup()
            
            error_text = str(e).lower()
            if "executable doesn't exist" in error_text:
                raise BrowserLaunchError(
                    f"Chrome 可执行文件无效或不存在: {chrome_path}"
                ) from e
            elif "user data directory" in error_text:
                raise BrowserLaunchError(
                    f"用户数据目录无法访问: {user_data_dir}"
                ) from e
            elif "already in use" in error_text or "port" in error_text:
                raise BrowserLaunchError(
                    "浏览器调试端口被占用，请关闭其他 Chrome 实例后重试"
                ) from e
            else:
                raise BrowserLaunchError(f"浏览器启动失败: {e}") from e

    async def _apply_anti_detection(self) -> None:
        """应用反检测配置
        
        注入 JavaScript 脚本来隐藏自动化特征。
        """
        if not self._context:
            return
        
        # 隐藏 webdriver 属性
        await self._context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)
        
        # 隐藏自动化相关属性
        await self._context.add_init_script("""
            // 隐藏 Chrome 自动化标志
            window.chrome = {
                runtime: {},
                loadTimes: function() {},
                csi: function() {},
                app: {}
            };
            
            // 修改 permissions API
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
            
            // 隐藏插件数量异常
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            
            // 隐藏语言设置异常
            Object.defineProperty(navigator, 'languages', {
                get: () => ['zh-CN', 'zh', 'en']
            });
        """)
    
    async def close(self) -> None:
        """关闭浏览器
        
        释放所有浏览器资源。
        """
        await self._cleanup()
    
    async def _cleanup(self) -> None:
        """清理浏览器资源"""
        if self._page:
            try:
                await self._page.close()
            except Exception:
                pass
            self._page = None
        
        if self._context:
            try:
                await self._context.close()
            except Exception:
                pass
            self._context = None
        
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
    
    async def navigate(self, url: str, wait_until: str = "domcontentloaded") -> None:
        """导航到指定 URL
        
        Args:
            url: 目标 URL
            wait_until: 等待条件，可选值: 'load', 'domcontentloaded', 'networkidle'
            
        Raises:
            CrawlerError: 导航失败时抛出
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        try:
            response = await self._page.goto(url, wait_until=wait_until)
            if response and response.status >= 400:
                raise CrawlerError(f"HTTP {response.status}: {url}")
        except Exception as e:
            if "timeout" in str(e).lower():
                raise CrawlerError(f"导航超时: {url}")
            raise CrawlerError(f"导航失败: {e}")
    
    async def wait_for_selector(
        self, 
        selector: str, 
        timeout: Optional[int] = None,
        state: str = "visible"
    ) -> Any:
        """等待元素出现
        
        Args:
            selector: CSS 选择器
            timeout: 超时时间（毫秒），默认使用配置的超时时间
            state: 等待状态，可选值: 'attached', 'detached', 'visible', 'hidden'
            
        Returns:
            ElementHandle: 元素句柄
            
        Raises:
            CrawlerError: 等待超时或失败时抛出
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        try:
            element = await self._page.wait_for_selector(
                selector,
                timeout=timeout or self._config.timeout,
                state=state
            )
            return element
        except Exception as e:
            if "timeout" in str(e).lower():
                raise CrawlerError(f"等待元素超时: {selector}")
            raise CrawlerError(f"等待元素失败: {e}")

    async def wait_for_load_state(
        self, 
        state: str = "domcontentloaded",
        timeout: Optional[int] = None
    ) -> None:
        """等待页面加载状态
        
        Args:
            state: 加载状态，可选值: 'load', 'domcontentloaded', 'networkidle'
            timeout: 超时时间（毫秒）
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        try:
            await self._page.wait_for_load_state(
                state,
                timeout=timeout or self._config.timeout
            )
        except Exception as e:
            if "timeout" in str(e).lower():
                raise CrawlerError(f"等待页面加载超时: {state}")
            raise CrawlerError(f"等待页面加载失败: {e}")
    
    async def get_cookies(self) -> list[dict]:
        """获取当前 Cookies
        
        Returns:
            Cookies 列表
        """
        if not self._context:
            return []
        
        try:
            return await self._context.cookies()
        except Exception:
            return []
    
    async def add_cookies(self, cookies: list[dict]) -> None:
        """添加 Cookies
        
        Args:
            cookies: Cookies 列表
        """
        if not self._context:
            raise CrawlerError("浏览器未初始化")
        
        await self._context.add_cookies(cookies)
    
    async def is_page_closed(self) -> bool:
        """检查页面是否已关闭
        
        Returns:
            True 如果页面已关闭，否则 False
        """
        if not self._page:
            return True
        
        try:
            # 尝试获取页面 URL 来检查页面是否仍然有效
            _ = self._page.url
            return self._page.is_closed()
        except Exception:
            return True
    
    async def evaluate(self, expression: str) -> Any:
        """在页面上执行 JavaScript 表达式
        
        Args:
            expression: JavaScript 表达式
            
        Returns:
            表达式执行结果
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        return await self._page.evaluate(expression)
    
    async def query_selector(self, selector: str) -> Any:
        """查询单个元素
        
        Args:
            selector: CSS 选择器
            
        Returns:
            ElementHandle 或 None
        """
        if not self._page:
            return None
        
        return await self._page.query_selector(selector)
    
    async def query_selector_all(self, selector: str) -> list:
        """查询所有匹配的元素
        
        Args:
            selector: CSS 选择器
            
        Returns:
            ElementHandle 列表
        """
        if not self._page:
            return []
        
        return await self._page.query_selector_all(selector)
    
    async def screenshot(self, path: str, full_page: bool = False) -> None:
        """截取页面截图
        
        Args:
            path: 保存路径
            full_page: 是否截取整个页面
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        await self._page.screenshot(path=path, full_page=full_page)
    
    async def get_content(self) -> str:
        """获取页面 HTML 内容
        
        Returns:
            页面 HTML 字符串
        """
        if not self._page:
            raise CrawlerError("浏览器未初始化")
        
        return await self._page.content()
    
    async def get_url(self) -> str:
        """获取当前页面 URL
        
        Returns:
            当前 URL
        """
        if not self._page:
            return ""
        
        return self._page.url
    
    async def __aenter__(self):
        """异步上下文管理器入口"""
        await self.launch()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口"""
        await self.close()
