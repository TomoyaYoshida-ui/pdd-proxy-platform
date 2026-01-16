"""报表服务 - 利润统计和报表生成"""

import csv
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional, List

from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from src.models.order import PddOrderModel, ProxyOrderModel
from src.models.store import StoreModel
from src.services.order_service import OrderStatus


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)


@dataclass
class PeriodStats:
    """时间段统计"""
    order_count: int
    revenue: float      # 销售额
    cost: float         # 成本
    profit: float       # 利润
    profit_rate: float  # 利润率 (百分比)


@dataclass
class StoreContribution:
    """店铺贡献"""
    store_id: str
    store_name: str
    profit: float
    percentage: float   # 占比 (百分比)


@dataclass
class DashboardStats:
    """仪表盘统计"""
    today: PeriodStats
    this_week: PeriodStats
    this_month: PeriodStats
    store_contributions: List[StoreContribution]
    pending_orders_count: int


@dataclass
class OrderReport:
    """订单报表项"""
    order_id: str
    order_sn: str
    store_name: str
    product_name: str
    sell_price: float
    cost_price: float
    profit: float
    profit_rate: float
    order_date: datetime
    status: str


@dataclass
class ReportFilter:
    """报表筛选条件"""
    start_date: datetime
    end_date: datetime
    store_id: Optional[str] = None


class ReportServiceError(Exception):
    """报表服务错误基类"""
    pass


class ExportError(ReportServiceError):
    """导出错误"""
    pass


