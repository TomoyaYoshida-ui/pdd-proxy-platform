"""商品搜索视图 - 搜索框、平台选择、商品卡片网格、价格差显示"""

from typing import Optional, List
import asyncio
import urllib.request

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout, QLineEdit, QComboBox,
    QCheckBox, QSpinBox, QDoubleSpinBox, QMessageBox,
    QSizePolicy, QSpacerItem, QProgressBar, QGroupBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QThread, pyqtSlot, QRunnable, QThreadPool, QObject
from PyQt6.QtGui import QFont, QPixmap

from src.crawlers import (
    SourcePlatform,
    SourceProduct,
    SearchParams,
    PriceDiff,
)
from src.services.crawler_service import CrawlerService


class ImageLoaderSignals(QObject):
    """图片加载信号"""
    finished = pyqtSignal(QPixmap)
    error = pyqtSignal(str)


class ImageLoader(QRunnable):
    """异步图片加载器"""
    
    def __init__(self, url: str):
        super().__init__()
        self.url = url
        self.signals = ImageLoaderSignals()
    
    def run(self):
        try:
            if not self.url:
                self.signals.error.emit("No URL")
                return
            
            # 添加请求头模拟浏览器
            request = urllib.request.Request(
                self.url,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Referer': 'https://www.taobao.com/',
                }
            )
            
            with urllib.request.urlopen(request, timeout=10) as response:
                data = response.read()
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                if not pixmap.isNull():
                    self.signals.finished.emit(pixmap)
                else:
                    self.signals.error.emit("Failed to load image")
        except Exception as e:
            self.signals.error.emit(str(e))


