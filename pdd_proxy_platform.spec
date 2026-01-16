# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for 拼多多代买管理平台

Usage:
    pyinstaller pdd_proxy_platform.spec

This will create a Windows executable in the dist/ folder.
"""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

# 获取项目根目录
project_root = Path(SPECPATH)

playwright_datas, playwright_binaries, playwright_hiddenimports = collect_all('playwright')

# 分析主入口
a = Analysis(
    ['src/main.py'],
    pathex=[str(project_root)],
    binaries=[] + playwright_binaries,
    datas=[
        # 包含资源文件
        ('src/ui/resources', 'src/ui/resources'),
    ] + playwright_datas,
    hiddenimports=[
        # PyQt6 相关
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'PyQt6.QtCharts',
        'PyQt6.sip',
        # SQLAlchemy 相关
        'sqlalchemy.sql.default_comparator',
        'sqlalchemy.ext.baked',
        # 加密相关
        'cryptography.hazmat.primitives.kdf.pbkdf2',
        'cryptography.hazmat.backends.openssl',
        # 其他
        'httpx',
        'beautifulsoup4',
        'bs4',
        'openpyxl',
        # 项目模块
        'src.models',
        'src.models.database',
        'src.models.store',
        'src.models.order',
        'src.models.logistics',
        'src.models.product',
        'src.models.config',
        'src.services',
        'src.services.security_service',
        'src.services.store_service',
        'src.services.order_service',
        'src.services.crawler_service',
        'src.services.proxy_order_service',
        'src.services.logistics_service',
        'src.services.report_service',
        'src.services.sync_scheduler',
        'src.crawlers',
        'src.crawlers.base_crawler',
        'src.crawlers.taobao_crawler',
        'src.crawlers.alibaba_crawler',
        'src.crawlers.jd_crawler',
        'src.ui',
        'src.ui.main_window',
        'src.ui.login_dialog',
        'src.ui.views',
        'src.ui.views.store_view',
        'src.ui.views.order_view',
        'src.ui.views.search_view',
        'src.ui.views.match_view',
        'src.ui.views.logistics_view',
        'src.ui.views.dashboard_view',
        'src.ui.views.report_view',
        'src.ui.views.settings_view',
        'src.utils',
        'src.utils.config',
        'src.utils.logger',
    ] + playwright_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 排除测试相关
        'pytest',
        'hypothesis',
        'pytest_cov',
        'pytest_asyncio',
        # 排除开发工具
        'IPython',
        'jupyter',
        'notebook',
        # 排除不需要的大型库
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
        'tkinter',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

# 创建 PYZ 归档
pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=None,
)

# 创建可执行文件
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='拼多多代买管理平台',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # 不显示控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # 可以添加图标: icon='path/to/icon.ico'
)

# 收集所有文件
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='拼多多代买管理平台',
)
