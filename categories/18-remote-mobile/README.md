# 18. 远程与移动端 / Remote & Mobile

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/18-remote-mobile/`).

- **Official Category ID**: `remote-mobile`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`api-retry-matrix`](./api-retry-matrix/) | 弱网重试退避与熔断策略规划器 / Mobile Flaky-Network Retry & Circuit Planner | `cloud_mcp` | `MIT` | 规划移动端弱网下不同 HTTP 方法与状态码的重试矩阵，生成指数退避计划，模拟熔断器三态切换并评估重试风暴放大倍数。 |
| [`api-version-sunset`](./api-version-sunset/) | 移动端老版本兼容与下线矩阵管理器 / Mobile Client Version & Deprecation Matrix | `cloud_mcp` | `MIT` | 建立移动端活跃版本与后端 API 废弃/下线日期映射矩阵，判定强更与软提醒策略，量化强更影响面并生成分阶段下线通告。 |
| [`app-store-meta-qa`](./app-store-meta-qa/) | 应用商店上架文案与素材规范审计器 / iOS/Android Store Listing Metadata Auditor | `cloud_mcp` | `MIT` | 审计 iOS App Store 与 Google Play 上架标题、副标题、关键词字节上限、双语更新日志、截图尺寸规范与占位符风险。 |
| [`ble-gatt-profile`](./ble-gatt-profile/) | 低功耗蓝牙 GATT 服务描述建模器 / BLE GATT Service & Characteristic Modeler | `local_bridge` | `MIT` | 校验声明式低功耗蓝牙 GATT 服务与特征 UUID、属性与权限位掩码、ATT MTU 载荷分片计算，并生成结构化 Markdown/J |
| [`cdn-origin-shield`](./cdn-origin-shield/) | 边缘回源保护与缓存键清理规划器 / Origin Shield, Cache-Key & Purge Planner | `cloud_mcp` | `MIT` | 分析 CDN 缓存键查询参数碎片化膨胀，评估 Surrogate-Key 刷新爆炸半径，并建模边缘回源保护层的回源收敛比。 |
| [`cron-tz-scheduler`](./cron-tz-scheduler/) | 跨时区 Cron 与维护窗口规划器 / Global Timezone Cron & Window Planner | `cloud_mcp` | `MIT` | 基于 IANA 时区解析 5 字段 Cron 表达式，检测夏令时跳过与重复触发风险，并为多区域运维推荐低峰维护窗口。 |
| [`deep-link-builder`](./deep-link-builder/) | 渠道参数 UTM 与应用深链合规生成器 / UTM, Campaign & App Deep-Link Studio | `cloud_mcp` | `MIT` | 生成规范化 UTM 渠道参数与应用深链 URL，支持参数字典序归一化、长度字符集与敏感信息检查及批量链接冲突检测。 |
| [`deeplink-route-qa`](./deeplink-route-qa/) | 移动端深链与路由映射审计器 / Universal Link, App Link & Scheme Auditor | `cloud_mcp` | `MIT` | 审计 Apple AASA 通用链接、Android assetlinks.json 与自定义 Scheme 路由表，检测通配冲突、兜底 |
| [`device-handoff-qr`](./device-handoff-qr/) | 跨设备二维码接力封包器 / Device Handoff QR | `cloud_mcp` | `MIT` | 跨设备上下文、URL 与代码片段接力封包器，支持压缩 payload、QR 友好分片编码、SHA-256/HMAC 完整性签名校验及接收 |
| [`edge-cache-policy`](./edge-cache-policy/) | HTTP 缓存控制与边缘节点策略规划器 / HTTP Cache-Control & CDN Header Planner | `cloud_mcp` | `MIT` | 校验多路由 HTTP Cache-Control、ETag、Vary 与 stale-while-revalidate 策略，识别敏感响 |
| [`edge-cors-matrix`](./edge-cors-matrix/) | 多源站 CORS 预检与响应头合规审计器 / Multi-Origin CORS Preflight & Header QA | `cloud_mcp` | `MIT` | 审计多源站 CORS 策略中的通配符加凭证漏洞、null 与 HTTP 非加密源及高危方法，仿真浏览器 OPTIONS 预检矩阵与响应头 |
| [`edge-geo-latency`](./edge-geo-latency/) | 多区域边缘节点地理时延估算器 / Multi-Region Edge PoP Latency Estimator | `cloud_mcp` | `MIT` | 基于 Haversine 球面距离与光纤传输模型估算多区域用户到候选边缘节点的 RTT 时延、容灾回退增量及最优 k-PoP 贪心选址方 |
| [`edge-rate-limiter`](./edge-rate-limiter/) | 多区域边缘限流同步与超发误差模拟器 / Multi-Region Rate-Limit Sync & Quota Lab | `cloud_mcp` | `MIT` | 模拟多区域边缘节点在集中式、Gossip、本地突发及混合限流策略下的一致性漂移与超发误差，计算理论超发上界并规划全局配额分配。 |
| [`edge-ttl-matrix`](./edge-ttl-matrix/) | 浏览器边缘源站三级缓存 TTL 矩阵规划器 / Multi-Tier Browser/CDN/Origin TTL Matrix | `cloud_mcp` | `MIT` | 评估浏览器、边缘节点与源站三级缓存 TTL 层级关系，预防客户端陈旧钉死、鉴权泄露与同步过期惊群并生成标准缓存响应头。 |
| [`jwt-claims-audit`](./jwt-claims-audit/) | 离线 JWT 头部与声明合规审计器 / Offline JWT Header & Claims Policy Auditor | `cloud_mcp` | `MIT` | 基于纯 Python base64url 实现离线解码与审计 JWT 头部及声明，识别 alg:none、过期与超长有效期、远程头部注入 |
| [`lan-qr-remote-ui`](./lan-qr-remote-ui/) | 离线局域网二维码远程面板 / LAN QR Remote UI | `local_bridge` | `MIT` | 离线移动端远程控制状态面板 HTML 生成器，内置纯 Python 内联 SVG 配对二维码与 HMAC 签名配对令牌 TTL 校验（零 |
| [`mobile-a11y-tap`](./mobile-a11y-tap/) | 移动端触控热区间距与拇指区审计器 / Touch-Target Spacing & Thumb-Zone Auditor | `cloud_mcp` | `MIT` | 检查移动端 UI 控件矩形是否符合 44/48pt 最小触控尺寸，检测重叠与过密间距，评估单手拇指可达区并输出零依赖 SVG 热力预览。 |
| [`mobile-app-links`](./mobile-app-links/) | 双端深链路由覆盖与降级网页审计器 / iOS/Android Route Conflict & Fallback QA | `cloud_mcp` | `MIT` | 交叉校验 iOS 通用链接路径、Android Intent 过滤模式与 Web 降级路由，识别双端不一致、通配遮蔽冲突与死链缺口。 |
| [`mobile-biometric-qa`](./mobile-biometric-qa/) | 移动端会话超时与锁屏回退流审计器 / Mobile Session Timeout & Lock-Flow Auditor | `cloud_mcp` | `MIT` | 审计移动端会话超时与生物识别锁屏策略，检查后台模糊、PIN 回退、失败锁定上限、离线宽限期及令牌刷新竞态风险。 |
| [`mobile-bundle-qa`](./mobile-bundle-qa/) | 移动端静态资源体积格式与重复审计器 / App Asset Weight, Format & Dup Auditor | `cloud_mcp` | `MIT` | 审计移动端静态资源清单中的超大文件、过时位图格式、重复哈希资源与模块包体预算超限，并估算 WebP/AVIF/SVG 转换可节省字节数。 |
| [`mobile-bw-budget`](./mobile-bw-budget/) | 移动端弱网载荷与时延预算器 / Mobile Network Payload & Latency Budgeter | `cloud_mcp` | `MIT` | 模拟 3G、慢速 4G、4G 与 5G 网络下的握手、RTT 与载荷传输时延预算，标记超额资源并给出压缩及分片优化建议。 |
| [`mobile-cache-ttl`](./mobile-cache-ttl/) | 移动端接口缓存保鲜与弱网兜底规划器 / Mobile API Cache-Freshness & Stale QA | `cloud_mcp` | `MIT` | 审计移动端接口缓存的 TTL 保鲜度、隐私安全、SWR 宽限窗与弱网离线兜底覆盖，估算蜂窝流量节省比例并生成标准 Cache-Contr |
| [`mobile-card-bridge`](./mobile-card-bridge/) | 移动端轻指令与审批卡片桥 / Mobile-First Command & Approval Bridge | `hybrid` | `MIT` | 构建零 CDN 移动端视口审批卡片（HTML/JSON），支持调用方临时密钥 HMAC-SHA256 TTL 令牌签名与常量时间验签，并 |
| [`mobile-crash-group`](./mobile-crash-group/) | 移动端崩溃堆栈归一化与聚类器 / Mobile Stacktrace Normalizer & Crash Grouper | `cloud_mcp` | `MIT` | 对 iOS、Android 与 JS 崩溃堆栈进行地址偏移与行号归一化处理，生成稳定指纹聚类并输出按影响面排序的分诊摘要。 |
| [`mobile-deep-qr`](./mobile-deep-qr/) | 多端下载与深链二维码落地卡片生成器 / App-Link Universal QR & Fallback Sheet | `cloud_mcp` | `MIT` | 生成零 CDN 内联 SVG 矩阵二维码的多端下载与深链落地卡片 HTML，校验通用链接回退完整性并导出 iOS/Android 域名关 |
