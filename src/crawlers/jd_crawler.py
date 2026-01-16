# -*- coding: utf-8 -*-
"""京东爬虫实现"""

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


class JDCrawler(BaseCrawler):
    """京东爬虫"""
    
    @property
    def platform(self) -> SourcePlatform:
        return SourcePlatform.JD
    
    @property
    def base_url(self) -> str:
        return "https://www.jd.com"
    
    @property
    def search_url(self) -> str:
        return "https://search.jd.com/Search"
    
    async def check_anti_crawl(self) -> bool:
        """检查是否触发反爬"""
        if not self._page:
            return False

        url = self._page.url
        url_indicators = [
            "captcha",
            "verify",
            "passport.jd.com",
            "plogin.m.jd.com",
        ]
        if any(indicator in url for indicator in url_indicators):
            return True

        selectors = [
            "#JDJRV-wrap",
            ".JDJRV-wrap",
            "iframe[src*='captcha']",
            "input[name='authcode']",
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
            "访问过于频繁",
        ]
        return any(indicator in body_text for indicator in text_indicators)
    
    async def search(self, keyword: str, **kwargs) -> list[SourceProduct]:
        """搜索京东商品"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        # 构建搜索URL - 确保使用 UTF-8 编码
        encoded_keyword = quote(keyword, encoding='utf-8')
        search_url = f"{self.search_url}?keyword={encoded_keyword}&enc=utf-8"
        
        # 添加排序参数
        sort_by = kwargs.get("sort_by", "price")
        if sort_by == "price":
            search_url += "&psort=1"  # 价格升序
        elif sort_by == "sales":
            search_url += "&psort=3"  # 销量降序
        
        # 获取价格范围参数
        min_price = kwargs.get("min_price")
        max_price = kwargs.get("max_price")
        
        await self._navigate(search_url)
        await self._wait_for_interval()
        
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("京东反爬检测触发，请更换代理或稍后重试")
        
        products = []
        
        try:
            # 等待商品列表加载
            await self._page.wait_for_selector(
                "#J_goodsList, .gl-warp, .goods-list-v2",
                timeout=20000
            )
            
            # 在页面上设置价格范围筛选
            if min_price is not None or max_price is not None:
                await self._set_price_filter(min_price, max_price)
            
            # 滚动页面加载更多商品
            await self._page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await self._wait_for_interval()
            
            # 获取商品列表
            items = await self._page.query_selector_all(
                "#J_goodsList .gl-item, .gl-warp .gl-item, .goods-list-v2 .gl-item"
            )
            
            for item in items[:50]:
                try:
                    product = await self._parse_search_item(item)
                    if product:
                        products.append(product)
                except Exception:
                    continue
                    
        except Exception as e:
            if "timeout" in str(e).lower():
                if await self.check_anti_crawl():
                    raise AntiCrawlDetectedError(
                        "京东页面未正常加载，可能需要登录/验证码或被限制访问，请配置代理或 Cookies 后重试"
                    )
                raise PageStructureChangedError("京东页面结构可能已变化或加载失败")
            raise CrawlerError(f"搜索失败: {e}")
        
        return products
    
    async def _parse_search_item(self, item) -> Optional[SourceProduct]:
        """解析搜索结果项"""
        try:
            # 获取商品ID和链接
            sku_id = await item.get_attribute("data-sku")
            if not sku_id:
                link_elem = await item.query_selector("a[href*='item.jd.com']")
                if link_elem:
                    href = await link_elem.get_attribute("href")
                    if href:
                        sku_id = href.split("/")[-1].replace(".html", "")
            
            product_url = f"https://item.jd.com/{sku_id}.html" if sku_id else ""
            
            # 获取标题
            title_elem = await item.query_selector(
                ".p-name a em, .p-name-type-2 a em, .gl-i-wrap .p-name em"
            )
            title = await title_elem.inner_text() if title_elem else ""
            
            # 获取价格
            price_elem = await item.query_selector(
                ".p-price strong i, .p-price i, .gl-i-wrap .p-price i"
            )
            price_text = await price_elem.inner_text() if price_elem else "0"
            price = self._parse_price(price_text)
            
            # 获取评论数（作为销量参考）
            comment_elem = await item.query_selector(
                ".p-commit strong a, .p-commit a, .gl-i-wrap .p-commit a"
            )
            comment_text = await comment_elem.inner_text() if comment_elem else "0"
            sales = self._parse_sales(comment_text.replace("条评价", "").replace("+", ""))
            
            # 获取店铺名
            shop_elem = await item.query_selector(
                ".p-shop a, .p-shopnum a, .gl-i-wrap .p-shop a"
            )
            shop_name = await shop_elem.inner_text() if shop_elem else ""
            
            # 获取图片
            img_elem = await item.query_selector(".p-img img, .gl-i-wrap .p-img img")
            image_url = await img_elem.get_attribute("data-lazy-img") if img_elem else ""
            if not image_url:
                image_url = await img_elem.get_attribute("src") if img_elem else ""
            if image_url and not image_url.startswith("http"):
                image_url = "https:" + image_url
            
            return SourceProduct(
                id=str(uuid.uuid4()),
                platform=self.platform,
                product_url=product_url,
                title=title.strip(),
                price=price,
                original_price=price,
                sales=sales,
                shop_name=shop_name.strip(),
                shop_rating=0.0,
                image_url=image_url or "",
                specs=[],
                crawled_at=datetime.now(timezone.utc),
            )
        except Exception:
            return None
    
    async def get_product_detail(self, url: str) -> SourceProduct:
        """获取京东商品详情"""
        if not self._page:
            raise CrawlerError("Browser not initialized")
        
        await self._navigate(url)
        await self._wait_for_interval()
        
        if await self.check_anti_crawl():
            await self.wait_for_manual_verification()
        if await self.check_anti_crawl():
            raise AntiCrawlDetectedError("京东反爬检测触发，请更换代理或稍后重试")
        
        try:
            # 等待页面加载
            await self._page.wait_for_selector(
                ".sku-name, .itemInfo-wrap .sku-name, #name h1",
                timeout=20000
            )
            
            # 获取标题
            title_elem = await self._page.query_selector(
                ".sku-name, .itemInfo-wrap .sku-name, #name h1"
            )
            title = await title_elem.inner_text() if title_elem else ""
            
            # 获取价格
            price_elem = await self._page.query_selector(
                ".p-price .price, .summary-price-wrap .price, #jd-price"
            )
            price_text = await price_elem.inner_text() if price_elem else "0"
            price = self._parse_price(price_text)
            
            # 获取原价
            original_price_elem = await self._page.query_selector(
                ".p-price .o-price, .summary-price-wrap .o-price"
            )
            original_price_text = await original_price_elem.inner_text() if original_price_elem else price_text
            original_price = self._parse_price(original_price_text)
            
            # 获取评论数
            comment_elem = await self._page.query_selector(
                "#comment-count a, .comment-count a"
            )
            comment_text = await comment_elem.inner_text() if comment_elem else "0"
            sales = self._parse_sales(comment_text.replace("条评价", "").replace("+", ""))
            
            # 获取店铺信息
            shop_elem = await self._page.query_selector(
                ".J-hove-wrap .name a, .shop-name a, #popbox .name a"
            )
            shop_name = await shop_elem.inner_text() if shop_elem else ""
            
            # 获取店铺评分
            rating_elem = await self._page.query_selector(
                ".score-count, .shop-score"
            )
            rating_text = await rating_elem.inner_text() if rating_elem else "0"
            try:
                shop_rating = float(rating_text)
            except ValueError:
                shop_rating = 0.0
            
            # 获取图片
            img_elem = await self._page.query_selector(
                "#spec-img, .preview-wrap img, #preview img"
            )
            image_url = await img_elem.get_attribute("src") if img_elem else ""
            if image_url and not image_url.startswith("http"):
                image_url = "https:" + image_url
            
            # 获取规格
            specs = await self._parse_specs()
            
            return SourceProduct(
                id=str(uuid.uuid4()),
                platform=self.platform,
                product_url=url,
                title=title.strip(),
                price=price,
                original_price=original_price or price,
                sales=sales,
                shop_name=shop_name.strip(),
                shop_rating=shop_rating,
                image_url=image_url or "",
                specs=specs,
                crawled_at=datetime.now(timezone.utc),
            )
            
        except Exception as e:
            if "timeout" in str(e).lower():
                if await self.check_anti_crawl():
                    raise AntiCrawlDetectedError(
                        "京东详情页未正常加载，可能需要登录/验证码或被限制访问，请配置代理或 Cookies 后重试"
                    )
                raise PageStructureChangedError("京东商品详情页结构可能已变化或加载失败")
            raise CrawlerError(f"获取商品详情失败: {e}")
    
    async def _parse_specs(self) -> list[ProductSpec]:
        """解析商品规格"""
        specs = []
        try:
            spec_items = await self._page.query_selector_all(
                "#choose-attrs .item, .summary-wrap .li"
            )
            
            for item in spec_items:
                name_elem = await item.query_selector(
                    ".dt, .item-name"
                )
                name = await name_elem.inner_text() if name_elem else ""
                
                values = await item.query_selector_all(
                    ".dd a, .item-value a"
                )
                
                for value_elem in values:
                    value = await value_elem.inner_text()
                    if name and value:
                        specs.append(ProductSpec(name=name.strip().rstrip(":"), value=value.strip()))
                        
        except Exception:
            pass
        
        return specs

    async def _set_price_filter(self, min_price: Optional[float], max_price: Optional[float]) -> None:
        """在页面上设置价格范围筛选
        
        Args:
            min_price: 最低价格
            max_price: 最高价格
        """
        if not self._page:
            return
        
        try:
            print(f"[京东] 设置价格范围: {min_price} - {max_price}")
            
            # 等待筛选区域加载
            await self._page.wait_for_timeout(3000)
            
            min_input = None
            max_input = None
            min_filled = False
            max_filled = False
            
            # 京东价格筛选 - 尝试找到价格输入框
            # 方法1: 通过 placeholder 查找
            all_inputs = await self._page.query_selector_all("input")
            for inp in all_inputs:
                try:
                    placeholder = await inp.get_attribute("placeholder") or ""
                    inp_type = await inp.get_attribute("type") or ""
                    # 跳过搜索框和隐藏输入
                    if inp_type in ["hidden", "submit", "button", "checkbox", "radio"]:
                        continue
                    if "搜索" in placeholder or "search" in placeholder.lower():
                        continue
                    # 京东价格输入框的 placeholder
                    if "最低" in placeholder:
                        min_input = inp
                        print(f"[京东] 找到最低价输入框 (placeholder: {placeholder})")
                    elif "最高" in placeholder:
                        max_input = inp
                        print(f"[京东] 找到最高价输入框 (placeholder: {placeholder})")
                except Exception:
                    continue
            
            # 方法2: 通过父元素 class 查找价格区域的输入框
            if not min_input or not max_input:
                price_container_selectors = [
                    "#J_selectorPrice",
                    ".p-price",
                    "[class*='price-filter']",
                    "[class*='priceFilter']",
                    "[class*='PriceFilter']",
                    "[class*='price-range']",
                    "[class*='priceRange']",
                ]
                for container_selector in price_container_selectors:
                    containers = await self._page.query_selector_all(container_selector)
                    for container in containers:
                        inputs = await container.query_selector_all("input")
                        if len(inputs) >= 2:
                            if not min_input:
                                min_input = inputs[0]
                            if not max_input:
                                max_input = inputs[1]
                            print(f"[京东] 在容器 {container_selector} 中找到价格输入框")
                            break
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
                    print(f"[京东] 已填写最低价: {min_price}")
                except Exception as e:
                    print(f"[京东] 填写最低价失败: {e}")
            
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
                    print(f"[京东] 已填写最高价: {max_price}")
                except Exception as e:
                    print(f"[京东] 填写最高价失败: {e}")
            
            # 如果成功填写了价格，尝试应用筛选
            if min_filled or max_filled:
                await self._page.wait_for_timeout(500)
                
                # 尝试点击确定按钮来应用筛选
                confirm_clicked = False
                confirm_selectors = [
                    # 京东价格筛选确认按钮
                    "#J_selectorPrice a",
                    ".p-price a.btn",
                    "[class*='price-filter'] button",
                    "[class*='priceFilter'] button",
                    "button:has-text('确定')",
                    "button:has-text('确认')",
                    "a:has-text('确定')",
                    "[class*='confirm']",
                    "[class*='Confirm']",
                ]
                
                for selector in confirm_selectors:
                    try:
                        confirm_btn = await self._page.query_selector(selector)
                        if confirm_btn:
                            is_visible = await confirm_btn.is_visible()
                            if is_visible:
                                await confirm_btn.click()
                                print(f"[京东] 已点击确认按钮应用价格筛选 ({selector})")
                                confirm_clicked = True
                                # 等待页面重新加载
                                await self._page.wait_for_load_state("networkidle", timeout=15000)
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
                        print("[京东] 已按回车键应用价格筛选")
                        # 等待页面重新加载
                        await self._page.wait_for_load_state("networkidle", timeout=15000)
                    except Exception as e:
                        print(f"[京东] 按回车键失败: {e}")
                
                # 等待筛选结果加载完成
                await self._page.wait_for_timeout(3000)
            else:
                print("[京东] 未找到价格输入框，跳过页面价格筛选（将使用后置过滤）")
                
        except Exception as e:
            print(f"[京东] 设置价格筛选失败: {e}")
