# 11. 身份与通信 / Identity & Communications

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/11-identity-comms/`).

- **Official Category ID / 官方分类 ID**: `identity-comms`
- **Live Plugins / 收录插件数**: `75` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (75)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`i18n-plural-lint`](./i18n-plural-lint/) | i18n 复数与 ICU 消息校验器 / i18n ICU & Plural Linter | `cloud_mcp` | `MIT` | CLDR 复数与 ICU-lite 消息格式校验器，支持变量、plural 与 select 分支解析，检测缺失 other 分支、跨语 |
| [`ics-attendee-opt`](./ics-attendee-opt/) | 跨时区会议公平轮换优化器 / Meeting Timezone Fairness Optimizer | `cloud_mcp` | `MIT` | 离线跨时区周期会议公平性优化器，支持候选 UTC 时段痛苦值评分、最优单一时段搜索、避免长期熬夜的轮换排期生成及团队公平度审计。 |
| [`ics-recurrence-exp`](./ics-recurrence-exp/) | RFC 5545 重复规则展开器 / RFC 5545 RRULE Expander | `cloud_mcp` | `MIT` | 纯标准库 RFC 5545 RRULE 重复规则解析校验与夏令时展开器，支持日/周/月/年频率、序数星期、指定日、次数与截止日及 EXD |
| [`ldap-dn-parser`](./ldap-dn-parser/) | LDAP DN 与过滤器解析器 / LDAP DN & Filter Parser | `local_bridge` | `MIT` | 纯标准库 RFC 4514 LDAP DN 与 RFC 4515 搜索过滤器解析器，支持 DN 转义规范化、过滤器语法树校验、目录条目匹 |
| [`meeting-rsvp-plan`](./meeting-rsvp-plan/) | 跨时区会议与法定人数规划 / Meeting Availability & Quorum | `cloud_mcp` | `MIT` | 跨时区多人空闲时段交集与 RSVP 法定人数规划工具，支持必需/可选参会人加权、工作时间舒适度评分、时区转换及候选会议时段排序推荐。 |
| [`mfa-totp-verifier`](./mfa-totp-verifier/) | MFA HOTP/TOTP 验证器 / MFA HOTP & TOTP Verifier | `local_bridge` | `MIT` | 纯标准库 RFC 4226 HOTP 与 RFC 6238 TOTP 动态口令生成校验器，支持 otpauth URI 解析构建、时间偏 |
| [`msg-template-i18n`](./msg-template-i18n/) | 多语言消息模板引擎 / Message Template i18n | `cloud_mcp` | `MIT` | 多语言通知与对话模板引擎，支持安全的变量插值、复数规则渲染、缺失键与占位符一致性检查以及回退语言解析。 |
| [`newsletter-qa-kit`](./newsletter-qa-kit/) | HTML 邮件简报预检工具 / HTML Newsletter QA Kit | `cloud_mcp` | `MIT` | HTML 邮件简报发送前预检工具，校验纯文本兜底一致性、退订合规性、链接密度、图文比例、缺失 alt 属性、内联样式提示及常见反垃圾触发 |
| [`notify-fanout-est`](./notify-fanout-est/) | 大规模通知扇出容量估算器 / Notification Fanout Estimator | `cloud_mcp` | `MIT` | 离线大规模通知扇出容量估算器，建模订阅分层、批处理分块、重试尖峰、队列积压耗时与工作池扩容规模，并支持多配置横向对比。 |
| [`oauth-device-flow`](./oauth-device-flow/) | OAuth 设备授权流模拟器 / OAuth Device Flow Simulator | `local_bridge` | `MIT` | 离线 RFC 8628 OAuth 2.0 设备授权流校验与轮询模拟器，支持生成易读用户码、校验轮询间隔、模拟 slow_down 退避 |
| [`oauth-jwt-inspector`](./oauth-jwt-inspector/) | OAuth JWT 离线审计器 / OAuth JWT Inspector | `cloud_mcp` | `MIT` | 离线 JWT 头部与载荷解析器，支持 base64url 解码、exp/nbf/iat/aud/iss 声明审计、基于标准库 hmac  |
| [`oauth-pkce-kit`](./oauth-pkce-kit/) | OAuth 2.0 PKCE 与 State 工具包 / OAuth 2.0 PKCE & State Kit | `local_bridge` | `MIT` | 纯标准库 RFC 7636 OAuth 2.0 PKCE（S256）校验码生成与恒定时间验证器，支持 state 随机串熵值审计及授权请 |
| [`oauth-saml-bridge`](./oauth-saml-bridge/) | SAML 转 OIDC 声明迁移规划器 / SAML-to-OIDC Migration Planner | `cloud_mcp` | `MIT` | 离线 SAML 到 OIDC 联邦声明迁移规划器，支持将旧版断言属性映射为标准 OIDC 声明、验证测试账号角色一致性、识别未映射缺口并 |
| [`oauth-token-audit`](./oauth-token-audit/) | OAuth/OIDC 发现文档审计器 / OAuth Discovery Linter | `cloud_mcp` | `MIT` | 离线 OAuth 2.0 与 OIDC 发现文档审计器，校验必填字段、HTTPS 端点、发行方域名一致性、PKCE S256 支持、签名 |
| [`oidc-claim-mapper`](./oidc-claim-mapper/) | OIDC/SAML 身份声明映射器 / OIDC & SAML Claim Mapper | `cloud_mcp` | `MIT` | 离线 OIDC/SAML 身份声明规范化与组到角色映射工具，支持发现文档校验、声明时间窗检查、租户与域名白名单裁决及 SSO 入网角色分 |
| [`oidc-frontchan`](./oidc-frontchan/) | OIDC 动态客户端注册校验器 / OIDC Dynamic Client Linter | `cloud_mcp` | `MIT` | 离线 RFC 7591 OIDC 动态客户端注册元数据校验器，审计 redirect_uris 回调地址、客户端认证方式、jwks_ur |
| [`omni-bot-notifier`](./omni-bot-notifier/) | 多渠道机器人通知构建器 / Omni Bot Notifier | `cloud_mcp` | `MIT` | 离线多渠道机器人通知载荷构建器，支持通用 Webhook、飞书、钉钉、企业微信与 Bot 格式、HMAC-SHA256 签名、安全 Ma |
| [`oncall-cost-calc`](./oncall-cost-calc/) | 值班津贴与升级成本计算器 / On-Call Stipend Calculator | `cloud_mcp` | `MIT` | 值班津贴与告警升级成本核算工具，支持工作日/周末/节假日倍率、响应加班费计算、预算差异分析、方案对比及团队发放公平性统计。 |
| [`oncall-shadow-plan`](./oncall-shadow-plan/) | 值班跟岗排班与晋级规划器 / On-Call Shadow Planner | `cloud_mcp` | `MIT` | 离线值班跟岗排班与新人上手规划器，支持主值班与跟岗配对、周负荷上限审计、阶段里程碑覆盖校验、独立值班晋级评估及 Markdown 报告导 |
| [`org-raci-matrix`](./org-raci-matrix/) | 组织 RACI 权责矩阵分析器 / Org RACI Matrix Validator | `cloud_mcp` | `MIT` | RACI 权责矩阵校验与负载均衡工具，支持唯一负责人（A）与至少一位执行者（R）约束检查、过载瓶颈识别、版本差异对比、重平衡建议及 Ma |
| [`pager-fatigue-calc`](./pager-fatigue-calc/) | 告警噪声与值班疲劳分析器 / Pager Fatigue & Noise Analyzer | `cloud_mcp` | `MIT` | 告警噪声与值班疲劳分析工具，统计重复风暴比例、可行动率、非工作时段打扰次数与抖动规则，量化降噪调优收益并输出静音/调阈值建议。 |
| [`rfc5322-addr-qa`](./rfc5322-addr-qa/) | RFC 5322 邮件地址头审计器 / RFC 5322 Address Auditor | `cloud_mcp` | `MIT` | 离线纯标准库 RFC 5322/6532 邮件地址与显示名列表解析校验器，支持群组语法、引号本地名、Unicode/IDNA 检测、显示 |
| [`role-access-review`](./role-access-review/) | 权限定期复核与认证规划器 / Role Access Review Planner | `cloud_mcp` | `MIT` | 离线 SOC2/ISO27001 定期权限复核活动规划器，支持识别闲置与高危授权、分配独立复核人、跟踪认证 SLA 进度、生成完成度仪表 |
| [`roster-fairness-qa`](./roster-fairness-qa/) | 轮班与审校公平性审计器 / Roster Fairness Auditor | `cloud_mcp` | `MIT` | 值班、轮换与代码审校分配公平性审计工具，计算基尼系数与 Jain 公平指数、周末节假日均衡度、连续排班告警及最小调换优化建议。 |
| [`saml-meta-audit`](./saml-meta-audit/) | SAML 2.0 元数据审计器 / SAML 2.0 Metadata Auditor | `cloud_mcp` | `MIT` | 离线 SAML 2.0 IdP/SP XML 元数据解析与安全审计工具，校验 entityID、ACS/SLO 绑定、HTTPS 端点、 |
| [`scim-bulk-ops`](./scim-bulk-ops/) | SCIM 2.0 批量操作校验器 / SCIM Bulk Ops Validator | `cloud_mcp` | `MIT` | 离线 RFC 7644 SCIM 2.0 批量请求校验器，支持校验操作数与体积上限、解析 bulkId 依赖拓扑顺序、检测循环引用、规划 |
| [`scim-filter-lab`](./scim-filter-lab/) | SCIM 2.0 过滤表达式引擎 / SCIM 2.0 Filter Lab | `cloud_mcp` | `MIT` | RFC 7644 SCIM 2.0 过滤表达式解析、校验与求值引擎，支持 eq/ne/co/sw/ew/pr/gt/ge/lt/le、逻 |
| [`scim-user-diff`](./scim-user-diff/) | SCIM 2.0 账户同步差异器 / SCIM 2.0 Provisioning Differ | `cloud_mcp` | `MIT` | SCIM 2.0 用户与用户组置备校验与同步差异工具，计算新增/更新/停用/注销计划，支持批量删除安全熔断并生成 RFC 7644 Pa |
| [`slack-block-lint`](./slack-block-lint/) | 富文本交互卡片校验器 / Interactive Block Card Linter | `cloud_mcp` | `MIT` | 富文本交互消息卡片（Block-Kit 风格）JSON 校验器，检查块数量、字符上限、action_id 唯一性、回退文本与图片 alt |
| [`slack-digest-opt`](./slack-digest-opt/) | 团队频道通知降噪与摘要优化器 / Chat Digest Noise Optimizer | `cloud_mcp` | `MIT` | 离线团队聊天频道通知摘要与降噪预算优化器，支持机器人消息聚类、线程折叠节省测算、静默时段控制、告警疲劳评分及分批摘要排期。 |
| [`sms-segment-calc`](./sms-segment-calc/) | 短信编码与分段计费计算器 / SMS Segment Calculator | `cloud_mcp` | `MIT` | 离线 GSM-7 与 UCS-2/UTF-16 短信编码及长短信分段计算器，支持识别弯引号与表情符号扩容陷阱、生成 GSM-7 替换建议 |
| [`smtp-bounce-triage`](./smtp-bounce-triage/) | SMTP 退信与 DSN 分类器 / SMTP Bounce & DSN Triage | `cloud_mcp` | `MIT` | SMTP DSN 与退信状态码分类工具（RFC 3463 4.x.x/5.x.x），识别硬退信、软退信、策略拦截、邮箱已满与认证拒绝，提 |
| [`status-page-composer`](./status-page-composer/) | 状态页通告与 SLA 计算器 / Status Page Composer & SLA Kit | `cloud_mcp` | `MIT` | 故障状态页通告编排与 SLA 可用性计算工具，支持多阶段故障时间线、N 个 9 可用率与错误预算消耗计算，以及无外链的 Markdown |
| [`team-handoff-log`](./team-handoff-log/) | 班次交接清单与SLA跟踪器 / Team Handoff Log Tracker | `cloud_mcp` | `MIT` | 离线班次交接清单与确认 SLA 跟踪器，支持校验必填交接项、统计未确认告警与交接延迟、识别重复故障、评估接班就绪度及导出 Markdow |
| [`team-oncall-roster`](./team-oncall-roster/) | 团队值班排班与升级链 / Team On-Call Roster | `cloud_mcp` | `MIT` | 支持时区的团队值班轮班排班工具，提供日/周轮转、节假日覆盖与换班冲突检查、多级告警升级链构建以及 Markdown/ICS 日历导出。 |
| [`team-pto-coverage`](./team-pto-coverage/) | 休假重叠与技能覆盖分析器 / Team PTO Coverage Analyzer | `cloud_mcp` | `MIT` | 离线休假重叠与专业技能覆盖分析器，支持按技能与班次校验最低在岗人数、识别单点风险日期、规划无冲突审批顺序及导出 Markdown 覆盖报 |
| [`team-shift-swap`](./team-shift-swap/) | 团队换班公平性与休息校验 / Team Shift Swap Validator | `cloud_mcp` | `MIT` | 值班与客服换班公平性及休息间隔校验工具，检查连续值班疲劳、最小休息时长、周末节假日均衡度与交接时区舒适度，并推荐无冲突换班方案。 |
| [`team-skill-matrix`](./team-skill-matrix/) | 团队技能矩阵与巴士系数分析器 / Team Skill Matrix Analyzer | `cloud_mcp` | `MIT` | 离线团队技能矩阵与巴士系数分析器，评估主备熟练深度、识别单点风险技能、推荐导师与结对交叉培训组合、对比矩阵版本差异及导出 Markdow |
| [`timezone-roster-qa`](./timezone-roster-qa/) | 跨时区日不落交接分析器 / Follow-the-Sun Roster QA | `cloud_mcp` | `MIT` | 分布式团队日不落交接分析与优化工具，计算跨时区办公时间重叠矩阵、交接空窗期、非舒适时段公平性指标及区域节假日冲突预警。 |
| [`vcard-ics-bridge`](./vcard-ics-bridge/) | vCard 与 iCalendar 通信桥 / vCard & iCalendar Bridge | `local_bridge` | `MIT` | 纯标准库 vCard（VCF 3.0/4.0）与 iCalendar（ICS）解析校验工具，支持 RRULE 重复日程展开、会议时间冲突 |
| [`webhook-ack-sla`](./webhook-ack-sla/) | Webhook 确认延迟与风暴审计器 / Webhook Ack SLA Auditor | `cloud_mcp` | `MIT` | 离线 Webhook 接收端 SLA 与 p99 确认延迟审计器，支持识别慢同步处理器、仿真重试风暴放大系数、估算异步队列解耦收益及预测 |
| [`webhook-cert-plan`](./webhook-cert-plan/) | Webhook mTLS 证书轮换规划器 / Webhook mTLS Cert Planner | `cloud_mcp` | `MIT` | mTLS 与 Webhook 客户端证书轮换规划工具，追踪到期时间线、校验双证重叠窗口、检测 CA 链与 SAN 不匹配，并输出零停机平 |
| [`webhook-dlq-replay`](./webhook-dlq-replay/) | Webhook 死信分桶与重放规划器 / Webhook DLQ Replay Planner | `cloud_mcp` | `MIT` | 离线 Webhook 死信队列分桶与选择性重放规划器，支持按状态码/端点/时间窗聚合、过期事件过滤、因果键保序、限流分批重放计划及 Ma |
| [`webhook-dlq-report`](./webhook-dlq-report/) | Webhook 投递可靠性评分卡 / Webhook Delivery Scorecard | `cloud_mcp` | `MIT` | Webhook 投递可靠性与 HTTP 状态评分卡，按端点聚合 2xx/3xx/4xx/5xx/超时/TLS 结果、计算 SLO 可用率 |
| [`webhook-hmac-test`](./webhook-hmac-test/) | Webhook 签名测试向量生成器 / Webhook HMAC Test Vector Suite | `local_bridge` | `MIT` | 离线 Webhook 集成契约测试向量生成器，基于演示密钥构建覆盖合法、篡改、过期、重放、异常请求头及双密钥轮换场景的标准 HMAC 测 |
| [`webhook-oauth-kit`](./webhook-oauth-kit/) | Webhook 订阅状态机与握手校验 / Webhook Subscription Lifecycle | `cloud_mcp` | `MIT` | Webhook 订阅生命周期与挑战握手状态机校验器，验证状态流转合法性、恒定时间挑战值核对、OAuth 续期窗口及失效订阅恢复清单生成。 |
| [`webhook-replay-sim`](./webhook-replay-sim/) | Webhook 重放与积压模拟器 / Webhook Replay Simulator | `cloud_mcp` | `MIT` | Webhook 故障积压回放与死信重放模拟器，支持突发流量排空估算、速率上限、分区保序、幂等去重、指数退避重试及恢复 SLA 达标评估。 |
| [`webhook-schema-lint`](./webhook-schema-lint/) | Webhook 事件契约校验器 / Webhook Event Schema Linter | `cloud_mcp` | `MIT` | Webhook 事件信封与载荷契约校验器，检查 event_id、类型命名、时间戳、版本与幂等键约束，识别版本间破坏性变更并生成标准测试 |
| [`webhook-sig-kit`](./webhook-sig-kit/) | Webhook 签名验签工具包 / Webhook Signature Kit | `local_bridge` | `MIT` | 离线 Webhook HMAC 签名验签工具包，支持恒定时间 sha256/sha512 验签、时间戳防重放窗口、多格式签名头、双密钥轮 |
| [`webhook-spec-gen`](./webhook-spec-gen/) | Webhook 事件规范生成器 / Webhook Spec Generator | `cloud_mcp` | `MIT` | 离线 Webhook 事件目录与轻量 AsyncAPI 规范构建校验器，支持校验事件模式、签名头与重试契约、生成示例载荷、对比规范版本差 |
