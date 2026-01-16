"""视图组件"""

from src.ui.views.store_view import StoreView, StoreCard, AddStoreDialog, EditStoreDialog, RefreshTokenDialog
from src.ui.views.order_view import OrderView, OrderTableModel, OrderFilterBar, OrderDetailPanel
from src.ui.views.search_view import SearchView, ProductCard
from src.ui.views.match_view import (
    MatchView,
    PendingOrderTableModel,
    ProductSearchPanel,
    ProxyOrderConfirmDialog,
    BatchMatchDialog,
)
from src.ui.views.logistics_view import (
    LogisticsView,
    LogisticsTableModel,
    LogisticsFilterBar,
    LogisticsDetailPanel,
    LogisticsTraceWidget,
)
from src.ui.views.dashboard_view import (
    DashboardView,
    StatsCard,
    PeriodStatsPanel,
    StoreContributionChart,
    PendingOrdersTable,
)
from src.ui.views.report_view import (
    ReportView,
    DateRangeSelector,
    ReportTable,
    ReportSummary,
)
from src.ui.views.settings_view import (
    SettingsView,
    PlatformConfigCard,
    ChangePasswordDialog,
    SyncSettingsPanel,
    SecuritySettingsPanel,
)

__all__ = [
    "StoreView",
    "StoreCard",
    "AddStoreDialog",
    "EditStoreDialog",
    "RefreshTokenDialog",
    "OrderView",
    "OrderTableModel",
    "OrderFilterBar",
    "OrderDetailPanel",
    "SearchView",
    "ProductCard",
    "MatchView",
    "PendingOrderTableModel",
    "ProductSearchPanel",
    "ProxyOrderConfirmDialog",
    "BatchMatchDialog",
    "LogisticsView",
    "LogisticsTableModel",
    "LogisticsFilterBar",
    "LogisticsDetailPanel",
    "LogisticsTraceWidget",
    "DashboardView",
    "StatsCard",
    "PeriodStatsPanel",
    "StoreContributionChart",
    "PendingOrdersTable",
    "ReportView",
    "DateRangeSelector",
    "ReportTable",
    "ReportSummary",
    "SettingsView",
    "PlatformConfigCard",
    "ChangePasswordDialog",
    "SyncSettingsPanel",
    "SecuritySettingsPanel",
]
