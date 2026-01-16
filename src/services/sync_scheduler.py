"""自动同步调度服务 - 使用 QTimer 和后台线程执行同步任务"""

from typing import Optional, Callable
from dataclasses import dataclass
from datetime import datetime

from PyQt6.QtCore import QObject, QTimer, QThread, pyqtSignal


@dataclass
class SyncConfig:
    """同步配置"""
    enabled: bool = False
    interval_minutes: int = 5
    sync_pending_only: bool = False
    notify_new_orders: bool = True


@dataclass
class SyncResult:
    """同步结果"""
    success: bool
    total: int = 0
    new_orders: int = 0
    updated_orders: int = 0
    errors: list = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.timestamp is None:
            self.timestamp = datetime.now()


class SyncWorker(QThread):
    """同步工作线程"""
    
    # 信号
    sync_started = pyqtSignal()
    sync_completed = pyqtSignal(object)  # SyncResult
    sync_error = pyqtSignal(str)
    
    def __init__(self, sync_func: Callable, parent=None):
        super().__init__(parent)
        self._sync_func = sync_func
        self._store_id: Optional[str] = None
    
    def set_store_id(self, store_id: Optional[str]):
        """设置要同步的店铺ID（None表示同步所有）"""
        self._store_id = store_id
    
    def run(self):
        """执行同步任务"""
        self.sync_started.emit()
        
        try:
            # 调用同步函数
            result = self._sync_func(self._store_id)
            
            # 转换为 SyncResult
            sync_result = SyncResult(
                success=True,
                total=result.total if hasattr(result, 'total') else 0,
                new_orders=result.new_orders if hasattr(result, 'new_orders') else 0,
                updated_orders=result.updated_orders if hasattr(result, 'updated_orders') else 0,
                errors=result.errors if hasattr(result, 'errors') else [],
            )
            
            self.sync_completed.emit(sync_result)
            
        except Exception as e:
            self.sync_error.emit(str(e))
            self.sync_completed.emit(SyncResult(
                success=False,
                errors=[str(e)],
            ))


class SyncScheduler(QObject):
    """同步调度器 - 管理自动同步任务"""
    
    # 信号
    sync_started = pyqtSignal()
    sync_completed = pyqtSignal(object)  # SyncResult
    sync_error = pyqtSignal(str)
    config_changed = pyqtSignal(object)  # SyncConfig
    
    def __init__(self, sync_func: Callable, parent=None):
        """
        初始化同步调度器
        
        Args:
            sync_func: 同步函数，接受 store_id 参数
            parent: 父对象
        """
        super().__init__(parent)
        
        self._sync_func = sync_func
        self._config = SyncConfig()
        self._last_sync: Optional[datetime] = None
        self._is_syncing = False
        
        # 定时器
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_timer_timeout)
        
        # 工作线程
        self._worker: Optional[SyncWorker] = None
    
    def get_config(self) -> SyncConfig:
        """获取当前配置"""
        return SyncConfig(
            enabled=self._config.enabled,
            interval_minutes=self._config.interval_minutes,
            sync_pending_only=self._config.sync_pending_only,
            notify_new_orders=self._config.notify_new_orders,
        )
    
    def set_config(self, config: SyncConfig):
        """设置配置"""
        self._config = config
        self.config_changed.emit(config)
        
        # 根据配置启动或停止定时器
        if config.enabled:
            self.start()
        else:
            self.stop()

    def start(self):
        """启动自动同步"""
        if not self._config.enabled:
            return
        
        interval_ms = self._config.interval_minutes * 60 * 1000
        self._timer.start(interval_ms)
    
    def stop(self):
        """停止自动同步"""
        self._timer.stop()
    
    def is_running(self) -> bool:
        """检查是否正在运行"""
        return self._timer.isActive()
    
    def is_syncing(self) -> bool:
        """检查是否正在同步"""
        return self._is_syncing
    
    def get_last_sync_time(self) -> Optional[datetime]:
        """获取上次同步时间"""
        return self._last_sync
    
    def sync_now(self, store_id: Optional[str] = None):
        """立即执行同步
        
        Args:
            store_id: 店铺ID，None表示同步所有店铺
        """
        if self._is_syncing:
            return
        
        self._is_syncing = True
        
        # 创建工作线程
        self._worker = SyncWorker(self._sync_func, self)
        self._worker.set_store_id(store_id)
        
        # 连接信号
        self._worker.sync_started.connect(self._on_sync_started)
        self._worker.sync_completed.connect(self._on_sync_completed)
        self._worker.sync_error.connect(self._on_sync_error)
        self._worker.finished.connect(self._on_worker_finished)
        
        # 启动线程
        self._worker.start()
    
    def _on_timer_timeout(self):
        """定时器触发"""
        self.sync_now()
    
    def _on_sync_started(self):
        """同步开始"""
        self.sync_started.emit()
    
    def _on_sync_completed(self, result: SyncResult):
        """同步完成"""
        self._last_sync = datetime.now()
        self._is_syncing = False
        self.sync_completed.emit(result)
    
    def _on_sync_error(self, error: str):
        """同步错误"""
        self._is_syncing = False
        self.sync_error.emit(error)
    
    def _on_worker_finished(self):
        """工作线程完成"""
        if self._worker:
            self._worker.deleteLater()
            self._worker = None
    
    def set_interval(self, minutes: int):
        """设置同步间隔（分钟）"""
        self._config.interval_minutes = minutes
        
        if self._timer.isActive():
            # 重新启动定时器以应用新间隔
            self._timer.stop()
            interval_ms = minutes * 60 * 1000
            self._timer.start(interval_ms)
    
    def set_enabled(self, enabled: bool):
        """设置是否启用"""
        self._config.enabled = enabled
        
        if enabled:
            self.start()
        else:
            self.stop()
    
    def cleanup(self):
        """清理资源"""
        self.stop()
        
        if self._worker and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait(5000)  # 等待最多5秒
