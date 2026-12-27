# 02. 插件市场与管理 / Plugin Marketplace & Management

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/02-plugin-marketplace/`).

- **Official Category ID**: `plugin-marketplace`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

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
