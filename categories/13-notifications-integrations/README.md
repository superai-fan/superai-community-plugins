# 13. 通知与集成 / Notifications & Integrations

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/13-notifications-integrations/`).

- **Official Category ID**: `notifications-integrations`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`alert-dedup-sim`](./alert-dedup-sim/) | 告警风暴聚合窗口与冷却抑制模拟器 / Alert Storm Aggregation & Cooldown Sim | `cloud_mcp` | `MIT` | 离线回放告警风暴事件流，对比聚合等待窗口、冷却抑制期与重复提醒间隔，量化告警降噪比与响应延迟权衡。 |
| [`alert-fatigue-kpi`](./alert-fatigue-kpi/) | 告警噪音率与可操作性度量看板 / On-Call Alert Noise & Actionability KPI | `cloud_mcp` | `MIT` | 计算值班告警疲劳度核心 KPI，包含自动恢复率、响应率、噪音占比、非工作时间集中度、服务分布基尼系数以及每周治理目标。 |
| [`alert-noise-reducer`](./alert-noise-reducer/) | 告警降噪与根因聚合引擎 / Alert Correlation & Fatigue Reducer | `cloud_mcp` | `MIT` | 通过重复告警去重、抖动规则抑制、维护窗口静默、时间与拓扑根因聚合以及高噪规则排行榜，显著降低值班告警疲劳。 |
| [`alert-playbook-map`](./alert-playbook-map/) | 告警规则与应急手册覆盖度审计器 / Alert-to-Runbook Link & Coverage Auditor | `cloud_mcp` | `MIT` | 交叉比对告警规则注册表与应急手册目录，识别缺失或失效的手册链接、过期复核日期、责任团队不一致、孤儿手册及高优告警覆盖缺口。 |
| [`alert-route-test`](./alert-route-test/) | 告警路由树规则单测与命中仿真器 / Alertmanager-Style Routing Tree Unit Tester | `cloud_mcp` | `MIT` | 针对层级标签匹配告警路由树执行单元测试断言验证，仿真 continue 多路扇出分发，并检测不可达分支、规则遮蔽及非法接收组。 |
| [`alert-silence-qa`](./alert-silence-qa/) | 告警静默规则作用域与过期审计器 / Maintenance Silence Scope & Expiry Audit | `cloud_mcp` | `MIT` | 离线审计告警静默规则配置，拦截过度宽泛的正则匹配、无期限静默、已过期残留规则、缺少备注及误屏蔽生产核心告警风险。 |
| [`alert-slo-mapper`](./alert-slo-mapper/) | 服务目录与 SLO 告警覆盖度映射审计器 / Service Catalog to SLO & Alert Coverage | `cloud_mcp` | `MIT` | 离线交叉映射服务目录、SLO 目标与告警规则，识别未监控核心服务、孤儿告警、缺失的快慢烧率分级告警以及值班归属缺口。 |
| [`approval-sla-router`](./approval-sla-router/) | 多级审批流与超时催办路由器 / Multi-Stage Approval & Escalation Router | `cloud_mcp` | `MIT` | 评估支持会签法定人数、休假代理委派、超时升级与完整审计轨迹的多级审批 DAG，并自动生成催办提醒载荷。 |
| [`bot-cmd-schema-qa`](./bot-cmd-schema-qa/) | 斜杠指令与聊天机器人菜单审计器 / Slash-Command & Chat Bot Menu Auditor | `cloud_mcp` | `MIT` | 审计聊天机器人斜杠指令的命名规范、参数类型、必填排序、别名冲突、双语帮助文案与权限分级，支持模拟解析指令输入并导出 Markdown 参 |
| [`calendar-ics-merge`](./calendar-ics-merge/) | 多源日历 ICS 合并去重与冲突整理器 / Multi-Source ICS Feed Merger & Deduper | `cloud_mcp` | `MIT` | 合并多个 RFC 5545 ICS 日历订阅源，按 UID 与修订序号去重，统一归一化 UTC/TZID 时间戳，展开基础重复规则并识别 |
| [`changelog-broadcast`](./changelog-broadcast/) | 发版公告与多渠道播报生成器 / Release Announcement & Multi-Channel Broadcast Builder | `cloud_mcp` | `MIT` | 解析结构化或 Markdown 更新日志，生成面向管理层、开发者与终端用户的分众摘要，按平台字数上限智能分片，并输出灰度发布 CTA 播 |
| [`chat-webhook-lint`](./chat-webhook-lint/) | 群机器人消息载荷与频控体检器 / Chat Bot Payload & Rate-Limit Linter | `cloud_mcp` | `MIT` | 校验群机器人 Markdown 与卡片载荷的字节/字符/元素配额，检测 @all 刷屏滥用，模拟频控限流与排队节奏，并安全分片超长消息。 |
| [`cron-digest-align`](./cron-digest-align/) | 跨时区简报定时发送对齐与合并分析器 / Cross-Timezone Digest Schedule Alignment Lab | `cloud_mcp` | `MIT` | 离线对齐跨时区每日/每周简报 Cron 调度时间，校验收件箱晨间窗口、免打扰时段、周末发送风险及并发拥堵波峰。 |
| [`cron-notify-guard`](./cron-notify-guard/) | 定时任务失联心跳与漏跑守卫引擎 / Scheduled Job Missed-Heartbeat Watchdog | `cloud_mcp` | `MIT` | 对比五字段 Cron 预期计划与实际任务心跳日志，自动识别漏跑、延迟启动、失败与运行超时重叠，并生成分级升级告警通知。 |
| [`digest-ab-subject`](./digest-ab-subject/) | 简报邮件主题行长度与预览文本体检器 / Email Digest Subject-Line & Preview QA | `cloud_mcp` | `MIT` | 离线体检简报邮件主题行与预览文本，检查移动端及桌面端截断宽度、垃圾词与过度标点、中英混排可读性并完成 A/B 候选排序。 |
| [`digest-card-builder`](./digest-card-builder/) | 多平台富文本卡片构建器 / Multi-Platform Digest Card Builder | `cloud_mcp` | `MIT` | 构建统一的通知卡片 AST，一键编译为 Adaptive Card、Block 风格 JSON、飞书/钉钉卡片 JSON、Markdow |
| [`digest-dedup-rank`](./digest-dedup-rank/) | 多源资讯订阅去重与权重排序引擎 / Multi-Source Feed Deduper & Priority Rank | `cloud_mcp` | `MIT` | 通过 URL 规范化与标题 Jaccard 相似度对多源资讯条目去重，结合主题权重与指数时效衰减进行排序，并输出精简 Markdown  |
| [`digest-schedule-op`](./digest-schedule-op/) | 通知聚合发送与免打扰时段优化器 / Notification Batching & Quiet-Hour Optimizer | `cloud_mcp` | `MIT` | 按接收者时区与免打扰时段将通知聚合至定时摘要窗口，支持高优先级紧急透传规则以及每日投递频控上限仿真。 |
| [`email-deliver-lint`](./email-deliver-lint/) | 邮件模板与送达率合规体检器 / Email HTML, SPF/DKIM & Deliverability Linter | `cloud_mcp` | `MIT` | 审计事务邮件 HTML 的内联样式、深色模式、无障碍 alt 与退订合规性；校验 SPF 与 DMARC 记录语法；并评估标题与正文的反 |
| [`email-thread-clean`](./email-thread-clean/) | 邮件引用层清洗与会话整理器 / Email Quote-Stripper & Thread Normalizer | `cloud_mcp` | `MIT` | 清洗原始邮件中的多层引用回复、移动端签名与法务免责声明，规范化主题前缀并按时间重构精简会话线程，同时统计压缩率。 |
| [`escalation-sim-lab`](./escalation-sim-lab/) | 值班告警负载与疲劳度模拟器 / Incident Paging Load & Burnout Simulator | `cloud_mcp` | `MIT` | 模拟值班告警负载分布、夜间静默时段违例、多级升级链响应时延与值班人员疲劳度风险评分，并给出轮班与降噪优化建议。 |
| [`event-dedup-window`](./event-dedup-window/) | 幂等事件去重窗口与发件箱模拟器 / Idempotent Event Stream & Outbox Simulator | `cloud_mcp` | `MIT` | 模拟至少一次事件投递的滑动窗口幂等去重、乱序水位线迟到处理、事务发件箱轮询延迟、死信队列路由以及安全的有序重放规划。 |
| [`ical-conflict-find`](./ical-conflict-find/) | 多日历冲突检测与会议选时器 / Multi-Calendar Busy-Slot & Meeting Finder | `cloud_mcp` | `MIT` | 解析含时区偏移的多人日程，检测时间重叠与连轴开会疲劳，智能排序共同空闲会议时段，并导出标准 RFC 5545 ICS 日历片段。 |
| [`ics-calendar-kit`](./ics-calendar-kit/) | iCalendar 日程工具包 / ICS Calendar Kit | `cloud_mcp` | `MIT` | 符合 RFC 5545 的 iCalendar（.ics）生成与解析工具，支持 RRULE 重复规则展开、日程冲突检测及带时区议程导出。 |
| [`ics-rrule-expand`](./ics-rrule-expand/) | RFC 5545 重复日程规则展开与冲突引擎 / RFC 5545 RRULE Recurrence Expander Lab | `cloud_mcp` | `MIT` | 纯标准库 RFC 5545 RRULE 重复日程展开引擎，支持 FREQ、INTERVAL、BYDAY、BYMONTHDAY、COUNT |
