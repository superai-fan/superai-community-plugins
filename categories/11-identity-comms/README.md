# 11. 身份与通信 / Identity & Communications

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/11-identity-comms/`).

- **Official Category ID**: `identity-comms`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`acl-matrix-planner`](./acl-matrix-planner/) | ACL/RBAC 访问控制规划器 / ACL & RBAC Matrix Planner | `cloud_mcp` | `MIT` | 分层 RBAC/ABAC 访问控制矩阵分析与最小权限规划工具，支持拒绝优先裁决、冗余与遮蔽授权检测、职责分离（SoD）冲突检查、策略差异 |
| [`calendar-ics-diff`](./calendar-ics-diff/) | ICS 日历快照差异对比器 / Calendar ICS Snapshot Differ | `local_bridge` | `MIT` | 离线纯标准库 RFC 5545 .ics 日历快照差异对比器，识别新增、取消、改期、标题或地点变更及参会人变动事件，并生成简洁变更日志。 |
| [`calendar-ics-lint`](./calendar-ics-lint/) | RFC 5545 ICS 日历合规校验器 / RFC 5545 ICS Compliance Linter | `local_bridge` | `MIT` | RFC 5545 .ics 日历文件合规校验器，检查必填属性、重复 UID、VTIMEZONE 时区引用、75 字节行折叠规则与组织者/ |
| [`calendar-room-opt`](./calendar-room-opt/) | 会议室资源调度优化器 / Calendar Room Optimizer | `cloud_mcp` | `MIT` | 离线会议室与音视频设备资源调度优化器，支持按容量与设备约束装箱分配、重叠冲突检测、碎片空档分析、换房建议及 Markdown 日程导出。 |
| [`channel-cost-calc`](./channel-cost-calc/) | 全渠道消息成本与回退优化器 / Channel Cost Optimizer | `cloud_mcp` | `MIT` | 离线全渠道消息（邮件、短信、推送、即时消息、语音）成本与回退瀑布流优化器，支持单价与送达率建模、混合单条送达成本核算、方案对比及预算预测 |
| [`channel-route-rules`](./channel-route-rules/) | 全渠道通知路由规则引擎 / Channel Routing Rule Engine | `cloud_mcp` | `MIT` | 全渠道通知路由与升级规则引擎，支持优先级条件匹配、免打扰窗、限流与去重窗口、投递链路仿真以及被遮蔽死规则检测与版本差异对比。 |
| [`chat-bot-cmd-lint`](./chat-bot-cmd-lint/) | 机器人斜杠命令校验器 / Bot Slash-Command Linter | `cloud_mcp` | `MIT` | 斜杠命令与机器人菜单结构校验器，检查命令命名规范、重复与易混别名、必填参数前置顺序、帮助文本长度上限、权限范围及版本差异对比。 |
| [`contact-clean-vault`](./contact-clean-vault/) | 联系人清洗与脱敏金库 / Contact Clean Vault | `local_bridge` | `MIT` | 离线联系人、vCard 与 CSV 标准化工具，支持 E.164 号码与邮箱校验、模糊去重合并及敏感信息脱敏通讯录导出。 |
| [`digest-batch-pack`](./digest-batch-pack/) | 通知聚合与去重打包器 / Notification Digest Batcher | `cloud_mcp` | `MIT` | 通知聚合去重与免打扰打包引擎，支持告警风暴指纹折叠、按项目/类别/级别分组、免打扰时段高优直通及双语 Markdown/纯文本摘要渲染。 |
| [`digest-cron-plan`](./digest-cron-plan/) | 全球摘要定时投递规划器 / Digest Cron Planner | `cloud_mcp` | `MIT` | 离线全球通知摘要定时投递规划器，支持按用户时区对齐发送窗口、平滑整点队列尖峰、估算并发吞吐边界、审计时区偏差及导出 Markdown 调 |
| [`dmarc-rua-analyzer`](./dmarc-rua-analyzer/) | DMARC 聚合报告分析器 / DMARC RUA Report Analyzer | `cloud_mcp` | `MIT` | 离线 DMARC 聚合（RUA）XML 报告解析与审计工具，支持 SPF/DKIM 对齐通过率统计、发信源排序、伪造异常识别及升级 p= |
| [`email-arc-auditor`](./email-arc-auditor/) | 邮件 ARC 认证链审计器 / Email ARC Chain Auditor | `cloud_mcp` | `MIT` | 离线 RFC 8617 邮件 ARC 认证链头解析与校验器，检查 ARC-Seal、ARC-Message-Signature 与 AR |
| [`email-auth-auditor`](./email-auth-auditor/) | 邮件认证 DNS 审计器 / Email Auth DNS Auditor | `cloud_mcp` | `MIT` | 离线 SPF、DKIM 与 DMARC DNS 记录解析与审计工具，支持 RFC 7208 查询次数预算检查、公钥强度评估、对齐策略审计 |
| [`email-bimi-audit`](./email-bimi-audit/) | 邮件 BIMI 品牌标识审计器 / Email BIMI Auditor | `cloud_mcp` | `MIT` | 离线邮件 BIMI 品牌标识 DNS TXT 与 SVG Tiny PS 校验器，检查 DMARC 隔离/拒绝前提、VMC 证书线索、正 |
| [`email-bounce-sim`](./email-bounce-sim/) | 邮件退信抑制生命周期模拟器 / Email Bounce Lifecycle Simulator | `cloud_mcp` | `MIT` | 离线邮件退信抑制名单生命周期模拟器，支持软退信重试冷却、硬退信清理、投诉尖峰审计、地址分群统计及安全重新激活门禁评估。 |
| [`email-cadence-cap`](./email-cadence-cap/) | 邮件发送频次与静默时段规划器 / Email Cadence Cap Planner | `cloud_mcp` | `MIT` | 离线通知与外发邮件频次控制及静默时段规划器，支持日/周发送上限、退订抑制校验、收件人疲劳度审计、最佳发送窗口选择及 Markdown 报 |
| [`email-deliver-calc`](./email-deliver-calc/) | 邮件预热与送达规划器 / Email Warm-Up & Ramp Planner | `cloud_mcp` | `MIT` | 邮件发信池与域名预热爬坡规划工具，生成按日/按小时发信节奏、监控退信与投诉红线、预测满量就绪天数并输出安全暂停触发建议。 |
| [`email-dkim-canon`](./email-dkim-canon/) | DKIM 规范化与哈希调试器 / DKIM Canonicalizer & Hasher | `local_bridge` | `MIT` | 离线纯 Python RFC 6376 DKIM 邮件头与正文规范化调试器，支持 simple 与 relaxed 双模式、SHA-25 |
| [`email-draft-studio`](./email-draft-studio/) | 双语邮件草稿工坊 / Email Draft Studio | `cloud_mcp` | `MIT` | 专业双语邮件草稿生成工坊，覆盖跟进、冷启动触达、进度汇报、致歉与升级通知场景，内置 RFC-2822 邮件头校验、语气调节与 MIME  |
| [`email-list-hygiene`](./email-list-hygiene/) | 邮件列表清洗与角色账号审计器 / Email List Hygiene Auditor | `cloud_mcp` | `MIT` | 离线邮件列表清洗与角色账号审计器，支持语法校验、角色与一次性邮箱识别、常见域名拼写纠错建议、规范化去重及 Markdown 健康度报告导 |
| [`email-mime-audit`](./email-mime-audit/) | 邮件 MIME 与附件安全审计器 / Email MIME & Attachment Auditor | `local_bridge` | `MIT` | RFC 2045/2046 邮件 MIME 结构与附件安全审计工具，解析多部分树、检查纯文本与 HTML 平衡性、识别危险/双扩展名附件 |
| [`email-thread-tree`](./email-thread-tree/) | 邮件头与会话树重建器 / Email Header & Thread Tree | `cloud_mcp` | `MIT` | RFC 5322 邮件头解析与会话树重建工具，基于 Message-ID/In-Reply-To/References 还原回复树、识别 |
| [`email-warmup-plan`](./email-warmup-plan/) | 多ISP邮件预热爬坡规划器 / Email Warmup Ramp Planner | `cloud_mcp` | `MIT` | 离线多 ISP 与域名发件预热爬坡规划器，支持生成每日放量曲线、校验投诉率与退信率上限、触发暂停或回退门禁及预估达成目标量天数。 |
| [`escalation-path-sim`](./escalation-path-sim/) | 值班升级路径与覆盖模拟 / On-Call Escalation Simulator | `cloud_mcp` | `MIT` | 值班升级树与 7x24 覆盖缺口模拟工具，支持多层排班、临时顶班覆盖、时区换算、单点风险小时统计、告警疲劳度评估与均衡轮换排班生成。 |
| [`group-sync-audit`](./group-sync-audit/) | 企业群组同步与治理审计器 / Enterprise Group Sync Auditor | `cloud_mcp` | `MIT` | 企业群组与团队成员治理工具，检测循环嵌套群组、无主孤儿群组、过期访客账号与超大群组，并计算带安全熔断阈值的成员同步差异操作。 |
