# -*- coding: utf-8 -*-
"""1688爬虫实现"""

import re
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

from .base_crawler import (
    BaseCrawler,
    SourcePlatform,
    SourceProduct,
    ProductSpec,
    CrawlerConfig,
    CrawlerError,
    AntiCrawlDetectedError,
    PageStructureChangedError,
)


class AlibabaCrawler(BaseCrawler):
    """1688爬虫"""
    
    @property
    def platform(self) -> SourcePlatform:
        return SourcePlatform.ALIBABA_1688
    
    @property
    def base_url(self) -> str:
        return "https://www.1688.com"
    
    @property
    def search_url(self) -> str:
        return "https://s.1688.com/selloffer/offer_search.htm"
    
    async def check_anti_crawl(self) -> bool:
        """检查是否触发反爬"""
        if not self._page:
            return False

        url = self._page.url
        url_indicators = [
            "punish",
            "captcha",
            "verify",
            "login",
            "passport.alibaba.com",
            "login.1688.com",
        ]
        if any(indicator in url for indicator in url_indicators):
            return True

        selectors = [
            "#nocaptcha",
            ".nc-container",
            "iframe[src*='captcha']",
            "iframe[src*='verify']",
            "input[name='captcha']",
        ]
        for selector in selectors:
            if await self._is_selector_visible(selector):
                return True

        try:
            body_text = await self._page.inner_text("body")
        except Exception:
            return False

        text_indicators = [
            "请完成安全验证",
            "滑块验证",
            "请输入验证码",
            "访问被拒绝",
            "访问异常",
        ]
        return any(indicator in body_text for indicator in text_indicators)
    
    async def search(self, keyword: str, **kwargs) -> list[SourceProduct]:
        """搜索1688商品"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        # 构建搜索URL - 1688 使用 GBK 编码
        encoded_keyword = quote(keyword, encoding='gbk')
        search_url = f"{self.search_url}?keywords={encoded_keyword}"
        
        # 添加排序参数
        sort_by = kwargs.get("sort_by", "price")
        if sort_by == "price":
            search_url += "&sortType=price_asc"
        elif sort_by == "sales":
            search_url += "&sortType=va_rq"
        
        # 获取价格范围参数
        min_price = kwargs.get("min_price")
        max_price = kwargs.get("max_price")
        
        await self._navigate(search_url)
        await self._wait_for_interval()
        
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("1688反爬检测触发，请更换代理或稍后重试")
        
        products = []
        
        try:
            # 等待页面加载完成
            await self._page.wait_for_load_state("networkidle", timeout=15000)
            
            # 在页面上设置价格范围筛选
            if min_price is not None or max_price is not None:
                await self._set_price_filter(min_price, max_price)
            
            # 滚动页面以触发懒加载
            for scroll_y in [300, 600, 900, 1200, 1500, 2000]:
                await self._page.evaluate(f"window.scrollTo(0, {scroll_y})")
                await self._page.wait_for_timeout(1500)
            
            # 回到顶部
            await self._page.evaluate("window.scrollTo(0, 0)")
            await self._page.wait_for_timeout(2000)
            
            # 尝试多种选择器获取商品列表
            items = []
            
            # 2024-2025 新版页面选择器
            selectors_to_try = [
                # 新版卡片选择器
                "[class*='offer-card']",
                "[class*='offerCard']",
                "[class*='OfferCard']",
                "[class*='offer-item']",
                "[class*='offerItem']",
                # 搜索结果列表
                ".space-offer-card-box [class*='card']",
                ".offer-list [class*='item']",
                ".sm-offer-list [class*='item']",
                # 通用选择器
                "[data-offer-id]",
                "[data-spm*='offer']",
                # 链接选择器（最后尝试）
                "a[href*='detail.1688.com/offer']",
            ]
            
            for selector in selectors_to_try:
                items = await self._page.query_selector_all(selector)
                if items and len(items) > 0:
                    print(f"[1688] 使用选择器 '{selector}' 找到 {len(items)} 个商品")
                    break
            
            if not items:
                print("[1688] 未找到商品元素，尝试获取页面内容进行分析...")
            
            for i, item in enumerate(items[:50]):
                try:
                    product = await self._parse_search_item(item)
                    if product:
                        products.append(product)
                        img_status = "有图" if product.image_url else "无图"
                        print(f"[1688] 解析商品 {i+1}: {product.title[:30] if product.title else '无标题'}... 价格: {product.price} [{img_status}]")
                except Exception as e:
                    print(f"[1688] 解析商品 {i+1} 失败: {e}")
                    continue
            
            print(f"[1688] 共解析到 {len(products)} 个商品")
                    
        except Exception as e:
            if "timeout" in str(e).lower():
                if await self.check_anti_crawl():
                    raise AntiCrawlDetectedError(
                        "1688页面未正常加载，可能需要登录/验证码或被限制访问"
                    )
                # 不抛出异常，返回空列表
                pass
            else:
                raise CrawlerError(f"搜索失败: {e}")
        
        return products

    async def _parse_search_item(self, item) -> Optional[SourceProduct]:
        """解析搜索结果项"""
        try:
            # 获取商品链接
            product_url = None
            
            # 首先检查 item 本身是否是链接
            tag_name = await item.evaluate("el => el.tagName.toLowerCase()")
            if tag_name == "a":
                href = await item.get_attribute("href")
                if href and ("detail.1688.com" in href or "offer" in href):
                    product_url = href
            
            # 如果不是，查找子元素中的链接
            if not product_url:
                link_selectors = [
                    "a[href*='detail.1688.com']",
                    "a[href*='offer']",
                    "a[href*='1688.com']",
                    "a",  # 最后尝试任意链接
                ]
                for selector in link_selectors:
                    link_elem = await item.query_selector(selector)
                    if link_elem:
                        product_url = await link_elem.get_attribute("href")
                        if product_url and ("detail.1688.com" in product_url or "offer" in product_url):
                            break
                        product_url = None
            
            if product_url and not product_url.startswith("http"):
                product_url = "https:" + product_url
            
            # 放宽 URL 验证条件
            if not product_url or ("1688.com" not in product_url and "offer" not in product_url):
                return None
            
            # 获取标题 - 尝试多种方式
            title = ""
            # 方式1: 从 title 属性获取
            title_selectors = [
                "[class*='title']",
                "[class*='Title']",
                ".offer-title",
                ".title",
            ]
            for selector in title_selectors:
                title_elem = await item.query_selector(selector)
                if title_elem:
                    title = await title_elem.get_attribute("title") or ""
                    if not title:
                        title = await title_elem.inner_text()
                    if title and len(title.strip()) > 2:
                        title = title.strip()
                        break
            
            # 方式2: 从链接的 title 属性获取
            if not title:
                link_elem = await item.query_selector("a[title]")
                if link_elem:
                    title = await link_elem.get_attribute("title") or ""
            
            # 方式3: 从图片的 alt 属性获取
            if not title:
                img_elem = await item.query_selector("img[alt]")
                if img_elem:
                    title = await img_elem.get_attribute("alt") or ""
            
            # 获取价格 - 1688 价格结构
            price = 0.0
            price_selectors = [
                "[class*='price'] [class*='num']",
                "[class*='price'] [class*='int']",
                "[class*='Price'] [class*='Num']",
                "[class*='price']",
                "[class*='Price']",
                ".price",
                ".sm-offer-priceNum",
            ]
            for selector in price_selectors:
                price_elem = await item.query_selector(selector)
                if price_elem:
                    price_text = await price_elem.inner_text()
                    price = self._parse_price(price_text)
                    if price > 0:
                        break
            
            # 如果还是没有价格，尝试获取整个卡片的文本并提取价格
            if price == 0:
                try:
                    full_text = await item.inner_text()
                    # 查找价格模式：¥XX.XX 或 ￥XX.XX（必须有货币符号）
                    price_match = re.search(r'[¥￥]\s*(\d+\.?\d*)', full_text)
                    if price_match:
                        extracted_price = float(price_match.group(1))
                        # 过滤掉不合理的价格（年份等）
                        if extracted_price < 1000:
                            price = extracted_price
                except Exception:
                    pass
            
            # 获取销量
            sales = 0
            sales_selectors = [
                "[class*='sale']",
                "[class*='Sale']",
                "[class*='trade']",
                "[class*='Trade']",
                ".sale-num",
            ]
            for selector in sales_selectors:
                sales_elem = await item.query_selector(selector)
                if sales_elem:
                    sales_text = await sales_elem.inner_text()
                    sales = self._parse_sales(sales_text)
                    if sales > 0:
                        break
            
            # 获取店铺名
            shop_name = ""
            shop_selectors = [
                "[class*='company']",
                "[class*='Company']",
                "[class*='shop']",
                "[class*='Shop']",
                ".company-name",
            ]
            for selector in shop_selectors:
                shop_elem = await item.query_selector(selector)
                if shop_elem:
                    shop_name = await shop_elem.inner_text()
                    if shop_name and len(shop_name.strip()) > 0:
                        shop_name = shop_name.strip()
                        break
            
            # 获取图片 - 尝试多种方式，优先获取商品主图
            image_url = ""
            # 优先查找商品主图（通常在特定容器中）
            img_selectors = [
                # 商品主图容器
                "[class*='mainPic'] img",
                "[class*='MainPic'] img",
                "[class*='pic-box'] img",
                "[class*='PicBox'] img",
                "[class*='offer-img'] img",
                "[class*='OfferImg'] img",
                "[class*='product-img'] img",
                "[class*='ProductImg'] img",
                # 带有商品图片特征的 img（1688 使用 cbu01.alicdn.com）
                "img[src*='cbu01.alicdn.com'][src*='_']",
                "img[src*='img.alicdn.com'][src*='_']",
                "img[data-src*='cbu01.alicdn.com']",
                "img[data-src*='img.alicdn.com']",
                # 排除促销图的选择器
                "a[href*='detail.1688.com'] img",
                "a[href*='offer'] img",
            ]
            for selector in img_selectors:
                img_elem = await item.query_selector(selector)
                if img_elem:
                    # 尝试多种属性获取图片URL
                    image_url = (
                        await img_elem.get_attribute("src") or 
                        await img_elem.get_attribute("data-src") or 
                        await img_elem.get_attribute("data-lazy-src") or
                        await img_elem.get_attribute("data-original") or
                        ""
                    )
                    # 检查是否是有效的商品图片
                    if image_url and ("alicdn.com" in image_url or "taobaocdn.com" in image_url):
                        # 排除促销横幅图（通常很宽或包含特定关键词）
                        if "banner" not in image_url.lower() and "promo" not in image_url.lower():
                            break
                    image_url = ""
            
            # 如果上面没找到，尝试获取所有图片并选择最合适的
            if not image_url:
                all_imgs = await item.query_selector_all("img")
                for img_elem in all_imgs:
                    src = await img_elem.get_attribute("src") or await img_elem.get_attribute("data-src") or ""
                    if src and ("alicdn.com" in src or "taobaocdn.com" in src):
                        # 排除占位图和加载图
                        if "placeholder" in src or "loading" in src or len(src) < 20:
                            continue
                        # 检查图片尺寸参数，商品图通常有 _数字x数字 的格式
                        if "_" in src:
                            # 尝试检查是否有尺寸参数
                            parts = src.split("_")
                            if len(parts) > 1:
                                last_part = parts[-1].split(".")[0] if "." in parts[-1] else parts[-1]
                                if "x" in last_part.lower():
                                    image_url = src
                                    break
                        # 或者检查是否是商品详情图
                        if "/i" in src or "/img" in src or "offer" in src:
                            image_url = src
                            break
            
            if image_url and not image_url.startswith("http"):
                image_url = "https:" + image_url
            
            return SourceProduct(
                id=str(uuid.uuid4()),
                platform=self.platform,
                product_url=product_url or "",
                title=title.strip() if title else "",
                price=price,
                original_price=price,
                sales=sales,
                shop_name=shop_name.strip() if shop_name else "",
                shop_rating=0.0,
                image_url=image_url or "",
                specs=[],
                crawled_at=datetime.now(timezone.utc),
            )
        except Exception as e:
            print(f"[1688] _parse_search_item 异常: {e}")
            return None
    
    async def get_product_detail(self, url: str) -> SourceProduct:
        """获取1688商品详情"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        await self._navigate(url)
        await self._wait_for_interval()
        
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("1688反爬检测触发，请更换代理或稍后重试")
        
        try:
            # 等待页面加载
            await self._page.wait_for_load_state("networkidle", timeout=15000)
            
            # 获取标题
            title = ""
            title_selectors = [
                ".title-text",
                ".d-title",
                ".mod-detail-title h1",
                "h1[class*='title']",
                "[class*='title-text']",
            ]
            for selector in title_selectors:
                title_elem = await self._page.query_selector(selector)
                if title_elem:
                    title = await title_elem.inner_text()
                    if title:
                        break
            
            # 获取价格
            price = 0.0
            price_selectors = [
                ".price-text",
                ".d-price",
                ".mod-detail-price .value",
                "[class*='price'] [class*='num']",
                "[class*='price-num']",
            ]
            for selector in price_selectors:
                price_elem = await self._page.query_selector(selector)
                if price_elem:
                    price_text = await price_elem.inner_text()
                    price = self._parse_price(price_text)
                    if price > 0:
                        break
            
            # 获取原价
            original_price = price
            
            # 获取成交量
            sales = 0
            sales_selectors = [
                ".trade-num",
                ".d-trade",
                "[class*='trade']",
                "[class*='sale']",
            ]
            for selector in sales_selectors:
                sales_elem = await self._page.query_selector(selector)
                if sales_elem:
                    sales_text = await sales_elem.inner_text()
                    sales = self._parse_sales(sales_text)
                    if sales > 0:
                        break
            
            # 获取店铺信息
            shop_name = ""
            shop_selectors = [
                ".company-name",
                ".d-company",
                "[class*='company'] a",
                "[class*='shop-name']",
            ]
            for selector in shop_selectors:
                shop_elem = await self._page.query_selector(selector)
                if shop_elem:
                    shop_name = await shop_elem.inner_text()
                    if shop_name:
                        break
            
            # 获取图片
            image_url = ""
            img_selectors = [
                ".detail-gallery-img img",
                ".d-img img",
                "[class*='gallery'] img",
                "[class*='main-image'] img",
            ]
            for selector in img_selectors:
                img_elem = await self._page.query_selector(selector)
                if img_elem:
                    image_url = await img_elem.get_attribute("src") or ""
                    if image_url:
                        break
            
            if image_url and not image_url.startswith("http"):
                image_url = "https:" + image_url
            
            # 获取规格
            specs = await self._parse_specs()
            
            return SourceProduct(
                id=str(uuid.uuid4()),
                platform=self.platform,
                product_url=url,
                title=title.strip() if title else "",
                price=price,
                original_price=original_price,
                sales=sales,
                shop_name=shop_name.strip() if shop_name else "",
                shop_rating=0.0,
                image_url=image_url or "",
                specs=specs,
                crawled_at=datetime.now(timezone.utc),
            )
            
        except Exception as e:
            if "timeout" in str(e).lower():
                if await self.check_anti_crawl():
                    raise AntiCrawlDetectedError(
                        "1688详情页未正常加载，可能需要登录/验证码"
                    )
                raise PageStructureChangedError("1688商品详情页加载失败")
            raise CrawlerError(f"获取商品详情失败: {e}")
    
    async def _parse_specs(self) -> list[ProductSpec]:
        """解析商品规格"""
        specs = []
        try:
            spec_selectors = [
                ".sku-item",
                ".d-sku-item",
                "[class*='sku-prop']",
                "[class*='spec-item']",
            ]
            
            for selector in spec_selectors:
                spec_items = await self._page.query_selector_all(selector)
                if spec_items:
                    for item in spec_items:
                        name_elem = await item.query_selector(
                            "[class*='title'], [class*='name']"
                        )
                        name = await name_elem.inner_text() if name_elem else ""
                        
                        values = await item.query_selector_all(
                            "[class*='value'], [class*='item']"
                        )
                        
                        for value_elem in values:
                            value = await value_elem.inner_text()
                            if name and value:
                                specs.append(ProductSpec(name=name.strip(), value=value.strip()))
                    break
                        
        except Exception:
            pass
        
        return specs

    async def _set_price_filter(self, min_price: Optional[float], max_price: Optional[float]) -> None:
        """在页面上设置价格范围筛选
        
        1688 的价格筛选在筛选栏的"价格"区域，需要注意区分"价格"和"店铺商品数"的输入框
        
        Args:
            min_price: 最低价格
            max_price: 最高价格
        """
        if not self._page:
            return
        
        try:
            print(f"[1688] 设置价格范围: {min_price} - {max_price}")
            
            # 等待筛选区域加载
            await self._page.wait_for_timeout(2000)
            
            min_input = None
            max_input = None
            min_filled = False
            max_filled = False
            
            # 1688 价格筛选 - 需要找到正确的价格输入框（不是"店铺商品数"）
            # 方法1: 通过 placeholder 查找，必须包含"¥"或"价"，排除"数量"相关的输入框
            all_inputs = await self._page.query_selector_all("input")
            
            for inp in all_inputs:
                # 如果已经找到两个输入框，停止搜索
                if min_input and max_input:
                    break
                try:
                    placeholder = await inp.get_attribute("placeholder") or ""
                    inp_type = await inp.get_attribute("type") or ""
                    # 跳过搜索框和隐藏输入
                    if inp_type in ["hidden", "submit", "button", "checkbox", "radio"]:
                        continue
                    if "搜索" in placeholder or "search" in placeholder.lower():
                        continue
                    # 排除"数量"相关的输入框
                    if "数量" in placeholder:
                        continue
                    # 1688 价格输入框的 placeholder 必须包含"价"字: "¥ 最低价" 或 "¥ 最高价"
                    # 严格匹配：必须包含"价"字，避免匹配到其他"最低"/"最高"输入框
                    if "最低价" in placeholder and not min_input:
                        min_input = inp
                        print(f"[1688] 找到最低价输入框 (placeholder: {placeholder})")
                    elif "最高价" in placeholder and not max_input:
                        max_input = inp
                        print(f"[1688] 找到最高价输入框 (placeholder: {placeholder})")
                except Exception:
                    continue
            
            # 方法2: 如果没找到，尝试通过"价格"标签附近查找
            if not min_input or not max_input:
                # 查找包含"价格"文本的筛选区域
                price_label_selectors = [
                    "span:has-text('价格')",
                    "div:has-text('价格')",
                    "label:has-text('价格')",
                ]
                
                for label_selector in price_label_selectors:
                    try:
                        price_labels = await self._page.query_selector_all(label_selector)
                        for price_label in price_labels:
                            # 获取价格标签的父元素
                            parent = await price_label.evaluate_handle("el => el.parentElement")
                            if parent:
                                # 在父元素中查找输入框
                                inputs = await parent.query_selector_all("input")
                                if len(inputs) >= 2:
                                    # 检查这些输入框的 placeholder 是否包含"数量"
                                    valid_inputs = []
                                    for inp in inputs:
                                        placeholder = await inp.get_attribute("placeholder") or ""
                                        if "数量" not in placeholder:
                                            valid_inputs.append(inp)
                                    if len(valid_inputs) >= 2:
                                        if not min_input:
                                            min_input = valid_inputs[0]
                                        if not max_input:
                                            max_input = valid_inputs[1]
                                        print(f"[1688] 在'价格'标签附近找到价格输入框")
                                        break
                    except Exception:
                        continue
                    if min_input and max_input:
                        break
            
            # 填写最低价
            if min_price is not None and min_input:
                try:
                    await min_input.scroll_into_view_if_needed()
                    await self._page.wait_for_timeout(300)
                    await min_input.click()
                    await self._page.wait_for_timeout(200)
                    await min_input.fill("")
                    await min_input.type(str(int(min_price)), delay=80)
                    min_filled = True
                    print(f"[1688] 已填写最低价: {min_price}")
                except Exception as e:
                    print(f"[1688] 填写最低价失败: {e}")
            
            # 填写最高价
            if max_price is not None and max_input:
                try:
                    await max_input.scroll_into_view_if_needed()
                    await self._page.wait_for_timeout(300)
                    await max_input.click()
                    await self._page.wait_for_timeout(200)
                    await max_input.fill("")
                    await max_input.type(str(int(max_price)), delay=80)
                    max_filled = True
                    print(f"[1688] 已填写最高价: {max_price}")
                except Exception as e:
                    print(f"[1688] 填写最高价失败: {e}")
            
            # 如果成功填写了价格，尝试应用筛选
            if min_filled or max_filled:
                await self._page.wait_for_timeout(500)
                
                # 尝试点击确定按钮来应用筛选
                confirm_clicked = False
                confirm_selectors = [
                    # 1688 常见的确认按钮（蓝色"确定"按钮）
                    "button:has-text('确定')",
                    "span:has-text('确定')",
                    "a:has-text('确定')",
                    "div:has-text('确定')",
                    "[class*='confirm']",
                    "[class*='Confirm']",
                    "[class*='submit']",
                    "[class*='Submit']",
                ]
                
                for selector in confirm_selectors:
                    try:
                        confirm_btns = await self._page.query_selector_all(selector)
                        for confirm_btn in confirm_btns:
                            is_visible = await confirm_btn.is_visible()
                            if is_visible:
                                # 检查按钮文本是否确实是"确定"
                                btn_text = await confirm_btn.inner_text()
                                if "确定" in btn_text or "确认" in btn_text:
                                    await confirm_btn.click()
                                    print(f"[1688] 已点击确认按钮应用价格筛选 ({selector})")
                                    confirm_clicked = True
                                    # 等待页面重新加载
                                    await self._page.wait_for_load_state("networkidle", timeout=15000)
                                    break
                        if confirm_clicked:
                            break
                    except Exception:
                        continue
                
                # 如果没有找到确认按钮，尝试按回车键
                if not confirm_clicked:
                    try:
                        # 确保焦点在最后一个输入框上
                        if max_input and max_filled:
                            await max_input.click()
                        elif min_input and min_filled:
                            await min_input.click()
                        await self._page.wait_for_timeout(200)
                        await self._page.keyboard.press("Enter")
                        print("[1688] 已按回车键应用价格筛选")
                        # 等待页面重新加载
                        await self._page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception as e:
                        print(f"[1688] 按回车键失败: {e}")
                
                # 等待筛选结果加载完成
                await self._page.wait_for_timeout(3000)
            else:
                print("[1688] 未找到价格输入框，跳过页面价格筛选（将使用后置过滤）")
                
        except Exception as e:
            print(f"[1688] 设置价格筛选失败: {e}")
