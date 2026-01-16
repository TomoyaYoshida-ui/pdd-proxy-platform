# Requirements Document

## Introduction

拼多多代买管理平台是一款桌面软件，帮助中间商管理多个拼多多店铺的订单，并从其他电商平台（如淘宝、1688、京东等）爬取商品信息，选择合适的商品进行代下单，从中赚取差价。

## Glossary

- **Platform**: 拼多多代买管理平台桌面软件
- **PDD_Store**: 用户在拼多多上的店铺
- **PDD_Order**: 买家在拼多多店铺下的订单
- **Source_Platform**: 商品来源平台（如淘宝、1688、京东等）
- **Source_Product**: 从来源平台爬取的商品信息
- **Proxy_Order**: 在来源平台代下的订单
- **Price_Diff**: 拼多多售价与来源平台采购价之间的差价（利润）
- **Order_Status**: 订单状态（待处理、已匹配、已下单、已发货、已完成）

## Requirements

### Requirement 1: 店铺管理

**User Story:** 作为中间商，我想要管理多个拼多多店铺账号，以便统一查看和处理所有店铺的订单。

#### Acceptance Criteria

1. WHEN 用户添加新店铺 THEN THE Platform SHALL 保存店铺的授权信息并验证连接有效性
2. WHEN 用户查看店铺列表 THEN THE Platform SHALL 显示所有已添加店铺的名称、状态和订单统计
3. WHEN 店铺授权过期 THEN THE Platform SHALL 提醒用户重新授权
4. IF 店铺连接失败 THEN THE Platform SHALL 显示错误信息并提供重试选项

### Requirement 2: 订单同步与管理

**User Story:** 作为中间商，我想要自动同步拼多多店铺的新订单，以便及时处理买家的购买需求。

#### Acceptance Criteria

1. WHEN 平台启动或定时触发 THEN THE Platform SHALL 自动从所有已连接店铺拉取新订单
2. WHEN 新订单被同步 THEN THE Platform SHALL 解析订单中的商品信息、收货地址和买家备注
3. WHEN 用户查看订单列表 THEN THE Platform SHALL 按状态、店铺、时间等维度筛选和排序订单
4. WHEN 订单状态变更 THEN THE Platform SHALL 更新本地数据并同步显示最新状态
5. THE Platform SHALL 持久化存储所有订单数据到本地数据库

### Requirement 3: 商品爬取与搜索

**User Story:** 作为中间商，我想要从多个来源平台搜索和爬取商品信息，以便找到价格最优的货源。

#### Acceptance Criteria

1. WHEN 用户输入商品关键词或链接 THEN THE Platform SHALL 从配置的来源平台爬取匹配商品列表
2. WHEN 商品列表返回 THEN THE Platform SHALL 显示商品标题、价格、销量、店铺评分等关键信息
3. WHEN 用户选择商品 THEN THE Platform SHALL 自动计算与拼多多售价的差价（预估利润）
4. IF 爬取失败或被反爬 THEN THE Platform SHALL 显示错误信息并建议更换代理或稍后重试
5. THE Platform SHALL 支持配置多个来源平台的爬取优先级

### Requirement 4: 订单匹配与代下单

**User Story:** 作为中间商，我想要将拼多多订单与来源平台商品匹配并代下单，以便完成采购流程。

#### Acceptance Criteria

1. WHEN 用户为订单选择来源商品 THEN THE Platform SHALL 记录匹配关系并更新订单状态为"已匹配"
2. WHEN 用户确认代下单 THEN THE Platform SHALL 自动填充收货地址到来源平台并创建采购订单
3. WHEN 代下单成功 THEN THE Platform SHALL 记录来源订单号并更新状态为"已下单"
4. WHEN 代下单失败 THEN THE Platform SHALL 显示失败原因并保留订单为"待处理"状态
5. THE Platform SHALL 支持批量匹配和批量下单操作

### Requirement 5: 物流跟踪与同步

**User Story:** 作为中间商，我想要跟踪来源平台的物流信息并同步到拼多多订单，以便买家能查看发货状态。

#### Acceptance Criteria

1. WHEN 来源订单发货 THEN THE Platform SHALL 自动获取物流单号和物流公司信息
2. WHEN 物流信息获取成功 THEN THE Platform SHALL 自动将物流信息同步到对应的拼多多订单
3. WHEN 物流同步成功 THEN THE Platform SHALL 更新订单状态为"已发货"
4. IF 物流同步失败 THEN THE Platform SHALL 记录失败原因并支持手动重试
5. WHEN 用户查看订单详情 THEN THE Platform SHALL 显示完整的物流轨迹信息

### Requirement 6: 利润统计与报表

**User Story:** 作为中间商，我想要查看利润统计和经营报表，以便了解业务盈利情况。

#### Acceptance Criteria

1. WHEN 用户查看仪表盘 THEN THE Platform SHALL 显示今日/本周/本月的订单数、销售额和利润
2. WHEN 用户查看订单报表 THEN THE Platform SHALL 按时间范围统计每笔订单的售价、成本和利润
3. WHEN 用户导出报表 THEN THE Platform SHALL 生成Excel或CSV格式的详细报表文件
4. THE Platform SHALL 实时计算并显示每个店铺的利润贡献占比

### Requirement 7: 系统配置与安全

**User Story:** 作为中间商，我想要配置系统参数和保护账号安全，以便软件稳定安全运行。

#### Acceptance Criteria

1. WHEN 用户配置来源平台 THEN THE Platform SHALL 保存平台账号、代理设置和爬取频率
2. WHEN 用户设置自动同步 THEN THE Platform SHALL 按配置的时间间隔自动执行订单同步
3. THE Platform SHALL 加密存储所有敏感信息（账号密码、授权令牌等）
4. WHEN 用户首次启动 THEN THE Platform SHALL 要求设置主密码保护软件访问
5. IF 连续多次密码错误 THEN THE Platform SHALL 锁定软件并要求等待一段时间后重试