class ProductCard(QFrame):
    """商品卡片组件"""
    
    clicked = pyqtSignal(object)  # SourceProduct
    match_clicked = pyqtSignal(object)  # SourceProduct
    
    def __init__(
        self,
        product: SourceProduct,
        sell_price: Optional[float] = None,
        parent=None
    ):
        super().__init__(parent)
        self._product = product
        self._sell_price = sell_price
        self._price_diff: Optional[PriceDiff] = None
        self._img_label: Optional[QLabel] = None
        
        if sell_price is not None:
            self._price_diff = CrawlerService.calculate_price_diff(
                None, sell_price, product.price
            )
        
        self._setup_ui()
        self._load_image()
    
    def _setup_ui(self):
        """设置UI"""
        self.setObjectName("productCard")
        self.setFixedSize(280, 380)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        
        # 商品图片占位
        img_frame = QFrame()
        img_frame.setObjectName("productImageFrame")
        img_frame.setFixedHeight(160)
        img_layout = QVBoxLayout(img_frame)
        img_layout.setContentsMargins(0, 0, 0, 0)
        
        self._img_label = QLabel("商品图片")
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setStyleSheet("color: #95a5a6; font-size: 12px;")
        self._img_label.setFixedSize(256, 160)
        self._img_label.setScaledContents(False)
        img_layout.addWidget(self._img_label)
        
        layout.addWidget(img_frame)
        
        # 平台标签
        platform_label = QLabel(self._get_platform_name())
        platform_label.setObjectName("productPlatform")
        layout.addWidget(platform_label)
        
        # 商品标题
        title_label = QLabel(self._product.title)
        title_label.setObjectName("productTitle")
        title_label.setWordWrap(True)
        title_label.setMaximumHeight(40)
        title_font = QFont()
        title_font.setPointSize(11)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 价格信息
        price_layout = QHBoxLayout()
        
        price_label = QLabel(f"¥{self._product.price:.2f}")
        price_label.setObjectName("productPrice")
        price_font = QFont()
        price_font.setPointSize(16)
        price_font.setBold(True)
        price_label.setFont(price_font)
        price_layout.addWidget(price_label)
        
        if self._product.original_price > self._product.price:
            original_label = QLabel(f"¥{self._product.original_price:.2f}")
            original_label.setObjectName("productOriginalPrice")
            price_layout.addWidget(original_label)
        
        price_layout.addStretch()
        layout.addLayout(price_layout)
        
        # 价格差信息（如果有售价）
        if self._price_diff:
            diff_layout = QHBoxLayout()
            
            diff_text = f"差价: ¥{self._price_diff.diff:.2f}"
            diff_label = QLabel(diff_text)
            diff_label.setObjectName(
                "productDiffPositive" if self._price_diff.diff > 0 else "productDiffNegative"
            )
            diff_layout.addWidget(diff_label)
            
            rate_text = f"利润率: {self._price_diff.profit_rate:.1f}%"
            rate_label = QLabel(rate_text)
            rate_label.setObjectName(
                "productRatePositive" if self._price_diff.profit_rate > 0 else "productRateNegative"
            )
            diff_layout.addWidget(rate_label)
            
            diff_layout.addStretch()
            layout.addLayout(diff_layout)
        
        # 销量和店铺
        info_layout = QHBoxLayout()
        
        sales_label = QLabel(f"销量: {self._format_sales()}")
        sales_label.setObjectName("productInfo")
        info_layout.addWidget(sales_label)
        
        info_layout.addStretch()
        
        shop_label = QLabel(self._product.shop_name[:10] + "..." if len(self._product.shop_name) > 10 else self._product.shop_name)
        shop_label.setObjectName("productInfo")
        info_layout.addWidget(shop_label)
        
        layout.addLayout(info_layout)
        
        layout.addStretch()
        
        # 匹配按钮
        match_btn = QPushButton("选择此商品")
        match_btn.setObjectName("matchBtn")
        match_btn.clicked.connect(lambda: self.match_clicked.emit(self._product))
        layout.addWidget(match_btn)
        
        self._apply_styles()
    
    def _get_platform_name(self) -> str:
        """获取平台名称"""
        platform_names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
            SourcePlatform.PDD_WHOLESALE: "拼多多批发",
        }
        return platform_names.get(self._product.platform, "未知平台")
    
    def _format_sales(self) -> str:
        """格式化销量"""
        sales = self._product.sales
        if sales >= 10000:
            return f"{sales / 10000:.1f}万"
        return str(sales)
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            #productCard {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
            }
            #productCard:hover {
                border-color: #3498db;
            }
            #productImageFrame {
                background-color: #f5f5f5;
                border-radius: 4px;
            }
            #productPlatform {
                color: #3498db;
                font-size: 11px;
                font-weight: bold;
            }
            #productTitle {
                color: #2c3e50;
            }
            #productPrice {
                color: #e74c3c;
            }
            #productOriginalPrice {
                color: #95a5a6;
                text-decoration: line-through;
                font-size: 12px;
            }
            #productDiffPositive {
                color: #27ae60;
                font-size: 12px;
                font-weight: bold;
            }
            #productDiffNegative {
                color: #e74c3c;
                font-size: 12px;
                font-weight: bold;
            }
            #productRatePositive {
                color: #27ae60;
                font-size: 12px;
            }
            #productRateNegative {
                color: #e74c3c;
                font-size: 12px;
            }
            #productInfo {
                color: #7f8c8d;
                font-size: 11px;
            }
            #matchBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 12px;
            }
            #matchBtn:hover {
                background-color: #2980b9;
            }
        """)
    
    def _load_image(self):
        """异步加载商品图片"""
        if not self._product.image_url:
            return
        
        loader = ImageLoader(self._product.image_url)
        loader.signals.finished.connect(self._on_image_loaded)
        loader.signals.error.connect(self._on_image_error)
        QThreadPool.globalInstance().start(loader)
    
    def _on_image_loaded(self, pixmap: QPixmap):
        """图片加载完成"""
        if self._img_label and not pixmap.isNull():
            # 缩放图片以适应标签大小
            scaled_pixmap = pixmap.scaled(
                256, 160,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self._img_label.setPixmap(scaled_pixmap)
            self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    
    def _on_image_error(self, error: str):
        """图片加载失败"""
        if self._img_label:
            self._img_label.setText("图片加载失败")
    def mousePressEvent(self, event):
        """鼠标点击事件"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._product)
        super().mousePressEvent(event)


