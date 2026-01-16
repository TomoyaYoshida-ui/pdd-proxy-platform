"""
Property-Based Tests for Product Data Integrity

Feature: chrome-headed-crawler, Property 5: 商品数据完整性
Validates: Requirements 5.4, 6.2

Property: For any valid SourceProduct object, it should contain all required fields
(id, platform, product_url, title, price, shop_name, image_url), and these fields
should not be empty.
"""

from hypothesis import given, settings, strategies as st, assume
from datetime import datetime, timezone, timedelta
from dataclasses import fields

from src.crawlers.base_crawler import SourceProduct, SourcePlatform, ProductSpec


# Strategy for generating valid platform
platform_strategy = st.sampled_from(list(SourcePlatform))


# Strategy for generating non-empty strings
@st.composite
def non_empty_string_strategy(draw, min_size=1, max_size=100):
    """生成非空字符串策略"""
    text = draw(st.text(min_size=min_size, max_size=max_size))
    assume(len(text.strip()) > 0)
    return text


# Strategy for generating valid URLs
@st.composite
def url_strategy(draw):
    """生成有效 URL 策略"""
    domain = draw(st.sampled_from([
        "taobao.com", "tmall.com", "1688.com", "jd.com", "item.taobao.com"
    ]))
    path = draw(st.text(
        min_size=1, max_size=50,
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="_-/")
    ))
    return f"https://{domain}/{path}"


# Strategy for generating valid product IDs
@st.composite
def product_id_strategy(draw):
    """生成商品 ID 策略"""
    # Product IDs are typically numeric or alphanumeric
    id_type = draw(st.sampled_from(["numeric", "alphanumeric"]))
    if id_type == "numeric":
        return str(draw(st.integers(min_value=1, max_value=10**15)))
    else:
        return draw(st.text(
            min_size=5, max_size=30,
            alphabet=st.characters(whitelist_categories=("L", "N"))
        ).filter(lambda x: len(x.strip()) > 0))


# Strategy for generating valid prices
price_strategy = st.floats(min_value=0.01, max_value=1000000.0, allow_nan=False, allow_infinity=False)


# Strategy for generating valid sales numbers
sales_strategy = st.integers(min_value=0, max_value=10**8)


# Strategy for generating valid shop ratings
rating_strategy = st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False)


# Strategy for generating valid image URLs
@st.composite
def image_url_strategy(draw):
    """生成图片 URL 策略"""
    domain = draw(st.sampled_from([
        "img.alicdn.com", "gw.alicdn.com", "img.jd.com", "img10.360buyimg.com"
    ]))
    path = draw(st.text(
        min_size=5, max_size=50,
        alphabet=st.characters(whitelist_categories=("L", "N"), whitelist_characters="_-/")
    ))
    ext = draw(st.sampled_from([".jpg", ".png", ".webp"]))
    return f"https://{domain}/{path}{ext}"


# Strategy for generating product specs
@st.composite
def product_spec_strategy(draw):
    """生成商品规格策略"""
    name = draw(st.sampled_from(["颜色", "尺寸", "型号", "规格", "材质"]))
    value = draw(st.text(min_size=1, max_size=20).filter(lambda x: len(x.strip()) > 0))
    price = draw(st.one_of(st.none(), price_strategy))
    return ProductSpec(name=name, value=value, price=price)


# Strategy for generating valid SourceProduct objects
@st.composite
def source_product_strategy(draw):
    """生成有效的 SourceProduct 对象策略"""
    return SourceProduct(
        id=draw(product_id_strategy()),
        platform=draw(platform_strategy),
        product_url=draw(url_strategy()),
        title=draw(non_empty_string_strategy(min_size=2, max_size=200)),
        price=draw(price_strategy),
        original_price=draw(price_strategy),
        sales=draw(sales_strategy),
        shop_name=draw(non_empty_string_strategy(min_size=1, max_size=100)),
        shop_rating=draw(rating_strategy),
        image_url=draw(image_url_strategy()),
        specs=draw(st.lists(product_spec_strategy(), min_size=0, max_size=5)),
    )


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_has_required_fields(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Required Fields)
    
    For any valid SourceProduct object, it should contain all required fields:
    id, platform, product_url, title, price, shop_name, image_url.
    """
    # Check required fields exist and are not None
    assert product.id is not None, "id should not be None"
    assert product.platform is not None, "platform should not be None"
    assert product.product_url is not None, "product_url should not be None"
    assert product.title is not None, "title should not be None"
    assert product.price is not None, "price should not be None"
    assert product.shop_name is not None, "shop_name should not be None"
    assert product.image_url is not None, "image_url should not be None"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_required_fields_not_empty(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Non-Empty Fields)
    
    For any valid SourceProduct object, required string fields should not be empty.
    """
    # Check string fields are not empty
    assert len(product.id) > 0, "id should not be empty"
    assert len(product.product_url) > 0, "product_url should not be empty"
    assert len(product.title.strip()) > 0, "title should not be empty"
    assert len(product.shop_name.strip()) > 0, "shop_name should not be empty"
    assert len(product.image_url) > 0, "image_url should not be empty"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_platform_is_valid(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Valid Platform)
    
    For any valid SourceProduct object, platform should be a valid SourcePlatform enum.
    """
    assert isinstance(product.platform, SourcePlatform), "platform should be a SourcePlatform enum"
    assert product.platform in list(SourcePlatform), "platform should be a valid SourcePlatform value"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_price_is_positive(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Positive Price)
    
    For any valid SourceProduct object, price should be a positive number.
    """
    assert product.price > 0, "price should be positive"
    assert isinstance(product.price, (int, float)), "price should be a number"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_has_valid_crawled_at(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Valid Timestamp)
    
    For any valid SourceProduct object, crawled_at should be a valid datetime.
    """
    assert isinstance(product.crawled_at, datetime), "crawled_at should be a datetime"
    # crawled_at should be timezone-aware
    assert product.crawled_at.tzinfo is not None, "crawled_at should be timezone-aware"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_url_is_valid_format(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Valid URL Format)
    
    For any valid SourceProduct object, product_url should be a valid URL format.
    """
    url = product.product_url
    assert url.startswith("http://") or url.startswith("https://"), \
        "product_url should start with http:// or https://"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_sales_is_non_negative(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Non-Negative Sales)
    
    For any valid SourceProduct object, sales should be a non-negative integer.
    """
    assert product.sales >= 0, "sales should be non-negative"
    assert isinstance(product.sales, int), "sales should be an integer"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_rating_in_valid_range(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Valid Rating Range)
    
    For any valid SourceProduct object, shop_rating should be between 0 and 5.
    """
    assert 0 <= product.shop_rating <= 5, "shop_rating should be between 0 and 5"


# Feature: chrome-headed-crawler, Property 5: 商品数据完整性
# Validates: Requirements 5.4, 6.2
@given(product=source_product_strategy())
@settings(max_examples=100, deadline=timedelta(seconds=10))
def test_source_product_specs_is_list(product: SourceProduct):
    """
    Property 5: 商品数据完整性 (Specs List)
    
    For any valid SourceProduct object, specs should be a list of ProductSpec.
    """
    assert isinstance(product.specs, list), "specs should be a list"
    for spec in product.specs:
        assert isinstance(spec, ProductSpec), "each spec should be a ProductSpec"
        assert spec.name is not None and len(spec.name) > 0, "spec name should not be empty"
        assert spec.value is not None, "spec value should not be None"

