# 13. 通知与集成 / Notifications & Integrations

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/13-notifications-integrations/`).

- **Official Category ID / 官方分类 ID**: `notifications-integrations`
- **Live Plugins / 收录插件数**: `74` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (74)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`incident-action-qa`](./incident-action-qa/) | 复盘改进项闭环率与逾期追踪审计器 / Postmortem Action-Item Tracking & SLA QA | `cloud_mcp` | `MIT` | 离线审计故障复盘改进项台账，识别无主任务、逾期 P0/P1 整改进展、闭环率指标及跨周期重复故障根因标签。 |
| [`incident-comms-kit`](./incident-comms-kit/) | 故障对外公告与利益方通告生成器 / Crisis Comms & Stakeholder Update Composer | `cloud_mcp` | `MIT` | 生成面向管理层、客户、研发与法务四类利益方的分级故障通告，内置严重级别沟通节奏、内部术语脱敏清洗以及事件时间线摘要。 |
| [`incident-role-kit`](./incident-role-kit/) | 故障响应角色矩阵与交接套件 / Incident Command Role Matrix & Handoff Kit | `cloud_mcp` | `MIT` | 离线校验故障响应指挥角色编组（IC、沟通、运维、记录），识别缺失关键角色、一人兼任过载与备份缺口，并生成角色交接简报。 |
| [`incident-sev-matrix`](./incident-sev-matrix/) | 故障影响面与紧急度定级矩阵分类器 / Impact-Urgency Severity Matrix Classifier | `cloud_mcp` | `MIT` | 基于影响面×紧急度二维矩阵并结合营收、数据丢失、安全风险与绕过方案规则判定 SEV1–SEV4 等级，自动生成 SLA 目标、升级树与  |
| [`incident-timeline`](./incident-timeline/) | 多源故障时间线关联与里程碑还原器 / Multi-Source Incident Timeline Correlator | `cloud_mcp` | `MIT` | 按时间顺序归并发布、告警、协作与状态页日志，自动提取故障里程碑与响应间隔，并渲染零外部 CDN 的 SVG 与 Markdown 时间线 |
| [`issue-sync-bridge`](./issue-sync-bridge/) | 跨平台议题同步桥接器 / Issue Sync Bridge | `hybrid` | `MIT` | 离线跨平台议题同步桥接器，支持 GitHub/Linear/Jira 风格 JSON 标准化映射、标签与优先级转换、状态差异规划及幂等同 |
| [`maintenance-win-pub`](./maintenance-win-pub/) | 计划维护窗口公告与时区通知套件 / Scheduled Maintenance Window & Notice Kit | `cloud_mcp` | `MIT` | 生成支持多时区展示的计划维护公告（横幅、邮件正文与 RFC 5545 ICS 日历），检测服务维护窗口重叠冲突并规划倒计时提醒节点。 |
| [`newsletter-digest`](./newsletter-digest/) | 多主题通讯简报与邮件排版组装器 / Multi-Topic Newsletter & Digest Assembler | `cloud_mcp` | `MIT` | 将多主题文章去重排序并编排为双语通讯简报，自动计算阅读时长徽章，输出零外部 CDN 内联样式邮件 HTML、Markdown 与纯文本回 |
| [`note-md-sync`](./note-md-sync/) | Markdown 笔记双向同步规划器 / Note Markdown Sync | `local_bridge` | `MIT` | Markdown 知识库双向同步规划器，支持 Obsidian/Notion 风格前置元数据解析、SHA-256 内容哈希、Wiki 双 |
| [`notif-channel-sla`](./notif-channel-sla/) | 多渠道通知送达 SLA 与降级链路规划器 / Multi-Channel Delivery SLA & Fallback Map | `cloud_mcp` | `MIT` | 离线评估邮件、群聊、推送与短信等多渠道通知降级链路，测算组合送达可靠性、尾部延迟并检测故障转移环路。 |
| [`notif-dedup-key`](./notif-dedup-key/) | 告警指纹键与聚合分组规则调优器 / Alert Fingerprinting & Grouping Key Tuner | `cloud_mcp` | `MIT` | 离线评估历史告警流上的候选 group_by 标签组合，在降噪聚合比与跨根因误合并风险之间寻找最优告警指纹键。 |
| [`notif-i18n-lint`](./notif-i18n-lint/) | 多语种通知模板变量与复数规则审计器 / Multilingual Notification Locale Parity | `cloud_mcp` | `MIT` | 离线审计多语种通知文案目录，检查缺失词条、占位符变量不一致、复数形态缺口以及 RTL/CJK 长度膨胀风险。 |
| [`notif-pref-matrix`](./notif-pref-matrix/) | 用户多渠道通知偏好与退订矩阵引擎 / User Notification Preference & Channel Matrix | `cloud_mcp` | `MIT` | 评估按事件与渠道二维配置的用户通知偏好矩阵，支持安全类强制透传、免打扰抑制、摘要兜底路由、退订回执生成以及群体触达率统计。 |
| [`notif-template-qa`](./notif-template-qa/) | 双语通知模板槽位完整性与防截断校验器 / Bilingual Notification Template & Slot QA | `cloud_mcp` | `MIT` | 审计中英文双语通知模板的变量槽位一致性、兜底默认值缺失、危险 HTML 标签与各渠道字数溢出风险，并支持安全转义渲染校验。 |
| [`oncall-handoff-md`](./oncall-handoff-md/) | 周度值班汇总与升级复盘简报生成器 / Weekly On-Call Summary & Escalation Doc | `cloud_mcp` | `MIT` | 离线汇总周度值班告警日志、升级次数、活跃静默规则及遗留风险，生成双语管理层与工程师交接简报。 |
| [`oncall-load-bal`](./oncall-load-bal/) | 多团队值班公平性与节假日补偿审计器 / Multi-Team On-Call Equity & Holiday Audit | `cloud_mcp` | `MIT` | 审计多团队值班日志中的周末、夜间与节假日负担公平性，计算基尼不均衡系数与疲劳预警标记，并结算成员间的调班补偿余额。 |
| [`oncall-rot-builder`](./oncall-rot-builder/) | 公平值班排班与调班冲突规划器 / Fair On-Call Rotation & Override Planner | `cloud_mcp` | `MIT` | 生成公平的按周/按日/跨时区跟随式值班排班表，支持节假日与休假替班覆盖、冲突检测、公平度评分与 RFC 5545 ICS 日历导出。 |
| [`pager-esc-audit`](./pager-esc-audit/) | 升级策略空窗与单点值守审计器 / Escalation Policy Gap & Single-Owner QA | `cloud_mcp` | `MIT` | 离线审计多层值班升级策略，自动识别缺失备份接收人、循环升级环路、不可达延迟层级以及单点值守瓶颈风险。 |
| [`pager-handoff-quiz`](./pager-handoff-quiz/) | 值班上岗演练与应急响应评测器 / On-Call Readiness & Incident Drill Scorer | `cloud_mcp` | `MIT` | 提供基于场景的值班上岗应急演练，自动评分故障分级判定、升级联系人回忆、手册查找与止血决策，并生成团队值班就绪度评分卡。 |
| [`pager-incident-kit`](./pager-incident-kit/) | 故障响应与复盘套件 / Incident Pager & Postmortem Kit | `cloud_mcp` | `MIT` | 支持 SEV1–SEV4 故障分级判定、事件时间线归档、MTTA/MTTR 与 SLA 错误预算消耗计算，并自动生成状态页公告与无指责复 |
| [`pager-shift-swap`](./pager-shift-swap/) | 值班换班冲突与连续值守合规校验器 / On-Call Shift Swap & Coverage Validator | `cloud_mcp` | `MIT` | 离线校验值班换班申请，拦截连续值守疲劳违规、主备班重叠冲突、跨时区睡眠时段不适配以及排班空窗缺口。 |
| [`rss-digest-mailer`](./rss-digest-mailer/) | RSS 摘要邮件草稿生成器 / RSS Digest Mailer | `cloud_mcp` | `MIT` | 订阅更新摘要聚合器，支持按主题分组、相关性打分、条目去重，并生成无外链无脚本的双语自包含 HTML 与纯文本邮件草稿。 |
| [`rss-opml-curator`](./rss-opml-curator/) | OPML 订阅源列表去重分类与合并器 / OPML Feed List Validator, Deduper & Merger | `cloud_mcp` | `MIT` | 基于纯标准库 XML 离线解析、校验、去重并合并多份 OPML 2.0 订阅源列表，检测不安全 HTTP 与缺失标题，并导出整洁的 OP |
| [`shift-handoff-log`](./shift-handoff-log/) | 跨班次值班交接日志生成器 / Follow-the-Sun On-Call Handoff Builder | `cloud_mcp` | `MIT` | 汇总未关闭故障、待处理告警、生效静默与维护窗口，生成跨班次值班交接包、交接期内到期静默预警、连续性评分及 Markdown 简报。 |
| [`sla-deadline-watch`](./sla-deadline-watch/) | SLA 截止期限监控器 / SLA Deadline Watch | `cloud_mcp` | `MIT` | 支持工作时间与节假日排除的 SLA 截止期限倒计时计算器，提供燃尽率风险分级与里程碑升级通知计划生成。 |
| [`sla-error-budget`](./sla-error-budget/) | SLO 错误预算消耗速率告警建模器 / SLO Error-Budget Burn-Rate Alert Modeler | `cloud_mcp` | `MIT` | 构建 1h/6h/3d 多窗口多消耗速率 SLO 告警模型，计算事件数与分钟级错误预算、判定寻呼/工单告警触发状态，并预测错误预算耗尽时 |
| [`sla-window-calc`](./sla-window-calc/) | 工作日节假日 SLA 计时与超时计算引擎 / Business-Hours & Holiday SLA Clock Engine | `cloud_mcp` | `MIT` | 离线计算跨时区工作日历、自定义节假日与挂起暂停区间内的 SLA 有效耗时，推算截止时间并识别超时违约风险。 |
| [`standup-pulse-sync`](./standup-pulse-sync/) | 异步站会与进度同步器 / Async Standup & OKR Pulse Sync | `cloud_mcp` | `MIT` | 解析多人异步站会更新、自动识别重复与跨人阻塞、评估团队速度与交付风险、关联工单与 OKR，并生成结构化周报汇总 Markdown。 |
| [`status-banner-kit`](./status-banner-kit/) | 应用内公告横幅与降级提示组件套件 / In-App Banner & Outage Notice HTML Kit | `cloud_mcp` | `MIT` | 将故障、维护、警告与信息公告规格编译为无障碍、零外部 CDN 的应用内 HTML/CSS 横幅组件，内置关闭规则、ARIA live 角 |
| [`status-page-gen`](./status-page-gen/) | 服务状态页与订阅源生成器 / Incident Status Page & RSS Builder | `cloud_mcp` | `MIT` | 生成零外部 CDN 的 HTML 服务状态页、JSON 健康摘要、Atom/RSS 故障订阅源以及 30/90 天 SLA 可用率报告（ |
| [`status-rss-parse`](./status-rss-parse/) | 多供应商服务状态源聚合与故障摘要器 / Multi-Vendor Status Feed Aggregator QA | `cloud_mcp` | `MIT` | 纯标准库 XML RSS/Atom 状态源解析器，归一化多供应商故障状态等级、去重事件 ID 并生成汇总状态看板。 |
| [`status-sla-report`](./status-sla-report/) | 月度可用性统计与 SLA 赔付报表引擎 / Monthly Uptime & SLA Credit Report Engine | `cloud_mcp` | `MIT` | 汇总月度各服务故障停机区间，自动扣除重叠的计划维护窗口，计算 SLA 可用率与阶梯赔付比例，并输出中英文双语 Markdown 报表。 |
| [`task-alert-hub`](./task-alert-hub/) | 任务告警路由中心 / Task Alert Hub | `local_bridge` | `MIT` | 纯标准库任务完成告警路由器，支持免打扰时段抑制、级别升级规则、去重限流窗口及结构化通知载荷格式化，无系统弹窗或外发调用。 |
| [`webhook-batch-pack`](./webhook-batch-pack/) | Webhook 批量事件合包与体积上限封包器 / Webhook Event Batching & Byte-Cap Packer | `cloud_mcp` | `MIT` | 离线将出站 Webhook 事件流按字节与条数上限打包为批次，保持分区键顺序、隔离超大事件并测算 HTTP 调用削减比例。 |
| [`webhook-contract`](./webhook-contract/) | 事件驱动 Webhook 契约兼容性门禁 / Event-Driven Webhook Schema Version Gate | `cloud_mcp` | `MIT` | 比对不同版本的 Webhook 事件信封 Schema，执行向后/向前/完全兼容性门禁检查，校验实际载荷并生成含 SemVer 建议的废 |
| [`webhook-dlq-triage`](./webhook-dlq-triage/) | Webhook 死信错误聚类与根因归因器 / Webhook Dead-Letter Failure Clusterer | `cloud_mcp` | `MIT` | 按目标主机、HTTP 状态码与归一化错误指纹聚类死信 Webhook 故障，区分瞬时抖动与毒丸载荷，并生成带优先级的 Markdown  |
| [`webhook-event-cat`](./webhook-event-cat/) | Webhook 事件目录与订阅文档生成器 / Webhook Event Catalog & Sample Doc Gen | `cloud_mcp` | `MIT` | 离线将声明式 Webhook 事件注册表编译为可检索的双语 Markdown 与零外部依赖 HTML 订阅目录，含载荷示例、重试请求头及 |
| [`webhook-fanout-sim`](./webhook-fanout-sim/) | 事件扇出分发与背压模拟器 / Event Fan-Out & Backpressure Simulator | `cloud_mcp` | `MIT` | 建模一对多事件扇出分发队列，识别慢消费者队头阻塞风险，仿真过载熔断丢弃策略，并量化主题分区的尾延迟放大效应。 |
| [`webhook-filter-qa`](./webhook-filter-qa/) | Webhook 事件过滤与订阅规则审计器 / Webhook Event Filter & Subscription Rule QA | `cloud_mcp` | `MIT` | 离线审计 Webhook 事件订阅过滤规则，结合事件目录识别过宽通配符、零命中死规则、重复订阅及规则重叠问题。 |
| [`webhook-hmac-rot`](./webhook-hmac-rot/) | 零停机 Webhook 密钥轮转窗口模拟器 / Zero-Downtime Webhook Secret Rotation Sim | `cloud_mcp` | `MIT` | 离线模拟多消费端灰度期间的双活 HMAC-SHA256 Webhook 密钥轮转窗口，校验验签通过与拒绝状态转移、割接安全性及回滚就绪度 |
| [`webhook-idemp-qa`](./webhook-idemp-qa/) | Webhook 幂等键与乱序投递测试实验室 / Webhook Idempotency & Ordering Test Lab | `cloud_mcp` | `MIT` | 离线模拟重复、延迟与乱序 Webhook 投递场景，验证幂等去重存储不变式、序列水位线保护及最终状态收敛性。 |
| [`webhook-payload-gen`](./webhook-payload-gen/) | 多场景 Webhook 测试事件样本生成器 / Sample Event & Webhook Fixture Generator | `cloud_mcp` | `MIT` | 为订单、支付、PR、发布、告警与用户生命周期六大场景生成可复现的 Webhook 测试事件夹具，附带 Schema 元数据与安全的 RF |
| [`webhook-rate-plan`](./webhook-rate-plan/) | 出站 Webhook 并发队列与限流规划器 / Outbound Webhook Concurrency & Queue Planner | `cloud_mcp` | `MIT` | 测算出站 Webhook 工作池规模与队列缓冲深度，公平分配多租户并发配额，仿真突发流量与重试放大下的排队积压，并生成限流退避策略建议。 |
| [`webhook-replay-log`](./webhook-replay-log/) | 死信 Webhook 重放与批次节流规划器 / Dead-Letter Webhook Replay & Batch Planner | `cloud_mcp` | `MIT` | 筛选并去重失败的 Webhook 投递日志，规划按序限速的死信重放批次，审计接收端幂等键 TTL 窗口安全性，并生成带 SHA-256  |
| [`webhook-retry-hdr`](./webhook-retry-hdr/) | Retry-After 与限流响应头解析规划器 / Retry-After & Rate-Limit Header Parser | `cloud_mcp` | `MIT` | 离线解析 Retry-After（秒数与 HTTP-date）、RateLimit-* 与 X-RateLimit-* 响应头，生成安全 |
| [`webhook-retry-sim`](./webhook-retry-sim/) | Webhook 投递与重试退避模拟器 / Webhook Delivery & Retry Backoff Simulator | `cloud_mcp` | `MIT` | 模拟 Webhook 指数退避与抖动重试策略、规划死信队列与熔断阈值、校验幂等键去重窗口，并估算端到端投递成功率与 SLA 达成率。 |
| [`webhook-schema-doc`](./webhook-schema-doc/) | Webhook Schema 转双语事件文档生成器 / JSON-Schema to Bilingual Event Payload MD | `cloud_mcp` | `MIT` | 离线将 Webhook JSON Schema 编译为双语 Markdown 与零外部依赖 HTML 文档，含嵌套字段表、必填标记及自动 |
| [`webhook-schema-map`](./webhook-schema-map/) | 跨平台事件载荷字段映射编译器 / Cross-Platform Event Payload Mapper | `cloud_mcp` | `MIT` | 通过声明式点路径映射规则将源 Webhook JSON 转换为目标事件结构，支持安全字段变换、默认值回退、缺失字段审计与映射草稿自动推断 |
| [`webhook-sig-verify`](./webhook-sig-verify/) | Webhook 签名验签与防重放套件 / Webhook Signature & Replay Guard Kit | `cloud_mcp` | `MIT` | 提供基于常量时间比对的 HMAC-SHA256 时间戳 Webhook 签名与验签、双密钥轮换测试、重放 Nonce 窗口检测以及规范化 |