class SearchWorker(QThread):
    """搜索工作线程"""
    
    finished = pyqtSignal(list)  # list[SourceProduct]
    error = pyqtSignal(str)
    
    def __init__(self, crawler_service: CrawlerService, params: SearchParams):
        super().__init__()
        self._crawler_service = crawler_service
        self._params = params
    
    def run(self):
        """执行搜索"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            products = loop.run_until_complete(
                self._crawler_service.search_products(self._params)
            )
            loop.close()
            self.finished.emit(products)
        except Exception as e:
            self.error.emit(str(e))


class SearchView(QWidget):
    """商品搜索视图"""
    
    product_selected = pyqtSignal(object)  # SourceProduct
    
    def __init__(self, crawler_service: CrawlerService, parent=None):
        super().__init__(parent)
        self._crawler_service = crawler_service
        self._product_cards: List[ProductCard] = []
        self._current_sell_price: Optional[float] = None
        self._search_worker: Optional[SearchWorker] = None
        self._setup_ui()
    
    def _setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        
        # 顶部标题
        title_label = QLabel("商品搜索")
        title_font = QFont()
        title_font.setPointSize(20)
        title_font.setBold(True)
        title_label.setFont(title_font)
        layout.addWidget(title_label)
        
        # 搜索区域
        search_group = QGroupBox("搜索条件")
        search_layout = QVBoxLayout(search_group)
        search_layout.setSpacing(12)
        
        # 第一行：关键词和搜索按钮
        row1_layout = QHBoxLayout()
        
        self._keyword_input = QLineEdit()
        self._keyword_input.setPlaceholderText("输入商品关键词或链接...")
        self._keyword_input.setMinimumWidth(400)
        self._keyword_input.returnPressed.connect(self._on_search)
        row1_layout.addWidget(self._keyword_input)
        
        self._search_btn = QPushButton("搜索")
        self._search_btn.setObjectName("searchBtn")
        self._search_btn.clicked.connect(self._on_search)
        row1_layout.addWidget(self._search_btn)
        
        row1_layout.addStretch()
        search_layout.addLayout(row1_layout)
        
        # 第二行：平台选择
        row2_layout = QHBoxLayout()
        
        platform_label = QLabel("搜索平台:")
        row2_layout.addWidget(platform_label)
        
        self._platform_checkboxes = {}
        for platform in [SourcePlatform.TAOBAO, SourcePlatform.ALIBABA_1688, SourcePlatform.JD]:
            checkbox = QCheckBox(self._get_platform_name(platform))
            checkbox.setChecked(True)
            self._platform_checkboxes[platform] = checkbox
            row2_layout.addWidget(checkbox)
        
        row2_layout.addSpacing(20)
        
        # 排序方式
        sort_label = QLabel("排序:")
        row2_layout.addWidget(sort_label)
        
        self._sort_combo = QComboBox()
        self._sort_combo.addItem("价格优先", "price")
        self._sort_combo.addItem("销量优先", "sales")
        row2_layout.addWidget(self._sort_combo)
        
        row2_layout.addStretch()
        search_layout.addLayout(row2_layout)
        
        # 第三行：价格筛选和售价输入
        row3_layout = QHBoxLayout()
        
        price_label = QLabel("价格范围:")
        row3_layout.addWidget(price_label)
        
        self._min_price_input = QDoubleSpinBox()
        self._min_price_input.setRange(0, 999999)
        self._min_price_input.setPrefix("¥")
        self._min_price_input.setDecimals(2)
        row3_layout.addWidget(self._min_price_input)
        
        row3_layout.addWidget(QLabel("-"))
        
        self._max_price_input = QDoubleSpinBox()
        self._max_price_input.setRange(0, 999999)
        self._max_price_input.setValue(999999)
        self._max_price_input.setPrefix("¥")
        self._max_price_input.setDecimals(2)
        row3_layout.addWidget(self._max_price_input)
        
        row3_layout.addSpacing(20)
        
        # 售价输入（用于计算差价）
        sell_price_label = QLabel("拼多多售价:")
        row3_layout.addWidget(sell_price_label)
        
        self._sell_price_input = QDoubleSpinBox()
        self._sell_price_input.setRange(0, 999999)
        self._sell_price_input.setPrefix("¥")
        self._sell_price_input.setDecimals(2)
        self._sell_price_input.setToolTip("输入拼多多售价以计算差价和利润率")
        row3_layout.addWidget(self._sell_price_input)
        
        row3_layout.addStretch()
        search_layout.addLayout(row3_layout)
        
        layout.addWidget(search_group)
        
        # 进度条
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # 不确定进度
        self._progress_bar.hide()
        layout.addWidget(self._progress_bar)
        
        # 结果统计
        self._result_label = QLabel()
        self._result_label.setStyleSheet("color: #7f8c8d; font-size: 13px;")
        layout.addWidget(self._result_label)
        
        # 商品列表区域（可滚动）
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        self._products_container = QWidget()
        self._products_layout = QGridLayout(self._products_container)
        self._products_layout.setSpacing(16)
        self._products_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        
        scroll_area.setWidget(self._products_container)
        layout.addWidget(scroll_area)
        
        # 空状态提示
        self._empty_label = QLabel("输入关键词开始搜索商品")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet("color: #95a5a6; font-size: 14px; padding: 40px;")
        layout.addWidget(self._empty_label)
        
        self._apply_styles()
    
    def _get_platform_name(self, platform: SourcePlatform) -> str:
        """获取平台名称"""
        platform_names = {
            SourcePlatform.TAOBAO: "淘宝",
            SourcePlatform.ALIBABA_1688: "1688",
            SourcePlatform.JD: "京东",
            SourcePlatform.PDD_WHOLESALE: "拼多多批发",
        }
        return platform_names.get(platform, "未知平台")
    
    def _on_search(self):
        """执行搜索"""
        keyword = self._keyword_input.text().strip()
        if not keyword:
            QMessageBox.warning(self, "提示", "请输入搜索关键词")
            return
        
        # 获取选中的平台
        selected_platforms = [
            platform for platform, checkbox in self._platform_checkboxes.items()
            if checkbox.isChecked()
        ]
        
        if not selected_platforms:
            QMessageBox.warning(self, "提示", "请至少选择一个搜索平台")
            return
        
        # 获取价格范围
        min_price = self._min_price_input.value() if self._min_price_input.value() > 0 else None
        max_price = self._max_price_input.value() if self._max_price_input.value() < 999999 else None
        
        # 获取售价
        self._current_sell_price = self._sell_price_input.value() if self._sell_price_input.value() > 0 else None
        
        # 构建搜索参数
        params = SearchParams(
            keyword=keyword,
            platforms=selected_platforms,
            min_price=min_price,
            max_price=max_price,
            sort_by=self._sort_combo.currentData(),
        )
        
        # 显示进度
        self._search_btn.setEnabled(False)
        self._progress_bar.show()
        self._result_label.setText("正在搜索...")
        self._clear_products()
        
        # 启动搜索线程
        self._search_worker = SearchWorker(self._crawler_service, params)
        self._search_worker.finished.connect(self._on_search_finished)
        self._search_worker.error.connect(self._on_search_error)
        self._search_worker.start()
    
    @pyqtSlot(list)
    def _on_search_finished(self, products: List[SourceProduct]):
        """搜索完成"""
        self._search_btn.setEnabled(True)
        self._progress_bar.hide()
        
        if not products:
            self._result_label.setText("未找到相关商品")
            self._empty_label.setText("未找到相关商品，请尝试其他关键词")
            self._empty_label.show()
            return
        
        self._empty_label.hide()
        self._result_label.setText(f"找到 {len(products)} 个商品")
        
        # 显示商品卡片
        self._display_products(products)
    
    @pyqtSlot(str)
    def _on_search_error(self, error: str):
        """搜索错误"""
        self._search_btn.setEnabled(True)
        self._progress_bar.hide()
        self._result_label.setText("搜索失败")
        
        QMessageBox.critical(self, "搜索失败", f"搜索商品时发生错误:\n{error}")
    
    def _clear_products(self):
        """清除商品列表"""
        for card in self._product_cards:
            card.deleteLater()
        self._product_cards.clear()
        
        while self._products_layout.count():
            item = self._products_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
    
    def _display_products(self, products: List[SourceProduct]):
        """显示商品列表"""
        self._clear_products()
        
        for i, product in enumerate(products):
            card = ProductCard(product, self._current_sell_price)
            card.clicked.connect(self._on_product_clicked)
            card.match_clicked.connect(self._on_product_match)
            
            row = i // 4
            col = i % 4
            self._products_layout.addWidget(card, row, col)
            self._product_cards.append(card)
        
        # 添加弹性空间
        spacer = QSpacerItem(0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._products_layout.addItem(spacer, (len(products) // 4) + 1, 0, 1, 4)
    
    def _on_product_clicked(self, product: SourceProduct):
        """商品卡片点击"""
        # 可以显示商品详情
        pass
    
    def _on_product_match(self, product: SourceProduct):
        """选择商品进行匹配"""
        self.product_selected.emit(product)
        QMessageBox.information(
            self,
            "商品已选择",
            f"已选择商品:\n{product.title[:50]}...\n价格: ¥{product.price:.2f}"
        )
    
    def set_sell_price(self, price: float):
        """设置售价（用于从订单页面跳转时）"""
        self._sell_price_input.setValue(price)
        self._current_sell_price = price
    
    def set_keyword(self, keyword: str):
        """设置搜索关键词"""
        self._keyword_input.setText(keyword)
    
    def _apply_styles(self):
        """应用样式"""
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 8px;
            }
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            QComboBox {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 12px;
                min-width: 100px;
            }
            QDoubleSpinBox {
                border: 1px solid #ddd;
                border-radius: 4px;
                padding: 6px 12px;
                min-width: 100px;
            }
            QCheckBox {
                spacing: 6px;
            }
            #searchBtn {
                background-color: #3498db;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px 24px;
                font-size: 13px;
                font-weight: bold;
            }
            #searchBtn:hover {
                background-color: #2980b9;
            }
            #searchBtn:disabled {
                background-color: #bdc3c7;
            }
        """)
