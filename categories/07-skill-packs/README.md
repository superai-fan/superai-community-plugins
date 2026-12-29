# 07. 技能包 / Skill Packs

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/07-skill-packs/`).

- **Official Category ID / 官方分类 ID**: `skill-packs`
- **Live Plugins / 收录插件数**: `77` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (77)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
| :--- | :--- | :--- | :--- | :--- |
| [`accessibility-skill`](./accessibility-skill/) | 无障碍 WCAG 评审技能包 / WCAG Accessibility Review Skill | `skill_md` | `MIT` | WCAG 2.2 AA/AAA 产品与研发无障碍评审技能包：覆盖键盘导航、读屏语义、颜色对比度、减少动画、重排布局与焦点可见性审计及整改 |
| [`adr-arch-skill`](./adr-arch-skill/) | 架构决策记录技能包 / Architecture Decision Record Skill | `skill_md` | `MIT` | 架构决策记录（ADR）全流程技能包：创建带编号与生命周期状态的 MADR/Nygard ADR、校验必填章节与权衡矩阵、审计替代关系图并 |
| [`ai-eval-design-kit`](./ai-eval-design-kit/) | AI 评测方案设计技能包 / AI Eval Plan Design Skill | `skill_md` | `MIT` | AI 功能评测方案设计技能包：核验黄金数据集、离线与在线护栏、人工评测标准、延迟与成本上限及上线 Go/No-Go 门禁。 |
| [`api-design-skill`](./api-design-skill/) | API 设计评审技能包 / API Design Review Skill | `skill_md` | `MIT` | REST/RPC API 设计评审与规范生成技能包：检查路径复数名词、命名风格、嵌套深度、动词泄漏与版本号；校验状态码、分页与错误信封； |
| [`api-gateway-skill`](./api-gateway-skill/) | API 网关与 BFF 架构评审技能包 / API Gateway & BFF Design-Review Skill | `skill_md` | `MIT` | API 网关与 BFF 设计评审技能包：审计鉴权卸载、限流配额、版本路由、熔断超时、CORS 安全配置以及分布式链路追踪透传检查表。 |
| [`api-version-skill`](./api-version-skill/) | API 弃用与下线技能包 / API Deprecation & Sunset Skill | `skill_md` | `MIT` | API 弃用与下线全生命周期技能包：生成 RFC 8594 Sunset/Deprecation 响应头、规划兼容窗口、评估调用方影响、 |
| [`auth-design-skill`](./auth-design-skill/) | 认证与会话安全架构评审技能包 / Authentication & Session Design Skill | `skill_md` | `MIT` | 认证与会话架构评审技能包：审计 OIDC/PKCE 流程、Passkeys/WebAuthn、MFA 恢复码、CSRF 防护、会话轮换以 |
| [`billing-arch-skill`](./billing-arch-skill/) | SaaS 计量计费与账本架构评审技能包 / SaaS Billing & Ledger Design Skill | `skill_md` | `MIT` | SaaS 用量计量与幂等账本计费评审技能包：审计复式记账不变量、用量聚合、按天精确比例折算（Proration）、税务挂钩与对账检查表。 |
| [`cache-inval-skill`](./cache-inval-skill/) | 分布式缓存架构与失效评审技能包 / Distributed Cache Invalidation Skill | `skill_md` | `MIT` | 分布式缓存与失效架构评审技能包：审计旁路缓存/通写/异步回写模式、惊群锁保护、负缓存防穿透、TTL 抖动、键版本治理与内存容量估算。 |
| [`capacity-plan-kit`](./capacity-plan-kit/) | 容量规划技能包 / Capacity Planning Skill Kit | `skill_md` | `MIT` | 流量与存储容量规划技能包：按线性或复合增长模型预测 QPS、存储与带宽趋势，计算 N+1 冗余余量，预警耗尽日期并输出 Markdown |
| [`chaos-drill-skill`](./chaos-drill-skill/) | 混沌演练技能包 / Chaos Game-Day Skill | `skill_md` | `MIT` | 韧性与混沌演练规划技能包：定义稳态假设、爆炸半径防护、终止触发器与故障场景，校验安全门禁、评估演练得分并生成 Markdown 演练手册 |
| [`ci-pipeline-skill`](./ci-pipeline-skill/) | CI/CD 效率与可靠性评审技能包 / CI/CD Speed & Reliability Review Skill | `skill_md` | `MIT` | CI/CD 速度与可靠性评审技能包：审计依赖缓存、测试分片、构建可重现性与隔离性、制品签名、偶现用例隔离（Flake Quarantin |
| [`cli-ux-design-kit`](./cli-ux-design-kit/) | 开发者 CLI 体验设计评审技能包 / Developer CLI Ergonomics Review Kit | `skill_md` | `MIT` | 开发者 CLI 体验设计评审技能包：审计子命令层级、POSIX 参数规范、JSON 输出与退出码、TTY 彩色安全、可执行报错提示及 S |
| [`cloud-finops-skill`](./cloud-finops-skill/) | 云成本 FinOps 评审技能包 / Cloud FinOps Review Skill | `skill_md` | `MIT` | 云成本 FinOps 优化评审技能包：审计规格缩容、闲置资产、出口流量、存储分层、承诺覆盖率与标签治理，测算预期节省并输出管理层 Fin |
| [`compliance-soc-kit`](./compliance-soc-kit/) | SOC2/ISO27001 合规审计准备技能包 / SOC2 & ISO27001 Readiness Review Kit | `skill_md` | `MIT` | SOC 2 与 ISO 27001 审计证据与合规就绪评审技能包：覆盖审计范围界定、控制负责人、自动化取证占比、豁免台账有效期与访谈演练 |
| [`creator-topic-skill`](./creator-topic-skill/) | 自媒体选题与排期技能包 / Creator Topic & Calendar Skill | `skill_md` | `MIT` | 自媒体内容创作技能包，支持选题矩阵生成、开头钩子与标题评分、周度发布排期与跨平台格式适配。 |
| [`data-contract-kit`](./data-contract-kit/) | 数据契约技能包 / Data Contract Skill Kit | `skill_md` | `MIT` | 数据契约编写与演进技能包：定义生产/消费方 Schema 及新鲜度/完整性/唯一性 SLO，检测破坏性变更，评估契约成熟度并生成 YAM |
| [`data-lake-skill`](./data-lake-skill/) | 数据湖仓表设计评审技能包 / Lakehouse & Data-Lake Design Skill | `skill_md` | `MIT` | 数据湖仓（Lakehouse）表设计评审技能包：审计 Bronze/Silver/Gold 分层、文件大小与合并、Z-Order 聚簇、 |
| [`data-mesh-skill`](./data-mesh-skill/) | 数据网格治理技能包 / Data Mesh Governance Skill | `skill_md` | `MIT` | 数据产品治理与域权属设计技能包：校验生产方契约、新鲜度与完整性 SLA、目录元数据、PII 分级与数据网格就绪度评分卡。 |
| [`data-privacy-kit`](./data-privacy-kit/) | 默认隐私工程评审技能包 / Privacy-by-Design Engineering Review Kit | `skill_md` | `MIT` | 默认隐私（Privacy-by-Design）工程评审技能包：审计数据最小化、目的限定、授权记录、默认加密配置与自动化删除验证清单。 |
| [`data-quality-kit`](./data-quality-kit/) | 数据质量与管道 SLA 设计技能包 / Data Quality & Pipeline SLA Design Kit | `skill_md` | `MIT` | 数据管道可靠性与数据质量 SLA 设计技能包：校验新鲜度、数据量、分布偏移与 Schema 监控覆盖率、回填契约、数据负责人及告警路由。 |
| [`db-backup-skill`](./db-backup-skill/) | 数据库备份与 PITR 恢复演练技能包 / Database Backup & PITR Verification Skill | `skill_md` | `MIT` | 数据库备份、PITR 与恢复验证技能包：审计 RPO/RTO 目标、WAL 日志归档、不可变防篡改副本、定期恢复演练及备份加密检查表。 |
| [`db-perf-audit-skill`](./db-perf-audit-skill/) | 数据库性能评审技能包 / DB Performance Audit Skill | `skill_md` | `MIT` | 数据库性能评审技能包：覆盖索引、N+1、分页、连接池、VACUUM 与锁等待检查清单，审计 SQL 卫生度、评估合规得分、排序瓶颈并生成 |
| [`db-sharding-skill`](./db-sharding-skill/) | 数据库分库分表架构设计技能包 / Database Sharding & Partitioning Skill | `skill_md` | `MIT` | 数据库水平分库分表与分区设计技能包：评估分片键基数、热点分片倾斜风险、跨分片连接查询、在线扩缩容方案与运维检查表。 |
| [`doc-style-skill`](./doc-style-skill/) | 技术文档风格技能包 / Tech Doc Style Skill | `skill_md` | `MIT` | 技术文档风格与可读性技能包：检查主动语态、句长、标题层级、代码块语言标识、未定义缩写及中英双语一致性，输出可读性评分与改写建议。 |
| [`dr-failover-skill`](./dr-failover-skill/) | 容灾切换演练技能包 / DR Failover Runbook Skill | `skill_md` | `MIT` | 灾难恢复（DR）RTO/RPO 手册与切换演练技能包：校验备份频率与完整性、防脑裂保护、DNS TTL 就绪度、RTO/RPO 达标情况 |
| [`ecom-copy-skill`](./ecom-copy-skill/) | 电商卖点文案技能包 / E-Commerce Copywriting Skill | `skill_md` | `MIT` | 电商卖点文案技能包，内置 AIDA/PAS/FAB 模板引擎、商品标题 SEO 评分器与广告合规违禁词检测器。 |
| [`edge-cache-skill`](./edge-cache-skill/) | CDN 与边缘缓存架构评审技能包 / CDN & Edge Caching Review Skill | `skill_md` | `MIT` | CDN 与边缘缓存架构评审技能包：审计缓存键设计、TTL 与 stale-while-revalidate 策略、缓存击穿防护、刷新失效 |
| [`event-driven-kit`](./event-driven-kit/) | 事件驱动架构评审技能包 / Event-Driven Architecture Review Kit | `skill_md` | `MIT` | 事件驱动架构评审技能包：审计事件 Schema 演进兼容性、消费者幂等性、死信队列（DLQ）设计、顺序保证、背压控制与消费积压就绪度。 |
| [`exam-resume-skill`](./exam-resume-skill/) | 备考与简历辅导技能包 / Exam & Resume Coach Skill | `skill_md` | `MIT` | 公考、留学与求职简历辅导技能包，提供 STAR 经历改写、备考日程规划、作文/申论维度评分与岗位关键词匹配。 |
| [`feature-spec-skill`](./feature-spec-skill/) | 需求规格与验收技能包 / Feature Spec & Gherkin Skill | `skill_md` | `MIT` | 需求规格（PRD）与 Gherkin 验收标准技能包：生成结构化功能规格、校验 Given/When/Then 场景、检查指标/灰度/非 |
| [`fin-ledger-skill`](./fin-ledger-skill/) | 金融级复式账本与对账评审技能包 / Financial Double-Entry Ledger Skill | `skill_md` | `MIT` | 金融级复式账本与对账评审技能包：审计借贷归零不变量、幂等键、预授权冻结与入账（Holds/Capture）、舍入策略、试算平衡与哈希链审 |
| [`graph-db-skill`](./graph-db-skill/) | 图数据库建模与查询评审技能包 / Graph-Database Modeling Review Skill | `skill_md` | `MIT` | 图数据库建模与查询评审技能包：审计超级节点（Supernode）风险、遍历深度上限、属性与边建模权衡、索引约束及备份恢复检查表。 |
| [`graphql-api-skill`](./graphql-api-skill/) | GraphQL 设计评审技能包 / GraphQL Schema Review Skill | `skill_md` | `MIT` | GraphQL Schema 设计评审技能包：审计查询深度与复杂度风险、Relay Connection 分页、可空性默认值、枚举演进、 |
| [`grpc-api-skill`](./grpc-api-skill/) | gRPC 与 Protobuf 接口评审技能包 / gRPC & Protobuf API Review Skill | `skill_md` | `MIT` | gRPC 与 Protobuf 接口设计评审技能包：审计字段编号与 reserved 保留标签、枚举零值、流式错误处理、超时截止时间、分 |
| [`i18n-launch-skill`](./i18n-launch-skill/) | 全球本地化与 RTL/CJK 上线评审技能包 / Global Localization & RTL/CJK Launch Skill | `skill_md` | `MIT` | 全球本地化与 RTL/CJK 上线就绪度评审技能包：审计日期/数字/货币与复数规则、UI 文本膨胀预留、字体覆盖、法务文案与多语言 QA |
| [`iac-review-skill`](./iac-review-skill/) | IaC 变更评审技能包 / IaC PR Review Skill | `skill_md` | `MIT` | 基础设施即代码（IaC）PR 评审技能包：审计状态漂移、变更爆炸半径、镜像与模块版本锁定、加密与备份配置、标签治理与回滚预案。 |
| [`incident-postmortem`](./incident-postmortem/) | 事故复盘技能包 / Incident Postmortem Skill | `skill_md` | `MIT` | 无指责 SRE 事故复盘生成与审计技能包：解析时间线、计算 MTTD/MTTA/MTTR、构建 5-Whys 根因脚手架、校验改进项并输 |
| [`incident-sim-skill`](./incident-sim-skill/) | 桌面事故演练技能包 / Tabletop Incident Drill Skill | `skill_md` | `MIT` | 桌面事故推演与作战室演练技能包：生成含定时突发情节的演练剧本，评估沟通/升级/分诊响应速度，跟踪决策日志并输出复盘评分卡。 |
| [`k8s-deploy-skill`](./k8s-deploy-skill/) | K8s 部署评审技能包 / Kubernetes Deploy Review Skill | `skill_md` | `MIT` | Kubernetes 部署就绪评审技能包：审计探针、资源配额、PDB、HPA、拓扑分布与安全上下文配置清单，评估合规得分并输出预生产签核 |
| [`legal-contract-skill`](./legal-contract-skill/) | 合同条款自查技能包 / Contract Clause Checklist Skill | `skill_md` | `MIT` | 通俗语言合同条款自查技能包，覆盖责任限制、知识产权、付款、终止与保密清单，提供红线风险提示与双语摘要（非正式法律意见）。 |
| [`llm-ops-skill`](./llm-ops-skill/) | 生产级 LLMOps 评审技能包 / Production LLMOps Review Skill | `skill_md` | `MIT` | 生产级 LLMOps 评审技能包：审计提示词版本化、CI 评测门禁、模型降级回退、成本上限、脱敏链路追踪及幻觉与引用率监控。 |
| [`migration-cutover`](./migration-cutover/) | 迁移割接手册技能包 / Migration Cutover Playbook Skill | `skill_md` | `MIT` | 蓝绿、双写与停机维护窗口割接手册技能包：核验变更冻结清单、行数与校验和对账门禁、回滚倒计时触发器及干系人沟通节点。 |
| [`mlops-model-kit`](./mlops-model-kit/) | MLOps 模型服务与生命周期评审技能包 / MLOps Model-Serving Review Kit | `skill_md` | `MIT` | MLOps 模型服务与生命周期评审技能包：审计训练-推理偏差、特征一致性、影子流量部署、数据与预测漂移监控、一键回滚及模型卡完整性。 |
| [`mobile-perf-skill`](./mobile-perf-skill/) | 移动端性能与耗电评审技能包 / Mobile Performance & Battery Review Skill | `skill_md` | `MIT` | 移动端性能与电池功耗评审技能包：审计冷启动耗时预算、帧率与掉帧率、内存占用、后台同步批处理以及离线容灾恢复能力。 |
| [`mobile-sec-skill`](./mobile-sec-skill/) | 移动端应用安全评审技能包 / Mobile App Security Review Skill | `skill_md` | `MIT` | 基于 OWASP MASVS 思路的移动端安全评审技能包：审计硬件安全存储、TLS 证书绑定、深度链接校验、WebView 隔离及发布包 |
| [`monorepo-arch-kit`](./monorepo-arch-kit/) | Monorepo 架构评审技能包 / Monorepo Architecture Skill Kit | `skill_md` | `MIT` | Monorepo 包边界与构建权属评审技能包：校验 CODEOWNERS 覆盖率、分层依赖规则、共享库爆炸半径与受影响目标 CI 策略。 |
| [`multi-region-kit`](./multi-region-kit/) | 多区域容灾架构评审技能包 / Multi-Region Architecture Review Kit | `skill_md` | `MIT` | 多区域双活/主备架构评审技能包：审计数据驻留合规、跨区复制延迟、仲裁防脑裂保护、DNS 故障切换与多区成本矩阵。 |
| [`observability-kit`](./observability-kit/) | 可观测性设计评审技能包 / Observability Design-Review Kit | `skill_md` | `MIT` | 基于 OpenTelemetry、RED 与 USE 的可观测性设计评审技能包：审计指标高基数陷阱、结构化日志、链路采样策略、告警路由与 |
| [`onboarding-doc-kit`](./onboarding-doc-kit/) | 入职与上手指南技能包 / Onboarding Guide Skill Kit | `skill_md` | `MIT` | 开发者与用户上手指南生成与审计技能包：校验前置依赖、Day-1/Week-1 里程碑、本地环境自检、术语表与排障条目，评估完整度并生成中 |
| [`oncall-handoff-kit`](./oncall-handoff-kit/) | 值班交接技能包 / On-Call Handoff Skill Kit | `skill_md` | `MIT` | SRE 值班交接与应急就绪技能包：结构化梳理活跃告警、降级组件、待推进发布、噪声监控与跟进项，校验责任人完整性并计算值班风险等级。 |
| [`payments-pci-kit`](./payments-pci-kit/) | 支付结算与 PCI-DSS 合规评审技能包 / Payments Checkout & PCI-DSS Review Kit | `skill_md` | `MIT` | 支付结算与 PCI-DSS 评审技能包：审计卡号令牌化、扣款幂等性、3DS/SCA 强认证、Webhook 异步对账、退款控制与拒付（C |
| [`perf-bench-skill`](./perf-bench-skill/) | 基准测试与压测方法评审技能包 / Benchmark & Load-Testing Review Skill | `skill_md` | `MIT` | 微基准测试与压测方法论评审技能包：审计预热阶段、延迟方差与离群值、开环/闭环发压模型、真实流量配比及性能回归门禁。 |
| [`perf-triage-skill`](./perf-triage-skill/) | 性能排障技能包 / Performance Triage Skill | `skill_md` | `MIT` | 延迟与吞吐性能排障技能包：提供 USE/RED 诊断清单、瓶颈假设排序、基准测试对比、完整度评分与结构化 Markdown 排障备忘录导 |
| [`pr-review-checklist`](./pr-review-checklist/) | 代码评审清单技能包 / PR Review Checklist Skill | `skill_md` | `MIT` | 代码评审与 PR 检查清单技能包：评估改动范围、测试比例、变更风险、破坏性改动与发布说明，识别缺失项、评分评审就绪度并生成结构化评审评语 |
| [`privacy-dpia-skill`](./privacy-dpia-skill/) | 隐私影响评估技能包 / Privacy DPIA Workflow Skill | `skill_md` | `MIT` | 数据保护影响评估（DPIA）工作流技能包：梳理数据主体、字段与处理方，计算可能性×影响风险矩阵，校验安全保障措施，判定审批门禁并生成 D |
| [`product-prd-skill`](./product-prd-skill/) | 产品 PRD 与优先级技能包 / Product PRD & RICE Skill | `skill_md` | `MIT` | 结构化产品需求文档（PRD）技能包，支持目标与验收标准起草、RICE 优先级排序与边界异常用例清单生成。 |
| [`realtime-rtc-kit`](./realtime-rtc-kit/) | 实时通信与 WebSocket/RTC 评审技能包 / Real-Time Sync & RTC Review Kit | `skill_md` | `MIT` | 实时 WebSocket/WebRTC/SSE 同步架构评审技能包：审计重连抖动、心跳超时、消息序号断层补齐、慢消费背压策略与在线状态（ |
| [`release-runbook-kit`](./release-runbook-kit/) | 发布清单与回滚手册技能包 / Release Runbook Kit | `skill_md` | `MIT` | 生产发布清单与回滚手册技能包：生成预检、灰度、全量与回滚检查表，校验 SLO 观察期门禁与审批签字，计算爆炸半径评分并导出规范 Mark |
| [`release-train-kit`](./release-train-kit/) | 发布列车协同治理技能包 / Release-Train Coordination Kit | `skill_md` | `MIT` | 发布列车协同治理技能包：核验切分支时间表、代码冻结豁免、Cherry-Pick 门禁、灰度观察指标（Bake）及 Go/No-Go 干系 |
| [`retro-facil-skill`](./retro-facil-skill/) | 敏捷复盘主持技能包 / Sprint Retro Facilitator Skill | `skill_md` | `MIT` | 敏捷迭代复盘主持技能包：将反馈归类为 Start/Stop/Continue 或 4Ls，统计点票结果，校验带责任人与截止日的 SMAR |
| [`rfc-spec-skill`](./rfc-spec-skill/) | 技术 RFC 方案技能包 / Technical RFC Spec Skill | `skill_md` | `MIT` | 技术 RFC 与设计文档全流程技能包：生成含目标/非目标/备选方案/灰度与安全章节的标准 RFC，检查完整度与待决问题，评估评审就绪度并 |
| [`saas-tenant-skill`](./saas-tenant-skill/) | 多租户 SaaS 隔离架构评审技能包 / Multi-Tenant SaaS Isolation Skill | `skill_md` | `MIT` | 多租户 SaaS 隔离架构评审技能包：审计池化/桥接/独享隔离模型、行级安全（RLS）、吵闹邻居配额、单租户导出备份恢复及上线签核报告。 |
| [`sdk-design-skill`](./sdk-design-skill/) | 公共 SDK 与客户端库评审技能包 / Public SDK Ergonomics Review Skill | `skill_md` | `MIT` | 公共 SDK 与客户端库人体工学评审技能包：审计命名一致性、类型化错误层次、重试与取消语义、分页迭代器、SemVer 稳定性及快速上手文 |
| [`search-rank-skill`](./search-rank-skill/) | 搜索与排序架构评审技能包 / Search & Ranking Architecture Review Skill | `skill_md` | `MIT` | 搜索与排序架构评审技能包：审计召回与精排漏斗、查询改写保护、冷启动策略、在线交叉（Interleaving）A/B 实验及延迟预算检查表 |
| [`sec-threat-skill`](./sec-threat-skill/) | 安全架构评审技能包 / Security Design Review Skill | `skill_md` | `MIT` | 安全架构设计评审技能包：提供覆盖六大控制域的 OWASP/零信任评审清单、控制覆盖率评分、缺失缓解措施识别、门禁判定与安全签核备忘录生成 |
| [`slo-design-skill`](./slo-design-skill/) | SLI/SLO 设计技能包 / SLO Design Skill | `skill_md` | `MIT` | SRE SLI/SLO 与错误预算设计技能包：校验用户旅程 SLI、目标达成率与滚动窗口，计算错误预算与多窗口燃尽率告警阈值，评估质量并 |
| [`sql-migration-skill`](./sql-migration-skill/) | 零停机 SQL 迁移技能包 / SQL Migration Skill | `skill_md` | `MIT` | 零停机 SQL Schema 迁移规划与审查技能包：生成 Expand-Contract 清单、检测锁表与破坏性 DDL、生成回滚脚本、 |
| [`storage-arch-kit`](./storage-arch-kit/) | 对象/块/数据库存储架构评审技能包 / Storage Architecture Review Kit | `skill_md` | `MIT` | 对象、块与数据库存储架构评审技能包：审计分层生命周期、持久性与副本策略、热点前缀倾斜、加密保护、快照机制与出口流量成本估算。 |
| [`streaming-arch-kit`](./streaming-arch-kit/) | 流式平台架构评审技能包 / Event-Streaming Platform Review Kit | `skill_md` | `MIT` | 事件流式平台架构评审技能包：审计分区键与副本因子、消费组再均衡策略、保留与日志压缩配置、Schema 注册中心、积压告警与容量测算。 |
| [`tech-debt-skill`](./tech-debt-skill/) | 技术债台账技能包 / Tech Debt Register Skill | `skill_md` | `MIT` | 技术债台账与优先级规划技能包：支持 WSJF、ICE 与利息率模型评分，按模块与风险聚合热点，规划迭代偿还额度并输出季度技术债报告。 |
| [`tender-bid-skill`](./tender-bid-skill/) | 招投标应标分析技能包 / Tender & Bid Proposal Skill | `skill_md` | `MIT` | 招投标与 RFP 应标技能包，支持关键条款提取、加权评分矩阵清单生成、标书大纲起草与响应性偏离核验。 |
| [`test-strategy-kit`](./test-strategy-kit/) | 测试策略规划技能包 / QA Test Strategy Skill Kit | `skill_md` | `MIT` | 发布 QA 测试策略规划技能包：评估单测/集成/契约/E2E 测试金字塔配比，构建风险驱动测试矩阵，判定稳定性与覆盖率门禁并输出结构化  |
| [`ux-copy-audit-skill`](./ux-copy-audit-skill/) | UX 文案与无障碍审查技能包 / UX Copy Audit Skill | `skill_md` | `MIT` | 产品 UX 微文案与无障碍用语审查技能包：审计报错、空状态、确认框与按钮文案的清晰度、可执行性、术语、语气一致性与长度限制，并给出简洁中 |
| [`vector-db-skill`](./vector-db-skill/) | 向量数据库与混合检索架构技能包 / Vector-DB & Hybrid-RAG Architecture Skill | `skill_md` | `MIT` | 向量数据库与混合 RAG 架构评审技能包：审计 HNSW/IVF 索引参数、元数据预过滤与租户隔离、量化召回与内存测算以及零停机重建索引 |
| [`vendor-eval-skill`](./vendor-eval-skill/) | 供应商评估与自建采购决策技能包 / Vendor Evaluation & Build-vs-Buy Skill | `skill_md` | `MIT` | 自建与采购（Build-vs-Buy）及 SaaS 供应商评估技能包：提供加权 RFP 评分矩阵、安全合规准入门禁、三年 TCO 计算器 |
| [`zero-trust-mesh`](./zero-trust-mesh/) | 零信任服务网格评审技能包 / Zero-Trust Service-Mesh Review Skill | `skill_md` | `MIT` | 零信任服务网格与东西向 mTLS 评审技能包：审计工作负载身份、重试与超时、流量切分、异常实例摘除、Sidecar 资源开销及灰度迁移清 |
