# 14. 文档与渲染 / Docs & Rendering

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/14-docs-rendering/`).

- **Official Category ID**: `docs-rendering`
- **Live Plugins in This Batch**: `30` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (30)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`api-changelog-diff`](./api-changelog-diff/) | REST 接口响应差异与迁移指南生成器 / REST Endpoint & Response Diff Doc Builder | `cloud_mcp` | `MIT` | 对比新旧 REST 接口与响应契约目录，检测破坏性字段删除、类型变更与状态码移除，给出 SemVer 升版建议并生成中英文客户迁移指南  |
| [`api-enum-doc-qa`](./api-enum-doc-qa/) | OpenAPI 枚举值文档覆盖与一致性审计器 / OpenAPI Enum Coverage & Drift Auditor | `cloud_mcp` | `MIT` | 审计 OpenAPI 规范中的枚举字段，检测缺失释义、重复值、大小写漂移与弃用项，并自动生成 Markdown 枚举参考表。 |
| [`api-error-catalog`](./api-error-catalog/) | 接口错误码规范与文档生成器 / Structured API Error Code & Doc Generator | `cloud_mcp` | `MIT` | 校验符合 RFC 9457 规范的接口错误码目录，检测状态码与错误标识冲突，生成标准 Problem Details 响应示例，并渲染中 |
| [`api-error-matrix`](./api-error-matrix/) | HTTP 状态码与业务错误码覆盖矩阵器 / HTTP Status vs Error-Code Coverage Matrix | `cloud_mcp` | `MIT` | 审计 OpenAPI 3.x 规范中每个端点的 4xx/5xx 错误响应覆盖率、错误信封 Schema 一致性与可重试标记，输出覆盖矩阵 |
| [`api-examples-qa`](./api-examples-qa/) | OpenAPI 请求响应示例与 Schema 一致性校验器 / OpenAPI Request/Response Example Validator | `cloud_mcp` | `MIT` | 校验 OpenAPI 3.x 规范内联的请求与响应 JSON 示例与组件 Schema 的一致性，精准捕获类型、必填字段和枚举漂移。 |
| [`api-field-naming`](./api-field-naming/) | REST 接口字段命名风格一致性审计器 / REST JSON Field Naming & Case Linter | `cloud_mcp` | `MIT` | 扫描 OpenAPI 与 JSON Schema 属性名，校验 snake_case/camelCase/kebab-case 命名一致 |
| [`api-pagination-qa`](./api-pagination-qa/) | REST 分页排序与过滤契约规范审计器 / REST Pagination & Filtering Contract QA | `cloud_mcp` | `MIT` | 审计 REST 列表接口契约中的游标/偏移分页一致性、最大 limit 边界、稳定二级排序键与过滤参数类型完整性。 |
| [`api-postman-conv`](./api-postman-conv/) | OpenAPI 转接口调试集合编译器 / OpenAPI to Declarative Request Collection | `cloud_mcp` | `MIT` | 将 OpenAPI 3.x 规范转换为按标签分组的声明式接口调试集合 JSON（含合成示例载荷），导出环境变量占位字典，并生成 Mark |
| [`api-rate-doc-gen`](./api-rate-doc-gen/) | API 限流档位表与配额说明文档生成器 / API Rate-Limit Policy & Tier Docs Forge | `cloud_mcp` | `MIT` | 将声明式 API 限流与配额规则（RPM/TPM/突发/响应头）编译为双语 Markdown 与零外部依赖 HTML 文档及 429 重 |
| [`api-sdk-changelog`](./api-sdk-changelog/) | 多语言 SDK 发版特性对齐审计器 / Multi-Language SDK Release Parity Auditor | `cloud_mcp` | `MIT` | 对比多语言 SDK（Python/TS/Go/Java）的接口特性矩阵与更新日志，自动标记滞后端点、SemVer 版本漂移与待弃用项。 |
| [`api-version-diff`](./api-version-diff/) | 多版本 OpenAPI 兼容矩阵与废弃追踪器 / Multi-Version OpenAPI Matrix & Deprecate | `cloud_mcp` | `MIT` | 对比多版本 OpenAPI（v1/v2/v3）规范，生成端点兼容支持矩阵、废弃倒计时追踪表与字段移除迁移指引。 |
| [`arch-c4-diagram`](./arch-c4-diagram/) | C4 架构模型转 Mermaid 与 SVG 渲染器 / C4 Architecture Model to Mermaid & SVG | `cloud_mcp` | `MIT` | 校验 C4 Context/Container/Component 架构 JSON 模型的孤立节点、悬空连线与缺失技术说明，并渲染 Me |
| [`bib-citation-fmt`](./bib-citation-fmt/) | BibTeX 参考文献格式化器 / BibTeX Citation Formatter | `cloud_mcp` | `MIT` | 解析 BibTeX 并输出 APA、MLA、IEEE、Chicago 与 GB/T 7714-2015 格式引用，支持重复 DOI/标题 |
| [`bid-doc-typesetter`](./bid-doc-typesetter/) | 标书精排与合规校验器 / Tender & Bid Document Typesetter | `cloud_mcp` | `MIT` | 校验标书与招标文件响应矩阵、核查跨章节金额与日期一致性，自动生成多级条款编号及可打印 HTML 文档与目录。 |
| [`changelog-md-merge`](./changelog-md-merge/) | 多仓变更日志汇总与格式化器 / Monorepo Changelog Aggregator & Linter | `cloud_mcp` | `MIT` | 解析、校验并汇总多包 Monorepo 的 Keep-a-Changelog 变更日志，支持 SemVer 与日期顺序校验、条目去重，以 |
| [`changelog-rss-gen`](./changelog-rss-gen/) | 变更日志转 Atom 与 JSON Feed 编译器 / Keep-a-Changelog to Atom/JSON Feed Engine | `cloud_mcp` | `MIT` | 解析 Keep-a-Changelog Markdown 变更日志并编译为标准的 Atom 1.0 XML 与 JSON Feed 1. |
| [`changelog-semver`](./changelog-semver/) | 变更日志未发布段转正式发版晋升器 / SemVer Unreleased-to-Release Promoter | `cloud_mcp` | `MIT` | 校验 Keep-a-Changelog 的 [Unreleased] 段落，一键晋升为带日期的 SemVer 正式版本，自动更新 RFC |
| [`codebook-doc-gen`](./codebook-doc-gen/) | 数据集字典与字段说明书编译器 / Dataset Schema & Data Dictionary Compiler | `cloud_mcp` | `MIT` | 从 CSV 或 JSONL 样本自动推断字段类型、缺失率、基数、分位数及 PII 隐私风险标识，并编译生成双语 Markdown 或零外 |
| [`contract-clause-map`](./contract-clause-map/) | 合同条款结构映射与比对清单 / Contract Clause Map & Diff Checklist | `cloud_mcp` | `MIT` | 将合同文本解析为多级条款树，按模板清单核查缺失条款，提取各方义务与期限节点，并渲染零外链并排条款差异 HTML 报告。 |
| [`csv-pivot-cleaner`](./csv-pivot-cleaner/) | CSV 清洗与透视表工具 / CSV Pivot Cleaner | `local_bridge` | `MIT` | 支持 CSV/TSV 数据画像、清洗（去空格、去重、补缺失、类型转换、日期标准化）以及透视表聚合（sum/count/avg/min/m |
| [`csv-report-cards`](./csv-report-cards/) | 表格数据转卡片式打印报表引擎 / Row-Per-Card Printable HTML Report Forge | `cloud_mcp` | `MIT` | 将结构化 CSV 或 JSON 数据记录转换为响应式零外部依赖卡片式打印 HTML 报表，支持 KPI 徽章、分组渲染与分页样式。 |
| [`csv-to-md-report`](./csv-to-md-report/) | 数据表转高管摘要报表编译器 / CSV/JSON Dataset to Executive Markdown Report | `cloud_mcp` | `MIT` | 对 CSV 或 JSON 数据集进行统计画像，计算分位数、均值方差、IQR 异常值与 Top-N 排名，并编译为精美的双语高管摘要 Ma |
| [`decision-matrix-md`](./decision-matrix-md/) | 加权技术选型与决策矩阵渲染器 / Weighted Trade-off & RFC Decision Matrix | `cloud_mcp` | `MIT` | 对多方案技术选型执行权重归一化加权评分，通过权重扰动敏感性分析检验排名稳定性，并输出适合 RFC 评审的 Markdown 或零外链 H |
| [`diagram-seq-svg`](./diagram-seq-svg/) | 声明式时序图纯 SVG 渲染引擎 / Declarative Sequence Diagram SVG Engine | `cloud_mcp` | `MIT` | 将包含参与者、消息、注释与分支块的 JSON 时序图规范编译为零外部依赖的纯 SVG 矢量图及等价 Mermaid 文本。 |
| [`doc-acronym-audit`](./doc-acronym-audit/) | 文档缩略词首次释义与一致性审计器 / Acronym Definition & Consistency Auditor | `cloud_mcp` | `MIT` | 扫描技术文档中未定义的大写缩略词和前后不一致的全称展开，并自动生成按字母排序的 Markdown 缩略词对照表。 |
| [`doc-broken-ref`](./doc-broken-ref/) | 多文档图片附件孤儿与断链巡检器 / Multi-File Cross-Ref & Asset Orphan QA | `cloud_mcp` | `MIT` | 巡检多文件 Markdown 文档树与资源清单，精确识别失效相对链接、孤儿图片附件及 Linux 大小写敏感路径失配问题。 |
| [`doc-changelog-qa`](./doc-changelog-qa/) | Keep-a-Changelog 规范与版本日期审计器 / Keep-a-Changelog Format & Link Auditor | `cloud_mcp` | `MIT` | 校验 CHANGELOG.md 是否符合 Keep-a-Changelog 规范，检查分类标题、ISO 日期、SemVer 降序排列、重 |
| [`doc-checklist-md`](./doc-checklist-md/) | Markdown 任务清单进度统计与阻塞追踪器 / Interactive Markdown Task-List Rollup QA | `cloud_mcp` | `MIT` | 解析多章节 Markdown 复选框任务清单，自动计算完成率、逾期项、负责人负载统计与阻塞摘要报告。 |
| [`doc-freshness-map`](./doc-freshness-map/) | 技术文档评审到期与维护归属看板 / Docs Review-Date & Ownership Decay Map | `cloud_mcp` | `MIT` | 审计技术文档评审元数据（负责人、上次评审日与有效期），按访问权重排序过期页面，汇总团队维护衰减度，制定季度刷新排期并渲染零外链 HTML |
| [`doc-glossary-diff`](./doc-glossary-diff/) | 双版本项目术语表变更与重命名对比器 / Two-Version Project Glossary Differ | `cloud_mcp` | `MIT` | 对比双版本项目术语表，识别新增、删除、释义修改与疑似重命名/别名迁移术语，并生成结构化 Markdown 变更日志。 |
