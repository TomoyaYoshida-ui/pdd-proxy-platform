"""爬虫模块"""

from .base_crawler import (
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
    PageStructureChangedError,
    NetworkError,
)
from .taobao_crawler import TaobaoCrawler
from .alibaba_crawler import AlibabaCrawler
from .jd_crawler import JDCrawler

__all__ = [
    # Base classes and types
    "BaseCrawler",
    "SourcePlatform",
    "SourceProduct",
    "ProductSpec",
    "SearchParams",
    "PriceDiff",
    "ProxyConfig",
    "CrawlerConfig",
    "CrawlerError",
    "AntiCrawlDetectedError",
    "PageStructureChangedError",
    "NetworkError",
    # Platform crawlers
    "TaobaoCrawler",
    "AlibabaCrawler",
    "JDCrawler",
]
