"""应用入口"""

import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from src.models.database import init_database, get_session_factory
from src.ui.login_dialog import LoginDialog
from src.ui.main_window import MainWindow
from src.services.store_service import StoreService
from src.services.order_service import OrderService
from src.services.crawler_service import CrawlerService
from src.services.proxy_order_service import ProxyOrderService
from src.services.logistics_service import LogisticsService
from src.services.report_service import ReportService
from src.ui.views.store_view import StoreView
from src.ui.views.order_view import OrderView
from src.ui.views.search_view import SearchView
from src.ui.views.match_view import MatchView
from src.ui.views.logistics_view import LogisticsView
from src.ui.views.dashboard_view import DashboardView
from src.ui.views.report_view import ReportView
from src.ui.views.settings_view import SettingsView


def main():
    """主函数"""
    # 初始化数据库
    engine = init_database()
    SessionFactory = get_session_factory(engine)
    session = SessionFactory()
    
    # 创建应用
    app = QApplication(sys.argv)
    app.setApplicationName("拼多多代买管理平台")
    app.setApplicationVersion("0.1.0")
    
    # 显示登录对话框
    login_dialog = LoginDialog(session)
    
    if login_dialog.exec() != LoginDialog.DialogCode.Accepted:
        # 用户取消登录
        session.close()
        return 0
    
    # 获取安全服务（已验证密码）
    security_service = login_dialog.get_security_service()
    
    # 初始化服务
    store_service = StoreService(session, security_service)
    order_service = OrderService(session)
    crawler_service = CrawlerService(session, security_service)
    proxy_order_service = ProxyOrderService(session)
    logistics_service = LogisticsService(session)
    report_service = ReportService(session)
    
    # 显示主窗口
    main_window = MainWindow(security_service)
    
    # 设置各功能视图
    store_view = StoreView(store_service)
    main_window.set_view("stores", store_view)
    
    order_view = OrderView(order_service, store_service)
    main_window.set_view("orders", order_view)
    
    search_view = SearchView(crawler_service)
    main_window.set_view("search", search_view)
    
    match_view = MatchView(order_service, store_service, proxy_order_service, crawler_service)
    main_window.set_view("match", match_view)
    
    logistics_view = LogisticsView(logistics_service, proxy_order_service, order_service)
    main_window.set_view("logistics", logistics_view)

    dashboard_view = DashboardView(report_service)
    main_window.set_view("dashboard", dashboard_view)

    report_view = ReportView(report_service)
    main_window.set_view("reports", report_view)

    settings_view = SettingsView(security_service, crawler_service, order_service)
    main_window.set_view("settings", settings_view)
    
    main_window.show()
    
    # 运行应用
    result = app.exec()
    
    # 清理
    session.close()
    
    return result


if __name__ == "__main__":
    sys.exit(main())