class ReportService:
    """报表服务 - 处理利润统计和报表生成"""
    
    def __init__(self, session: Session):
        """
        初始化报表服务
        
        Args:
            session: 数据库会话
        """
        self._session = session
    
    def _get_period_start(self, period: str) -> datetime:
        """获取时间段的开始时间"""
        now = utc_now()
        if period == "today":
            return now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif period == "this_week":
            # 本周一开始
            days_since_monday = now.weekday()
            return (now - timedelta(days=days_since_monday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        elif period == "this_month":
            return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            return now

    def calculate_period_stats(
        self,
        start_date: datetime,
        end_date: datetime,
        store_id: Optional[str] = None
    ) -> PeriodStats:
        """
        计算指定时间段的统计数据
        
        Args:
            start_date: 开始时间
            end_date: 结束时间
            store_id: 店铺ID（可选）
            
        Returns:
            PeriodStats: 时间段统计
        """
        # 构建查询条件
        conditions = [
            PddOrderModel.created_at >= start_date,
            PddOrderModel.created_at <= end_date,
            PddOrderModel.status == OrderStatus.COMPLETED.value,
        ]
        
        if store_id:
            conditions.append(PddOrderModel.store_id == store_id)
        
        # 查询已完成订单
        orders = self._session.query(PddOrderModel).filter(
            and_(*conditions)
        ).all()
        
        # 计算统计数据
        order_count = len(orders)
        revenue = sum(o.sell_price * o.quantity for o in orders)
        
        # 获取成本（从代下单订单）
        cost = 0.0
        for order in orders:
            proxy_order = self._session.query(ProxyOrderModel).filter_by(
                pdd_order_id=order.id
            ).first()
            if proxy_order:
                cost += proxy_order.source_price * order.quantity
        
        profit = revenue - cost
        profit_rate = (profit / cost * 100) if cost > 0 else 0.0
        
        return PeriodStats(
            order_count=order_count,
            revenue=revenue,
            cost=cost,
            profit=profit,
            profit_rate=profit_rate,
        )
    
    def calculate_stats_from_orders(
        self,
        orders: List[dict]
    ) -> PeriodStats:
        """
        从订单列表计算统计数据（用于属性测试）
        
        Args:
            orders: 订单列表，每项包含:
                - sell_price: 售价
                - quantity: 数量
                - cost_price: 成本价（可选）
                
        Returns:
            PeriodStats: 统计数据
        """
        order_count = len(orders)
        revenue = sum(o.get("sell_price", 0) * o.get("quantity", 1) for o in orders)
        cost = sum(o.get("cost_price", 0) * o.get("quantity", 1) for o in orders)
        profit = revenue - cost
        profit_rate = (profit / cost * 100) if cost > 0 else 0.0
        
        return PeriodStats(
            order_count=order_count,
            revenue=revenue,
            cost=cost,
            profit=profit,
            profit_rate=profit_rate,
        )
    
    def calculate_store_contributions(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> List[StoreContribution]:
        """
        计算店铺利润贡献占比
        
        Args:
            start_date: 开始时间（可选）
            end_date: 结束时间（可选）
            
        Returns:
            List[StoreContribution]: 店铺贡献列表
        """
        # 获取所有店铺
        stores = self._session.query(StoreModel).all()
        
        contributions = []
        total_profit = 0.0
        
        # 计算每个店铺的利润
        for store in stores:
            conditions = [
                PddOrderModel.store_id == store.id,
                PddOrderModel.status == OrderStatus.COMPLETED.value,
            ]
            
            if start_date:
                conditions.append(PddOrderModel.created_at >= start_date)
            if end_date:
                conditions.append(PddOrderModel.created_at <= end_date)
            
            orders = self._session.query(PddOrderModel).filter(
                and_(*conditions)
            ).all()
            
            revenue = sum(o.sell_price * o.quantity for o in orders)
            cost = 0.0
            for order in orders:
                proxy_order = self._session.query(ProxyOrderModel).filter_by(
                    pdd_order_id=order.id
                ).first()
                if proxy_order:
                    cost += proxy_order.source_price * order.quantity
            
            profit = revenue - cost
            total_profit += profit
            
            contributions.append(StoreContribution(
                store_id=store.id,
                store_name=store.name,
                profit=profit,
                percentage=0.0,  # 稍后计算
            ))
        
        # 计算百分比
        if total_profit > 0:
            for contrib in contributions:
                percentage = (contrib.profit / total_profit) * 100
                if contrib.profit > 0 and percentage == 0.0:
                    percentage = math.nextafter(0.0, 1.0)
                contrib.percentage = percentage
        elif len(contributions) > 0:
            # 如果总利润为0或负数，平均分配
            equal_share = 100.0 / len(contributions)
            for contrib in contributions:
                contrib.percentage = equal_share
        
        return contributions

    @staticmethod
    def calculate_contributions_from_profits(
        store_profits: List[dict]
    ) -> List[StoreContribution]:
        """
        从店铺利润列表计算贡献占比（用于属性测试）
        
        Args:
            store_profits: 店铺利润列表，每项包含:
                - store_id: 店铺ID
                - store_name: 店铺名称
                - profit: 利润
                
        Returns:
            List[StoreContribution]: 店铺贡献列表
        """
        total_profit = sum(s.get("profit", 0) for s in store_profits)
        
        contributions = []
        for store in store_profits:
            profit = store.get("profit", 0)
            if total_profit > 0:
                percentage = (profit / total_profit) * 100
                if profit > 0 and percentage == 0.0:
                    percentage = math.nextafter(0.0, 1.0)
            elif len(store_profits) > 0:
                percentage = 100.0 / len(store_profits)
            else:
                percentage = 0.0
            
            contributions.append(StoreContribution(
                store_id=store.get("store_id", ""),
                store_name=store.get("store_name", ""),
                profit=profit,
                percentage=percentage,
            ))
        
        return contributions
    
    def get_dashboard_stats(self) -> DashboardStats:
        """
        获取仪表盘统计数据
        
        Returns:
            DashboardStats: 仪表盘统计
        """
        now = utc_now()
        
        # 今日统计
        today_start = self._get_period_start("today")
        today_stats = self.calculate_period_stats(today_start, now)
        
        # 本周统计
        week_start = self._get_period_start("this_week")
        week_stats = self.calculate_period_stats(week_start, now)
        
        # 本月统计
        month_start = self._get_period_start("this_month")
        month_stats = self.calculate_period_stats(month_start, now)
        
        # 店铺贡献
        contributions = self.calculate_store_contributions()
        
        # 待处理订单数
        pending_count = self._session.query(PddOrderModel).filter_by(
            status=OrderStatus.PENDING.value
        ).count()
        
        return DashboardStats(
            today=today_stats,
            this_week=week_stats,
            this_month=month_stats,
            store_contributions=contributions,
            pending_orders_count=pending_count,
        )
    
    def get_order_report(
        self,
        filter: ReportFilter
    ) -> List[OrderReport]:
        """
        获取订单报表
        
        Args:
            filter: 报表筛选条件
            
        Returns:
            List[OrderReport]: 订单报表列表
        """
        conditions = [
            PddOrderModel.created_at >= filter.start_date,
            PddOrderModel.created_at <= filter.end_date,
        ]
        
        if filter.store_id:
            conditions.append(PddOrderModel.store_id == filter.store_id)
        
        orders = self._session.query(PddOrderModel).filter(
            and_(*conditions)
        ).order_by(PddOrderModel.created_at.desc()).all()
        
        reports = []
        for order in orders:
            # 获取店铺名称
            store = self._session.query(StoreModel).filter_by(
                id=order.store_id
            ).first()
            store_name = store.name if store else "Unknown"
            
            # 获取成本
            proxy_order = self._session.query(ProxyOrderModel).filter_by(
                pdd_order_id=order.id
            ).first()
            cost_price = proxy_order.source_price if proxy_order else 0.0
            
            # 计算利润
            sell_total = order.sell_price * order.quantity
            cost_total = cost_price * order.quantity
            profit = sell_total - cost_total
            profit_rate = (profit / cost_total * 100) if cost_total > 0 else 0.0
            
            reports.append(OrderReport(
                order_id=order.id,
                order_sn=order.order_sn,
                store_name=store_name,
                product_name=order.product_name,
                sell_price=order.sell_price,
                cost_price=cost_price,
                profit=profit,
                profit_rate=profit_rate,
                order_date=order.created_at,
                status=order.status,
            ))
        
        return reports

    def export_to_excel(
        self,
        filter: ReportFilter,
        output_path: Optional[str] = None
    ) -> str:
        """
        导出报表到Excel文件
        
        Args:
            filter: 报表筛选条件
            output_path: 输出路径（可选）
            
        Returns:
            str: 导出文件路径
            
        Raises:
            ExportError: 如果导出失败
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment
        except ImportError:
            raise ExportError("openpyxl is required for Excel export")
        
        reports = self.get_order_report(filter)
        
        if output_path is None:
            timestamp = utc_now().strftime("%Y%m%d_%H%M%S")
            output_path = f"order_report_{timestamp}.xlsx"
        
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "订单报表"
            
            # 表头
            headers = [
                "订单号", "店铺", "商品名称", "售价", 
                "成本", "利润", "利润率(%)", "订单日期", "状态"
            ]
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal="center")
            
            # 数据行
            for row, report in enumerate(reports, 2):
                ws.cell(row=row, column=1, value=report.order_sn)
                ws.cell(row=row, column=2, value=report.store_name)
                ws.cell(row=row, column=3, value=report.product_name)
                ws.cell(row=row, column=4, value=report.sell_price)
                ws.cell(row=row, column=5, value=report.cost_price)
                ws.cell(row=row, column=6, value=report.profit)
                ws.cell(row=row, column=7, value=round(report.profit_rate, 2))
                ws.cell(row=row, column=8, value=report.order_date.strftime("%Y-%m-%d %H:%M:%S"))
                ws.cell(row=row, column=9, value=report.status)
            
            # 调整列宽
            for col in range(1, len(headers) + 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 15
            
            wb.save(output_path)
            return output_path
            
        except Exception as e:
            raise ExportError(f"Failed to export to Excel: {e}")
    
    def export_to_csv(
        self,
        filter: ReportFilter,
        output_path: Optional[str] = None
    ) -> str:
        """
        导出报表到CSV文件
        
        Args:
            filter: 报表筛选条件
            output_path: 输出路径（可选）
            
        Returns:
            str: 导出文件路径
            
        Raises:
            ExportError: 如果导出失败
        """
        reports = self.get_order_report(filter)
        
        if output_path is None:
            timestamp = utc_now().strftime("%Y%m%d_%H%M%S")
            output_path = f"order_report_{timestamp}.csv"
        
        try:
            with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                
                # 表头
                headers = [
                    "订单号", "店铺", "商品名称", "售价", 
                    "成本", "利润", "利润率(%)", "订单日期", "状态"
                ]
                writer.writerow(headers)
                
                # 数据行
                for report in reports:
                    writer.writerow([
                        report.order_sn,
                        report.store_name,
                        report.product_name,
                        report.sell_price,
                        report.cost_price,
                        report.profit,
                        round(report.profit_rate, 2),
                        report.order_date.strftime("%Y-%m-%d %H:%M:%S"),
                        report.status,
                    ])
            
            return output_path
            
        except Exception as e:
            raise ExportError(f"Failed to export to CSV: {e}")
    
    def export_reports_to_csv_data(
        self,
        reports: List[OrderReport]
    ) -> List[List[str]]:
        """
        将报表数据转换为CSV格式（用于属性测试）
        
        Args:
            reports: 订单报表列表
            
        Returns:
            List[List[str]]: CSV数据行
        """
        rows = []
        
        # 表头
        headers = [
            "订单号", "店铺", "商品名称", "售价", 
            "成本", "利润", "利润率(%)", "订单日期", "状态"
        ]
        rows.append(headers)
        
        # 数据行
        for report in reports:
            rows.append([
                report.order_sn,
                report.store_name,
                report.product_name,
                str(report.sell_price),
                str(report.cost_price),
                str(report.profit),
                str(round(report.profit_rate, 2)),
                report.order_date.strftime("%Y-%m-%d %H:%M:%S"),
                report.status,
            ])
        
        return rows
    
    def get_pending_orders(self, limit: int = 10) -> List[dict]:
        """
        获取待处理订单列表（用于仪表盘快捷列表）
        
        Args:
            limit: 返回数量限制
            
        Returns:
            List[dict]: 待处理订单列表
        """
        orders = self._session.query(PddOrderModel).filter_by(
            status=OrderStatus.PENDING.value
        ).order_by(PddOrderModel.created_at.desc()).limit(limit).all()
        
        result = []
        for order in orders:
            store = self._session.query(StoreModel).filter_by(
                id=order.store_id
            ).first()
            
            result.append({
                "order_id": order.id,
                "order_sn": order.order_sn,
                "store_name": store.name if store else "Unknown",
                "product_name": order.product_name,
                "sell_price": order.sell_price,
                "created_at": order.created_at,
            })
        
        return result
