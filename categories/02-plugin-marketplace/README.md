# 02. 插件市场与管理 / Plugin Marketplace & Management

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/02-plugin-marketplace/`).

- **Official Category ID**: `plugin-marketplace`
- **Live Plugins in This Category**: `52` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (52)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`alias-route-planner`](./alias-route-planner/) | 插件意图标签冲突与路由规划器 / Alias & Intent Route Planner | `hybrid` | `MIT` | 插件意图标签冲突分析与动态路由消歧器，计算标签重叠矩阵、检测高歧义查询、推荐差异化双语标签并评估 Top-K 路由准确率。 |
| [`bundle-manifest-qa`](./bundle-manifest-qa/) | 多插件发布包预审门禁器 / Bundle Release Gate QA | `local_bridge` | `MIT` | 多插件发布包预审门禁器，校验 SHA-256 完整性摘要、SPDX 协议合规分布、分类均衡度、能力重叠项并签发确定性发布检查证书。 |
| [`bundle-size-auditor`](./bundle-size-auditor/) | 插件包体与资源预算审计器 / Bundle Size Auditor | `local_bridge` | `MIT` | 离线插件包体与依赖体积审计器，评估 zlib 压缩比、检测重复文件内容、检查必需文件规范并生成字节瘦身优化清单。 |
| [`catalog-alias-gen`](./catalog-alias-gen/) | 插件别名重定向校验器 / Catalog Alias Generator | `local_bridge` | `MIT` | 插件市场同义词、模糊重定向与旧标识别名表构建校验工具，防止重定向环路、多跳链路与死链失效。 |
| [`catalog-badge-svg`](./catalog-badge-svg/) | 插件徽章与卡片SVG生成器 / Catalog Badge SVG | `cloud_mcp` | `MIT` | 面向插件市场 INDEX.json 条目的无障碍 SVG 列表卡片与零信任盾牌徽章生成器，严格转义且零脚本、零外部资源。 |
| [`catalog-dupe-scan`](./catalog-dupe-scan/) | 注册表近重复插件查重器 / Catalog Duplicate Scanner | `local_bridge` | `MIT` | 跨注册表近重复插件查重器，基于字符三元组与词元 Jaccard 相似度综合比对标识、名称、简介与标签并聚类输出整合建议。 |
| [`catalog-facet-gen`](./catalog-facet-gen/) | 插件市场分面导航生成器 / Catalog Facet Generator | `cloud_mcp` | `MIT` | 插件市场导航货架与检索分面生成器，基于 INDEX.json 构建分类树、执行模式与宿主分面、精选新手货架及检索同义词包。 |
| [`catalog-freshness`](./catalog-freshness/) | 插件目录新鲜度追踪器 / Catalog Freshness Tracker | `local_bridge` | `MIT` | 插件目录陈旧度与维护健康追踪工具，综合发版间隔、SemVer 节奏、未关闭问题风险与弃用窗口输出健康评分及归档建议。 |
| [`catalog-graph-hub`](./catalog-graph-hub/) | 生态依赖枢纽分析器 / Catalog Graph Hub | `local_bridge` | `MIT` | 生态依赖枢纽与中心度分析工具，用于识别核心共享插件、孤立单点插件、跨分类桥接节点及以枢纽为核心的新手套装。 |
| [`catalog-i18n-gap`](./catalog-i18n-gap/) | 目录双语本地化审计器 / Catalog I18n Gap Auditor | `local_bridge` | `MIT` | 跨注册表按分类检查中英双语本地化完整度与术语一致性的审计工具，可识别缺失翻译、未译字段与术语漂移。 |
| [`catalog-link-audit`](./catalog-link-audit/) | 注册表链接与域名规范审计器 / Catalog Link Hygiene Auditor | `local_bridge` | `MIT` | 插件注册表链接卫生审计器，校验 HTTPS 强制、域名白名单、规范化标识路径、重复主页检测及冗余查询参数治理。 |
| [`catalog-mirror-qa`](./catalog-mirror-qa/) | 注册表镜像一致性校验器 / Catalog Mirror QA | `local_bridge` | `MIT` | 多区插件注册表镜像一致性校验工具，比对清单与制品摘要、评估同步延迟、识别缺失或陈旧制品并核查容灾切换就绪度。 |
| [`catalog-perf-idx`](./catalog-perf-idx/) | 检索索引性能画像器 / Catalog Perf Indexer | `cloud_mcp` | `MIT` | 插件市场检索索引延迟与内存性能画像工具，用于估算倒排索引体积、预测查询 p95 延迟并检测分片倾斜与重均衡触发条件。 |
| [`catalog-search-sim`](./catalog-search-sim/) | 插件市场检索相关性评测器 / Catalog Search Relevance Sim | `cloud_mcp` | `MIT` | 插件市场双语检索相关性评测器，执行标注查询集并计算 Hit@K、MRR、NDCG 与零结果率，定位盲区并推荐中英意图标签增强项。 |
| [`catalog-seo-audit`](./catalog-seo-audit/) | 插件市场上架文案与检索审计器 / Catalog SEO & Copy Auditor | `cloud_mcp` | `MIT` | 插件市场上架文案与可发现性审计器，评估标题、简介与标签长度、双语对齐、动词清晰度、术语密度及重复描述并输出优化建议。 |
| [`catalog-usage-sim`](./catalog-usage-sim/) | 市场发现漏斗模拟器 / Catalog Usage Simulator | `cloud_mcp` | `MIT` | 插件市场发现漏斗模拟器，建模曝光、点击、安装到 D30 留存各阶段转化，支持货架展位增益测算与精选位轮换规划。 |
| [`changelog-diff-hub`](./changelog-diff-hub/) | 多插件变更日志聚合中心 / Changelog Diff Hub | `local_bridge` | `MIT` | 多插件变更日志聚合器，解析 Keep-a-Changelog 文档，按版本与日期筛选，提取破坏性变更与安全修复并生成统一双语发布公告。 |
| [`dep-isolation-check`](./dep-isolation-check/) | 依赖冲突与隔离健康检查器 / Dependency & Isolation Checker | `local_bridge` | `MIT` | 支持 SemVer/PEP440 约束解析的依赖冲突求解、环依赖检测、加载排序与插件隔离健康度检查工具。 |
| [`dep-license-notice`](./dep-license-notice/) | 多插件许可证与声明聚合器 / Dependency License & Notice Builder | `local_bridge` | `MIT` | 多插件第三方开源声明聚合与 SPDX 合规矩阵构建器，识别缺失或强传染协议、汇总归属声明并校验 THIRD_PARTY_NOTICES. |
| [`deprecation-planner`](./deprecation-planner/) | 插件接口弃用与日落规划器 / Deprecation Lifecycle Planner | `cloud_mcp` | `MIT` | 插件工具与字段弃用生命周期跟踪器，校验日落日期与替代映射、评估消费方影响面、排期分阶段通知并生成双语弃用公告。 |
| [`hybrid-route-switch`](./hybrid-route-switch/) | 云端本地混合路由切换器 / Hybrid Route Switch | `hybrid` | `MIT` | 面向 cloud_mcp 与 local_bridge 的动态混合路由引擎，支持隐私规则、延迟阈值、离线降级与熔断状态机。 |
| [`manifest-i18n-lint`](./manifest-i18n-lint/) | 插件清单双语本地化检查器 / Manifest i18n Linter | `local_bridge` | `MIT` | 多插件清单中英双语本地化检查器，核对缺失译文、术语表一致性、长度比例、品牌与缩写大小写并输出翻译质检表。 |
| [`manifest-migrate-v2`](./manifest-migrate-v2/) | 插件清单 v2 迁移与规范化器 / Manifest Migrator v2 | `local_bridge` | `MIT` | 离线插件清单迁移与规范化器，将 v1、MCP、npm 风格或自定义清单映射为标准 14 键 SuperAI v2 规范，并输出字段差异与 |
| [`mcp-schema-bridge`](./mcp-schema-bridge/) | MCP 工具契约桥接器 / MCP Schema Bridge | `cloud_mcp` | `MIT` | 在 MCP 工具规范、OpenAI/Anthropic 函数调用 schema 与 DSH 工具描述符之间进行双向转换、JSON Sch |
| [`multi-registry-hub`](./multi-registry-hub/) | 多源插件索引聚合中心 / Multi-Registry Hub | `cloud_mcp` | `MIT` | 多源插件索引合并、语义版本去重、中英文意图检索、排序打分与索引差异比对工具。 |
| [`plugin-abi-checker`](./plugin-abi-checker/) | 插件契约 ABI 兼容性检查器 / Plugin ABI Compatibility Checker | `local_bridge` | `MIT` | 插件 TOOL_SPEC 与处理函数契约兼容性检查器，对比新旧版本工具规范、检测移除工具与参数收紧、核对返回信封漂移并计算 SemVer |
| [`plugin-bench-diff`](./plugin-bench-diff/) | 插件性能基准对比器 / Plugin Benchmark Differ | `local_bridge` | `MIT` | 跨版本插件延迟与内存性能基准快照对比工具，提供 Welch t 检验、分位数变化、离群采样检测与回归门禁判定。 |
| [`plugin-bench-suite`](./plugin-bench-suite/) | 插件契约与性能基准套件 / Plugin Benchmark Suite | `local_bridge` | `MIT` | 离线插件工具契约与性能基准套件，校验 TOOL_SPEC 完整性、生成边界测试载荷、统计进程内调用延迟分位（p50/p95/p99）并输 |
| [`plugin-changelog-qa`](./plugin-changelog-qa/) | 语义化版本与变更日志质检器 / SemVer Changelog QA Auditor | `local_bridge` | `MIT` | 语义化版本与变更日志一致性审计器，核验每次版本递增均有对应日志章节、识别缺少主版本升级的破坏性变更并检查双语格式。 |
| [`plugin-dep-matrix`](./plugin-dep-matrix/) | 插件运行能力矩阵器 / Plugin Dependency Matrix | `local_bridge` | `MIT` | 跨目录插件运行能力矩阵工具，支持检查 Python 标准库导入、执行模式分布、宿主兼容下限与运行时冲突检测。 |
| [`plugin-docs-index`](./plugin-docs-index/) | 插件文档全文索引器 / Plugin Docs Index | `local_bridge` | `MIT` | 跨目录多插件 README 与 SKILL 文档全文索引工具，支持构建倒排索引、高亮片段检索、章节覆盖率审计与统一文档站点地图生成。 |
| [`plugin-health-probe`](./plugin-health-probe/) | 插件健康与上架就绪检查器 / Plugin Health Probe | `local_bridge` | `MIT` | 离线插件包健康与上架就绪检查器，校验清单规范、必备文件完整性、文档与工具声明漂移并计算加权市场就绪分值（0-100）。 |
| [`plugin-license-qa`](./plugin-license-qa/) | 插件协议文本一致性核查器 / Plugin License QA | `local_bridge` | `MIT` | 跨插件开源协议兼容性与 LICENSE 文本相似度核查工具，验证清单声明的 SPDX 标识与实际协议文本完全一致。 |
| [`plugin-lock-graph`](./plugin-lock-graph/) | 插件依赖锁与拓扑解析器 / Plugin Lockfile & Graph Resolver | `local_bridge` | `MIT` | 离线插件依赖锁文件构建与校验器，支持 SHA-256 完整性校验、分层拓扑安装顺序解析、菱形与版本冲突检测以及升级影响面差异分析。 |
| [`plugin-manifest-gen`](./plugin-manifest-gen/) | 插件清单脚手架生成器 / Plugin Manifest Generator | `local_bridge` | `MIT` | 基于 Python AST 的 SuperAI v2 插件清单脚手架工具，可自动提取工具声明、推断执行模式、生成双语简介标签并校验 14 |
| [`plugin-manifest-lint`](./plugin-manifest-lint/) | 插件清单规范校验器 / Plugin Manifest Linter | `cloud_mcp` | `MIT` | 严格的 SuperAI 插件清单 Schema 校验器、中英文双语完整度评分器与 SPDX 许可证合规闸门。 |
| [`plugin-mirror-plan`](./plugin-mirror-plan/) | 多区插件镜像同步规划器 / Plugin Mirror Sync Planner | `local_bridge` | `MIT` | 离线多区域注册表镜像同步规划器，比对主备清单、估算增量传输字节、校验 SHA-256 摘要、编排分层同步波次并生成回滚指针。 |
| [`plugin-onboard-lint`](./plugin-onboard-lint/) | 新插件准入预检清单器 / Plugin Onboarding Pre-Flight Lint | `local_bridge` | `MIT` | 新插件提交准入预检清单器，校验标识命名规范、分类契合度、双语质量、协议与测试信号，并自动生成审校人员交接备忘。 |
| [`plugin-owners-lint`](./plugin-owners-lint/) | 插件维护者归属审计器 / Plugin Owners Lint | `local_bridge` | `MIT` | 多插件 CODEOWNERS 与维护者覆盖率审计工具，用于识别无主插件、单人维护巴士因子瓶颈并计算变更评审路由。 |
| [`plugin-perm-auditor`](./plugin-perm-auditor/) | 插件最小权限审计器 / Plugin Permission Auditor | `local_bridge` | `MIT` | 离线插件权限与最小权限审计器，解析清单声明与 Python AST 调用，输出能力风险矩阵、未声明或过度授权检测、信任评级及策略建议。 |
| [`plugin-price-calc`](./plugin-price-calc/) | 插件定价与分成模拟器 / Plugin Price Calculator | `cloud_mcp` | `MIT` | 插件市场分成结算、席位与用量套装定价、档位毛利与创作者收益分配模拟工具，支持折扣优化与盈亏平衡测算。 |
| [`plugin-quota-guard`](./plugin-quota-guard/) | 插件资源配额守卫 / Plugin Quota Guard | `hybrid` | `MIT` | 插件市场资源与配额策略引擎，校验 CPU、内存、超时、工具数、代码量与速率预算，识别嘈杂邻居并模拟集群容量与分级执行报告。 |
| [`plugin-rate-tier`](./plugin-rate-tier/) | 插件套餐权益与门禁评估器 / Plugin Rate Tier Entitlement | `cloud_mcp` | `MIT` | 插件市场套餐与权益矩阵校验器，评估 free/pro/enterprise 特性门禁、单调性约束、历史豁免到期、升级差异与精确席位超额费 |
| [`plugin-release-cal`](./plugin-release-cal/) | 插件发版日历规划器 / Plugin Release Calendar | `cloud_mcp` | `MIT` | 插件发版节奏与封板窗口日历规划工具，支持批次火车排期、禁发日期冲突校验、SemVer 迭代速率分析与维护积压均衡分配。 |
| [`plugin-review-score`](./plugin-review-score/) | 插件上架评审评分卡 / Plugin Review Scorecard | `local_bridge` | `MIT` | 插件市场上架评审加权评分卡，综合评估清单规范、双语文档、工具契约、安全审计信号与测试指标并输出 approve/revise/hold  |
| [`plugin-rollback-mgr`](./plugin-rollback-mgr/) | 插件快照与回滚管理器 / Plugin Rollback Manager | `local_bridge` | `MIT` | 面向本地插件目录的快照清单构建、SHA-256 完整性校验、升级规划与原子回滚引擎。 |
| [`plugin-sandbox-cfg`](./plugin-sandbox-cfg/) | 插件沙箱隔离配置器 / Plugin Sandbox Config Builder | `local_bridge` | `MIT` | 插件隔离与沙箱能力配置构建校验器，声明文件读写范围、环境变量白名单、资源与超时上限及零联网护栏，识别过度授权配置。 |
| [`plugin-sat-solver`](./plugin-sat-solver/) | 插件安装约束求解器 / Plugin SAT Solver | `cloud_mcp` | `MIT` | 纯 Python DPLL SAT 插件安装约束求解器，支持功能开关、平台限制与互斥冲突解析、不可满足核心定位与最小变更集计算。 |
| [`plugin-sbom-merge`](./plugin-sbom-merge/) | 插件目录SBOM聚合器 / Plugin SBOM Merger | `local_bridge` | `MIT` | 跨插件注册表 CycloneDX 精简版物料清单聚合工具，合并插件清单与标准库依赖形成统一目录 SBOM 并支持快照差异与协议统计。 |
| [`plugin-scaffold-gen`](./plugin-scaffold-gen/) | 插件脚手架生成器 / Plugin Scaffold Generator | `local_bridge` | `MIT` | 净室 SuperAI/MCP/DSH 插件脚手架生成器，一键产出合规清单、MIT 许可证、双语文档、源码与 pytest 测试。 |
| [`plugin-sig-policy`](./plugin-sig-policy/) | 插件签名门禁评估器 / Plugin Signing Policy | `local_bridge` | `MIT` | 注册表 M-of-N 维护者签名阈值策略评估工具，基于纯元数据检查密钥轮换期限、吊销签名者与构建来源仲裁。 |
| [`plugin-sig-verify`](./plugin-sig-verify/) | 插件树摘要与防篡改校验器 / Plugin Tree Digest Verifier | `local_bridge` | `MIT` | 离线插件包 SHA-256 树清单生成与防篡改校验器，对归一化相对路径逐文件计算摘要、识别增删改文件并签发确定性发布回执。 |
