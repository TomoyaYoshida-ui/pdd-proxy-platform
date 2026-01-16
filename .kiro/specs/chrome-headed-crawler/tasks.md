# Implementation Plan: Chrome Headed Crawler

## Overview

本实现计划将现有的 Playwright 内置 Chromium 爬虫替换为使用本地 Google Chrome 浏览器的有头爬虫。实现按照组件依赖顺序进行，从底层工具类开始，逐步构建到服务层和 UI 层。

## Tasks

- [x] 1. 实现 Chrome 路径检测器
  - [x] 1.1 创建 ChromePathDetector 类
    - 在 `src/utils/chrome_detector.py` 创建检测器
    - 实现 Windows 常见路径检测逻辑
    - 实现路径验证和版本获取功能
    - _Requirements: 1.1, 1.3, 1.4_

  - [x] 1.2 编写 Chrome 路径验证属性测试
    - **Property 1: Chrome 路径验证一致性**
    - **Validates: Requirements 1.3, 1.4**

- [x] 2. 实现配置目录管理器
  - [x] 2.1 创建 ProfileDirectoryManager 类
    - 在 `src/utils/profile_manager.py` 创建管理器
    - 实现平台配置目录的创建、获取、清除功能
    - 确保目录位于 %APPDATA%/PddProxyPlatform/browser_profiles
    - _Requirements: 3.1, 3.5_

  - [x] 2.2 编写平台配置目录属性测试
    - **Property 3: 平台配置目录唯一性**
    - **Property 4: 配置目录位置正确性**
    - **Validates: Requirements 3.1, 3.5**

- [x] 3. 实现浏览器管理器
  - [x] 3.1 创建 BrowserManager 类
    - 在 `src/utils/browser_manager.py` 创建管理器
    - 实现使用本地 Chrome 启动浏览器的逻辑
    - 实现反检测配置
    - 实现页面导航和等待功能
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 4. 更新数据模型
  - [x] 4.1 创建 ChromeConfigModel
    - 在 `src/models/config.py` 添加 Chrome 配置模型
    - 添加数据库迁移逻辑
    - _Requirements: 1.5_

  - [x] 4.2 编写配置持久化属性测试
    - **Property 2: Chrome 配置持久化 Round-Trip**
    - **Validates: Requirements 1.5, 8.5**

- [x] 5. Checkpoint - 确保基础组件测试通过
  - 运行所有属性测试和单元测试
  - 确保基础组件功能正常

- [x] 6. 更新基础爬虫类
  - [x] 6.1 修改 BaseCrawler 使用本地 Chrome
    - 修改 `src/crawlers/base_crawler.py`
    - 集成 BrowserManager 和 ProfileDirectoryManager
    - 更新 initialize() 方法使用本地 Chrome
    - 保持现有 API 接口不变
    - _Requirements: 2.1, 2.2, 3.2, 3.3, 3.4_

  - [x] 6.2 编写商品数据完整性属性测试
    - **Property 5: 商品数据完整性**
    - **Validates: Requirements 5.4, 6.2**

- [x] 7. 创建 Chrome 路径服务
  - [x] 7.1 创建 ChromePathService 类
    - 在 `src/services/chrome_path_service.py` 创建服务
    - 实现 Chrome 路径的获取、设置、自动检测功能
    - 集成 ChromePathDetector 和数据库存储
    - _Requirements: 1.1, 1.2, 1.5_

- [x] 8. 更新爬虫服务
  - [x] 8.1 修改 CrawlerService 集成 Chrome 配置
    - 修改 `src/services/crawler_service.py`
    - 集成 ChromePathService
    - 更新 _create_crawler 方法使用本地 Chrome 路径
    - _Requirements: 5.1, 5.2, 5.3_

  - [x] 8.2 实现平台登录功能
    - 更新 open_platform_login 方法
    - 实现登录状态检查功能
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

- [x] 9. Checkpoint - 确保服务层测试通过
  - 运行所有测试
  - 验证爬虫服务功能正常

- [x] 10. 更新设置界面
  - [x] 10.1 添加 Chrome 配置 UI
    - 修改 `src/ui/views/settings_view.py`
    - 添加 Chrome 路径配置区域
    - 添加浏览按钮和路径验证反馈
    - _Requirements: 8.1, 8.2_

  - [x] 10.2 添加平台登录状态 UI
    - 添加各平台登录状态显示
    - 添加登录按钮
    - _Requirements: 8.3, 8.4, 8.5_

- [x] 11. Final Checkpoint - 完整功能验证
  - 运行所有测试确保通过
  - 验证 UI 功能正常
  - 确保向后兼容性

## Notes

- 实现顺序按照组件依赖关系设计，确保每个步骤都可以独立测试
- 保持现有 API 接口不变，确保向后兼容
- 属性测试使用 hypothesis 库，每个测试至少运行 100 次迭代
- 所有测试任务都是必须执行的
