# -*- coding: utf-8 -*-
"""淘宝爬虫实现"""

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


class TaobaoCrawler(BaseCrawler):
    """淘宝爬虫"""
    
    @property
    def platform(self) -> SourcePlatform:
        return SourcePlatform.TAOBAO
    
    @property
    def base_url(self) -> str:
        return "https://www.taobao.com"
    
    @property
    def search_url(self) -> str:
        return "https://s.taobao.com/search"
    
    async def check_anti_crawl(self) -> bool:
        """检查是否触发反爬"""
        if not self._page:
            return False

        url = self._page.url
        url_indicators = [
            "punish",
            "captcha",
            "verify",
            "sec.taobao.com",
            "aq.taobao.com",
            "login.taobao.com",
            "passport.taobao.com",
            "login.tmall.com",
        ]
        if any(indicator in url for indicator in url_indicators):
            return True

        selectors = [
            "#nocaptcha",
            ".nc-container",
            "iframe[src*='captcha']",
            "iframe[src*='verify']",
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
        ]
        return any(indicator in body_text for indicator in text_indicators)
    
    async def search(self, keyword: str, **kwargs) -> list[SourceProduct]:
        """搜索淘宝商品"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        # 构建搜索URL
        encoded_keyword = quote(keyword, encoding='utf-8')
        search_url = f"{self.search_url}?q={encoded_keyword}"
        
        # 添加排序参数
        sort_by = kwargs.get("sort_by", "price")
        if sort_by == "price":
            search_url += "&sort=price-asc"
        elif sort_by == "sales":
            search_url += "&sort=sale-desc"
        
        # 获取价格范围参数
        min_price = kwargs.get("min_price")
        max_price = kwargs.get("max_price")
        
        await self._navigate(search_url)
        await self._wait_for_interval()
        
        # 检查反爬
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("淘宝反爬检测触发，请更换代理或稍后重试")
        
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
            # 2024-2025 新版淘宝页面选择器
            selectors_to_try = [
                # 新版卡片选择器
                "[class*='Card--doubleCardWrapper']",
                "[class*='doubleCardWrapper']",
                "[class*='card--doubleCard']",
                "[class*='ContentInner'] [class*='Card']",
                # 搜索结果容器
                ".Content--contentInner--QVTcU0M [class*='Card']",
                ".tbpc-col [class*='Card']",
                # 旧版选择器
                ".items .item",
                ".m-itemlist .item",
                ".J_MouserOn498 .item",
                # 通用选择器
                "[data-nid]",
                "[data-item-id]",
                # 链接选择器（最后尝试）
                "a[href*='item.taobao.com/item']",
                "a[href*='detail.tmall.com/item']",
            ]
            
            for selector in selectors_to_try:
                items = await self._page.query_selector_all(selector)
                if items and len(items) > 0:
                    print(f"[淘宝] 使用选择器 '{selector}' 找到 {len(items)} 个商品")
                    break
            
            if not items:
                print("[淘宝] 未找到商品元素，尝试获取页面内容进行分析...")
            
            for i, item in enumerate(items[:50]):
                try:
                    product = await self._parse_search_item(item)
                    if product:
                        products.append(product)
                        img_status = "有图" if product.image_url else "无图"
                        print(f"[淘宝] 解析商品 {i+1}: {product.title[:30] if product.title else '无标题'}... 价格: {product.price} [{img_status}]")
                except Exception as e:
                    print(f"[淘宝] 解析商品 {i+1} 失败: {e}")
                    continue
            
            print(f"[淘宝] 共解析到 {len(products)} 个商品")
                    
        except Exception as e:
            if "timeout" in str(e).lower():
                if await self.check_anti_crawl():
                    raise AntiCrawlDetectedError(
                        "淘宝页面未正常加载，可能需要登录/验证码"
                    )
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
                if href and ("item.taobao.com" in href or "detail.tmall.com" in href):
                    product_url = href
            
            # 如果不是，查找子元素中的链接
            if not product_url:
                link_selectors = [
                    "a[href*='item.taobao.com']",
                    "a[href*='detail.tmall.com']",
                    "a[href*='click.simba']",
                    "a[href*='taobao.com']",
                    "a[href*='tmall.com']",
                ]
                for selector in link_selectors:
                    link_elem = await item.query_selector(selector)
                    if link_elem:
                        product_url = await link_elem.get_attribute("href")
                        if product_url:
                            break
            
            if product_url and not product_url.startswith("http"):
                product_url = "https:" + product_url
            
            if not product_url:
                return None
            
            # 获取标题 - 尝试多种方式
            title = ""
            title_selectors = [
                "[class*='title']",
                "[class*='Title']",
                ".title",
                ".row-2",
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
            
            # 获取价格 - 淘宝新版页面价格结构复杂
            price = 0.0
            price_selectors = [
                "[class*='priceInt']",  # 新版价格整数部分
                "[class*='Price--priceInt']",
                "[class*='price'] [class*='int']",
                "[class*='price'] [class*='num']",
                "[class*='Price'] [class*='Int']",
                "[class*='price']",
                "[class*='Price']",
                ".price",
                ".g_price",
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
                "[class*='sales']",
                "[class*='Sales']",
                "[class*='deal']",
                "[class*='Deal']",
                ".deal-cnt",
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
                "[class*='shop']",
                "[class*='Shop']",
                ".shop",
                ".shopname",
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
                "[class*='item-pic'] img",
                "[class*='ItemPic'] img",
                "[class*='product-img'] img",
                "[class*='ProductImg'] img",
                # 带有商品图片特征的 img
                "img[src*='img.alicdn.com'][src*='_']",
                "img[src*='gw.alicdn.com'][src*='_']",
                "img[data-src*='img.alicdn.com']",
                "img[data-src*='gw.alicdn.com']",
                # 排除促销图的选择器
                "a[href*='item.taobao.com'] img",
                "a[href*='detail.tmall.com'] img",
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
                    # 检查是否是有效的商品图片（包含尺寸参数如 _200x200）
                    if image_url and ("alicdn.com" in image_url):
                        # 排除促销横幅图（通常很宽或包含特定关键词）
                        if "banner" not in image_url.lower() and "promo" not in image_url.lower():
                            break
                    image_url = ""
            
            # 如果上面没找到，尝试获取所有图片并选择最合适的
            if not image_url:
                all_imgs = await item.query_selector_all("img")
                for img_elem in all_imgs:
                    src = await img_elem.get_attribute("src") or await img_elem.get_attribute("data-src") or ""
                    if src and "alicdn.com" in src:
                        # 检查图片尺寸参数，商品图通常有 _数字x数字 的格式
                        if "_" in src and ("x" in src.split("_")[-1].split(".")[0] if "." in src else False):
                            image_url = src
                            break
                        # 或者检查是否是商品详情图
                        if "/i" in src or "/img" in src:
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
            print(f"[淘宝] _parse_search_item 异常: {e}")
            return None
    
    async def get_product_detail(self, url: str) -> SourceProduct:
        """获取淘宝商品详情"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        await self._navigate(url)
        await self._wait_for_interval()
        
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("淘宝反爬检测触发，请更换代理或稍后重试")
        
        try:
            # 等待页面加载
            await self._page.wait_for_load_state("networkidle", timeout=15000)
            
            # 获取标题
            title = ""
            title_selectors = [
                "[class*='mainTitle']",
                "[class*='ItemHeader'] [class*='title']",
                "#J_Title .tb-main-title",
                ".tb-main-title",
                "h1[class*='title']",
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
                "[class*='priceText']",
                "[class*='Price'] [class*='text']",
                "#J_PromoPriceNum",
                ".tb-rmb-num",
                "[class*='price']",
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
            
            # 获取销量
            sales = 0
            sales_selectors = [
                "[class*='salesDesc']",
                "[class*='Sales']",
                ".tb-sell-counter",
                "[class*='deal']",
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
                "[class*='ShopHeader'] [class*='title']",
                ".tb-shop-name a",
                ".shop-name",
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
                "[class*='PicGallery'] img",
                "[class*='mainPic'] img",
                "#J_ImgBooth",
                ".tb-pic img",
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
                        "淘宝详情页未正常加载，可能需要登录/验证码"
                    )
                raise PageStructureChangedError("淘宝商品详情页加载失败")
            raise CrawlerError(f"获取商品详情失败: {e}")
    
    async def _parse_specs(self) -> list[ProductSpec]:
        """解析商品规格"""
        specs = []
        try:
            spec_selectors = [
                "[class*='SkuContent'] [class*='skuItem']",
                "[class*='sku-item']",
                ".tb-sku .tb-prop",
            ]
            
            for selector in spec_selectors:
                spec_items = await self._page.query_selector_all(selector)
                if spec_items:
                    for item in spec_items:
                        name_elem = await item.query_selector(
                            "[class*='title'], [class*='name'], .tb-property-type"
                        )
                        name = await name_elem.inner_text() if name_elem else ""
                        
                        values = await item.query_selector_all(
                            "[class*='value'], [class*='item'], .tb-property-value li"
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
        
        淘宝新版页面需要鼠标悬停到"区间"按钮上才会显示价格输入框下拉框，
        然后填写价格，最后点击"确定"按钮
        
        Args:
            min_price: 最低价格
            max_price: 最高价格
        """
        if not self._page:
            return
        
        try:
            print(f"[淘宝] 设置价格范围: {min_price} - {max_price}")
            
            # 等待筛选区域加载
            await self._page.wait_for_timeout(2000)
            
            # 淘宝新版页面：需要鼠标悬停到"区间"按钮上才会显示价格输入框
            # 查找"区间"按钮并悬停
            interval_element = None
            interval_selectors = [
                # 淘宝筛选栏的"区间"按钮
                "span:has-text('区间')",
                "div:has-text('区间')",
                "a:has-text('区间')",
            ]
            
            for selector in interval_selectors:
                try:
                    interval_btns = await self._page.query_selector_all(selector)
                    for interval_btn in interval_btns:
                        is_visible = await interval_btn.is_visible()
                        if is_visible:
                            # 获取按钮文本，确保是"区间"按钮
                            btn_text = await interval_btn.inner_text()
                            if "区间" in btn_text and len(btn_text.strip()) < 10:
                                interval_element = interval_btn
                                # 鼠标悬停到按钮上
                                await interval_btn.hover()
                                print(f"[淘宝] 已悬停到'区间'按钮上 ({selector})")
                                await self._page.wait_for_timeout(1000)
                                break
                    if interval_element:
                        break
                except Exception:
                    continue
            
            if not interval_element:
                print("[淘宝] 未找到'区间'按钮，跳过页面价格筛选")
                return
            
            min_filled = False
            max_filled = False
            
            # 等待下拉框出现
            await self._page.wait_for_timeout(1000)
            
            # 辅助函数：查找价格输入框
            async def find_price_inputs():
                """查找价格输入框，返回 (min_input, max_input)"""
                inputs_found = []
                
                # 方法1: 通过 placeholder 精确定位
                min_inp = await self._page.query_selector("input[placeholder*='最低']")
                max_inp = await self._page.query_selector("input[placeholder*='最高']")
                
                if min_inp and max_inp:
                    return min_inp, max_inp
                
                # 方法2: 查找所有可见的输入框，排除搜索框
                all_inputs = await self._page.query_selector_all("input")
                for inp in all_inputs:
                    try:
                        is_visible = await inp.is_visible()
                        if not is_visible:
                            continue
                        placeholder = await inp.get_attribute("placeholder") or ""
                        inp_type = await inp.get_attribute("type") or ""
                        if inp_type in ["hidden", "submit", "button", "checkbox", "radio", "search"]:
                            continue
                        if "搜索" in placeholder or "search" in placeholder.lower() or "关键" in placeholder:
                            continue
                        # 检查位置，排除顶部搜索框
                        box = await inp.bounding_box()
                        if box and box['y'] > 100 and box['y'] < 600:
                            inputs_found.append((inp, box['x'], placeholder))
                    except Exception:
                        continue
                
                # 按 x 坐标排序（左边是最低价，右边是最高价）
                inputs_found.sort(key=lambda x: x[1])
                
                if len(inputs_found) >= 2:
                    return inputs_found[0][0], inputs_found[1][0]
                elif len(inputs_found) == 1:
                    return inputs_found[0][0], None
                return None, None
            
            # 填写最低价
            if min_price is not None:
                try:
                    min_input, _ = await find_price_inputs()
                    
                    if min_input:
                        await min_input.click()
                        await self._page.wait_for_timeout(200)
                        # 清空现有内容
                        await self._page.keyboard.press("Control+a")
                        await self._page.wait_for_timeout(100)
                        # 输入价格
                        await self._page.keyboard.type(str(int(min_price)), delay=50)
                        min_filled = True
                        print(f"[淘宝] 已填写最低价: {min_price}")
                        await self._page.wait_for_timeout(500)
                    else:
                        print(f"[淘宝] 未找到最低价输入框")
                except Exception as e:
                    print(f"[淘宝] 填写最低价失败: {e}")
            
            # 填写最高价 - 重新查找输入框（因为DOM可能已变化）
            if max_price is not None:
                try:
                    await self._page.wait_for_timeout(500)
                    
                    # 重新查找输入框
                    _, max_input = await find_price_inputs()
                    
                    if max_input:
                        await max_input.click()
                        await self._page.wait_for_timeout(200)
                        # 清空现有内容
                        await self._page.keyboard.press("Control+a")
                        await self._page.wait_for_timeout(100)
                        # 输入价格
                        await self._page.keyboard.type(str(int(max_price)), delay=50)
                        max_filled = True
                        print(f"[淘宝] 已填写最高价: {max_price}")
                    else:
                        print(f"[淘宝] 未找到最高价输入框")
                except Exception as e:
                    print(f"[淘宝] 填写最高价失败: {e}")
            
            # 如果成功填写了价格，尝试应用筛选
            if min_filled or max_filled:
                await self._page.wait_for_timeout(500)
                
                # 尝试点击确定按钮来应用筛选（橙色"确定"按钮）
                # 从截图看，确定按钮在下拉框底部，是橙色背景的按钮
                confirm_clicked = False
                
                # 方法1: 直接通过文本和样式查找橙色确定按钮
                try:
                    # 淘宝的确定按钮通常有特定的class，尝试多种选择器
                    confirm_selectors = [
                        # 按钮类型
                        "button:has-text('确定')",
                        # span/div 包装的按钮
                        "[class*='confirm']:has-text('确定')",
                        "[class*='Confirm']:has-text('确定')",
                        "[class*='submit']:has-text('确定')",
                        "[class*='Submit']:has-text('确定')",
                        "[class*='btn']:has-text('确定')",
                        "[class*='Btn']:has-text('确定')",
                        # 通用文本选择器
                        "span:has-text('确定')",
                        "div:has-text('确定')",
                    ]
                    
                    for selector in confirm_selectors:
                        if confirm_clicked:
                            break
                        try:
                            confirm_btns = await self._page.query_selector_all(selector)
                            for confirm_btn in confirm_btns:
                                try:
                                    is_visible = await confirm_btn.is_visible()
                                    if not is_visible:
                                        continue
                                    # 检查按钮文本是否确实是"确定"（不是包含确定的长文本）
                                    btn_text = await confirm_btn.inner_text()
                                    if btn_text.strip() != "确定":
                                        continue
                                    # 检查按钮位置，应该在页面中间偏上（下拉框区域，不是页面底部）
                                    box = await confirm_btn.bounding_box()
                                    if box and box['y'] > 80 and box['y'] < 800:
                                        # 检查按钮宽度，确定按钮通常有一定宽度
                                        if box['width'] > 50:
                                            await confirm_btn.click()
                                            print(f"[淘宝] 已点击确认按钮应用价格筛选 (selector={selector}, y={box['y']}, width={box['width']})")
                                            confirm_clicked = True
                                            # 等待页面重新加载
                                            await self._page.wait_for_load_state("networkidle", timeout=15000)
                                            break
                                except Exception:
                                    continue
                        except Exception:
                            continue
                except Exception as e:
                    print(f"[淘宝] 查找确定按钮失败: {e}")
                
                if not confirm_clicked:
                    # 方法2: 使用 JavaScript 查找并点击
                    try:
                        clicked = await self._page.evaluate("""
                            () => {
                                // 查找所有包含"确定"文本的元素
                                const elements = document.querySelectorAll('button, span, div, a');
                                for (const el of elements) {
                                    if (el.innerText.trim() === '确定') {
                                        const rect = el.getBoundingClientRect();
                                        // 确保元素可见且在合理位置
                                        if (rect.width > 50 && rect.height > 20 && rect.top > 80 && rect.top < 800) {
                                            el.click();
                                            return true;
                                        }
                                    }
                                }
                                return false;
                            }
                        """)
                        if clicked:
                            print("[淘宝] 已通过JavaScript点击确认按钮")
                            confirm_clicked = True
                            await self._page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception as e:
                        print(f"[淘宝] JavaScript点击失败: {e}")
                
                if not confirm_clicked:
                    print("[淘宝] 未能点击确认按钮，价格筛选可能未生效")
                
                # 等待筛选结果加载完成
                await self._page.wait_for_timeout(3000)
            else:
                print("[淘宝] 未找到价格输入框，跳过页面价格筛选（将使用后置过滤）")
                
        except Exception as e:
            print(f"[淘宝] 设置价格筛选失败: {e}")
