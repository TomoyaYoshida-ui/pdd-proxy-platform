#!/usr/bin/env python
"""
构建脚本 - 打包拼多多代买管理平台为Windows可执行文件

Usage:
    python build.py [--onefile] [--clean]

Options:
    --onefile   打包为单个可执行文件（较大但便于分发）
    --clean     构建前清理旧的构建文件
"""

import os
import sys
import shutil
import subprocess
import argparse
from pathlib import Path


def clean_build_dirs():
    """清理构建目录"""
    dirs_to_clean = ['build', 'dist', '__pycache__']
    
    for dir_name in dirs_to_clean:
        if os.path.exists(dir_name):
            print(f"清理目录: {dir_name}")
            shutil.rmtree(dir_name)
    
    # 清理 .pyc 文件
    for root, dirs, files in os.walk('.'):
        for file in files:
            if file.endswith('.pyc'):
                os.remove(os.path.join(root, file))
        for dir_name in dirs:
            if dir_name == '__pycache__':
                shutil.rmtree(os.path.join(root, dir_name))


def check_pyinstaller():
    """检查 PyInstaller 是否已安装"""
    try:
        import PyInstaller
        print(f"PyInstaller 版本: {PyInstaller.__version__}")
        return True
    except ImportError:
        print("错误: PyInstaller 未安装")
        print("请运行: pip install pyinstaller")
        return False


def build_app(onefile=False):
    """构建应用"""
    if not check_pyinstaller():
        return False
    
    print("\n开始构建应用...")
    
    if onefile:
        # 单文件模式
        cmd = [
            sys.executable, '-m', 'PyInstaller',
            '--onefile',
            '--windowed',
            '--name', '拼多多代买管理平台',
            '--add-data', 'src/ui/resources;src/ui/resources',
            '--collect-submodules', 'playwright',
            '--collect-data', 'playwright',
            '--collect-binaries', 'playwright',
            '--hidden-import', 'PyQt6.QtCore',
            '--hidden-import', 'PyQt6.QtGui',
            '--hidden-import', 'PyQt6.QtWidgets',
            '--hidden-import', 'PyQt6.QtCharts',
            '--hidden-import', 'sqlalchemy.sql.default_comparator',
            '--hidden-import', 'cryptography.hazmat.primitives.kdf.pbkdf2',
            '--exclude-module', 'pytest',
            '--exclude-module', 'hypothesis',
            '--exclude-module', 'matplotlib',
            '--exclude-module', 'numpy',
            '--exclude-module', 'pandas',
            'src/main.py'
        ]
    else:
        # 使用 spec 文件
        cmd = [
            sys.executable, '-m', 'PyInstaller',
            'pdd_proxy_platform.spec',
            '--noconfirm',
        ]
    
    print(f"执行命令: {' '.join(cmd)}")
    
    result = subprocess.run(cmd, capture_output=False)
    
    if result.returncode == 0:
        print("\n构建成功!")
        if onefile:
            print(f"可执行文件位置: dist/拼多多代买管理平台.exe")
        else:
            print(f"应用目录位置: dist/拼多多代买管理平台/")
        return True
    else:
        print("\n构建失败!")
        return False


def main():
    parser = argparse.ArgumentParser(description='构建拼多多代买管理平台')
    parser.add_argument('--onefile', action='store_true', 
                        help='打包为单个可执行文件')
    parser.add_argument('--clean', action='store_true',
                        help='构建前清理旧的构建文件')
    
    args = parser.parse_args()
    
    print("=" * 50)
    print("拼多多代买管理平台 - 构建脚本")
    print("=" * 50)
    
    if args.clean:
        print("\n清理旧的构建文件...")
        clean_build_dirs()
    
    success = build_app(onefile=args.onefile)
    
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
