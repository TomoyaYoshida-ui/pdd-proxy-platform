# 构建指南

本文档说明如何将拼多多代买管理平台打包为 Windows 可执行文件。

## 前置要求

1. Python 3.11 或更高版本
2. 所有项目依赖已安装

## 安装构建依赖

```bash
pip install -r requirements.txt
```

或者只安装 PyInstaller：

```bash
pip install pyinstaller>=6.0.0
```

## 构建方法

### 方法一：使用构建脚本（推荐）

```bash
# 标准构建（生成目录）
python build.py

# 单文件构建（生成单个 exe）
python build.py --onefile

# 清理后构建
python build.py --clean
```

### 方法二：直接使用 PyInstaller

```bash
# 使用 spec 文件构建
pyinstaller pdd_proxy_platform.spec

# 或者直接构建
pyinstaller --windowed --name "拼多多代买管理平台" src/main.py
```

## 构建输出

构建完成后，可执行文件位于：

- 标准构建：`dist/拼多多代买管理平台/拼多多代买管理平台.exe`
- 单文件构建：`dist/拼多多代买管理平台.exe`

## 分发

### 标准构建分发

将整个 `dist/拼多多代买管理平台/` 目录打包为 ZIP 文件分发。

### 单文件分发

直接分发 `dist/拼多多代买管理平台.exe` 文件。

## 注意事项

1. **Playwright 浏览器**：爬虫功能需要 Playwright 浏览器。首次运行时需要安装：
   ```bash
   playwright install chromium
   ```

2. **数据库文件**：应用会在运行目录创建 SQLite 数据库文件 `pdd_proxy.db`。

3. **杀毒软件**：某些杀毒软件可能会误报 PyInstaller 打包的程序，可能需要添加白名单。

4. **Windows Defender**：如果 Windows Defender 阻止运行，可以在"病毒和威胁防护"设置中添加排除项。

## 故障排除

### 构建失败

1. 确保所有依赖已正确安装
2. 尝试清理后重新构建：`python build.py --clean`
3. 检查 Python 版本是否为 3.11+

### 运行时错误

1. 检查是否缺少 DLL 文件
2. 确保 Visual C++ Redistributable 已安装
3. 查看应用日志文件

### 模块未找到

如果运行时提示模块未找到，在 `pdd_proxy_platform.spec` 的 `hiddenimports` 列表中添加缺失的模块。
