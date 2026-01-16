# Requirements Document

## Introduction

本功能重做商品爬取功能，将现有的 Playwright 内置 Chromium 浏览器替换为用户本地安装的 Google Chrome 浏览器，实现有头爬虫模式。这样可以利用用户已有的浏览器配置、登录状态和 Cookie，提高爬虫的稳定性和反爬能力。

## Glossary

- **Chrome_Browser**: 用户本地安装的 Google Chrome 浏览器
- **Headed_Mode**: 有头模式，浏览器窗口可见，用户可以看到爬取过程
- **User_Data_Dir**: Chrome 用户数据目录，存储浏览器配置、Cookie、登录状态等
- **Crawler_Service**: 爬虫服务，负责协调各平台爬虫进行商品搜索和详情获取
- **Base_Crawler**: 基础爬虫抽象类，定义爬虫的通用接口和行为
- **Chrome_Path**: Chrome 浏览器可执行文件的路径
- **Profile_Directory**: Chrome 配置文件目录，用于隔离不同平台的浏览器状态

## Requirements

### Requirement 1: Chrome 浏览器路径检测与配置

**User Story:** As a 用户, I want 系统自动检测或手动配置本地 Chrome 浏览器路径, so that 爬虫可以使用我本地的 Chrome 浏览器。

#### Acceptance Criteria

1. WHEN 系统启动时, THE Chrome_Path_Detector SHALL 自动检测 Windows 系统上常见的 Chrome 安装路径
2. WHEN 自动检测失败时, THE System SHALL 允许用户手动配置 Chrome 浏览器路径
3. WHEN 用户配置 Chrome 路径后, THE System SHALL 验证该路径是否为有效的 Chrome 可执行文件
4. IF Chrome 路径无效或不存在, THEN THE System SHALL 返回明确的错误信息并提示用户重新配置
5. WHEN Chrome 路径配置成功后, THE System SHALL 将路径持久化存储到配置中

### Requirement 2: 有头模式浏览器启动

**User Story:** As a 用户, I want 爬虫使用有头模式启动 Chrome 浏览器, so that 我可以看到爬取过程并在需要时手动处理验证码。

#### Acceptance Criteria

1. WHEN 爬虫初始化时, THE Base_Crawler SHALL 使用本地 Chrome 浏览器而非内置 Chromium
2. THE Base_Crawler SHALL 默认以有头模式（headless=False）启动浏览器
3. WHEN 浏览器启动时, THE System SHALL 应用反检测配置以避免被识别为自动化工具
4. WHEN 浏览器启动时, THE System SHALL 设置合适的窗口大小和视口配置
5. IF 浏览器启动失败, THEN THE System SHALL 返回包含具体原因的错误信息

### Requirement 3: 用户数据目录管理

**User Story:** As a 用户, I want 每个平台使用独立的浏览器配置文件, so that 不同平台的登录状态和 Cookie 互不干扰。

#### Acceptance Criteria

1. THE System SHALL 为每个来源平台（淘宝、1688、京东）创建独立的 Profile_Directory
2. WHEN 爬虫启动时, THE System SHALL 使用对应平台的 Profile_Directory 启动浏览器
3. WHEN 用户在浏览器中登录平台账号后, THE System SHALL 自动保存登录状态到 Profile_Directory
4. WHEN 下次启动爬虫时, THE System SHALL 自动加载之前保存的登录状态
5. THE System SHALL 将 Profile_Directory 存储在用户应用数据目录下

### Requirement 4: 平台登录功能

**User Story:** As a 用户, I want 能够打开浏览器登录各平台账号, so that 爬虫可以使用我的登录状态访问需要登录的页面。

#### Acceptance Criteria

1. WHEN 用户请求登录某平台时, THE System SHALL 打开 Chrome 浏览器并导航到该平台的登录页面
2. THE System SHALL 等待用户完成登录操作
3. WHEN 用户关闭浏览器窗口时, THE System SHALL 自动保存登录状态
4. THE System SHALL 提供检查各平台登录状态的功能
5. WHEN 登录状态过期时, THE System SHALL 提示用户重新登录

### Requirement 5: 商品搜索功能

**User Story:** As a 用户, I want 使用本地 Chrome 浏览器搜索商品, so that 可以利用已登录状态获取更完整的商品信息。

#### Acceptance Criteria

1. WHEN 用户发起商品搜索时, THE Crawler_Service SHALL 使用本地 Chrome 浏览器执行搜索
2. THE Crawler_Service SHALL 支持按关键词搜索商品
3. THE Crawler_Service SHALL 支持按价格、销量排序搜索结果
4. WHEN 搜索完成后, THE System SHALL 返回包含商品标题、价格、销量、店铺名、图片等信息的结果列表
5. IF 搜索过程中触发反爬检测, THEN THE System SHALL 暂停并等待用户手动处理验证码

### Requirement 6: 商品详情获取功能

**User Story:** As a 用户, I want 获取商品的详细信息, so that 我可以了解商品的规格、价格等详细数据。

#### Acceptance Criteria

1. WHEN 用户请求商品详情时, THE Crawler_Service SHALL 导航到商品页面并解析详情
2. THE System SHALL 获取商品的标题、价格、原价、销量、店铺名、店铺评分、图片、规格等信息
3. IF 商品页面需要登录才能查看, THEN THE System SHALL 提示用户先登录对应平台
4. IF 页面结构发生变化导致解析失败, THEN THE System SHALL 返回明确的错误信息

### Requirement 7: 反爬检测与手动验证

**User Story:** As a 用户, I want 系统能检测反爬并允许我手动处理, so that 爬虫可以在遇到验证码时继续工作。

#### Acceptance Criteria

1. THE System SHALL 在每次页面加载后检查是否触发反爬检测
2. WHEN 检测到验证码或登录要求时, THE System SHALL 暂停自动操作
3. THE System SHALL 在有头模式下等待用户手动完成验证
4. WHEN 用户完成验证后, THE System SHALL 自动继续执行爬取任务
5. IF 用户在指定时间内未完成验证, THEN THE System SHALL 返回超时错误

### Requirement 8: 配置界面集成

**User Story:** As a 用户, I want 在设置界面配置 Chrome 路径和管理平台登录, so that 我可以方便地管理爬虫配置。

#### Acceptance Criteria

1. THE Settings_View SHALL 提供 Chrome 浏览器路径配置选项
2. THE Settings_View SHALL 提供浏览按钮让用户选择 Chrome 可执行文件
3. THE Settings_View SHALL 显示各平台的登录状态
4. THE Settings_View SHALL 提供各平台的登录按钮
5. WHEN 用户修改配置后, THE System SHALL 立即保存并应用新配置
