# 14. 文档与渲染 / Docs & Rendering

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/14-docs-rendering/`).

- **Official Category ID / 官方分类 ID**: `docs-rendering`
- **Live Plugins / 收录插件数**: `97` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (97)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`doc-glossary-svg`](./doc-glossary-svg/) | 概念关系图谱与术语连线纯 SVG 引擎 / Concept Map & Knowledge Graph SVG Builder | `cloud_mcp` | `MIT` | 校验术语概念节点与关系连线完整性，自动计算清晰的分层图谱布局，并渲染带图例分组与关系标签的零外链纯 SVG 概念图谱（支持明暗主题）与  |
| [`doc-heading-lint`](./doc-heading-lint/) | Markdown 标题层级编号与风格规范校验器 / Markdown Heading Hierarchy & Style Auditor | `cloud_mcp` | `MIT` | 审计 Markdown 文档标题跳级、重名、末尾标点、过深层级与缺失 H1，并支持安全地自动生成或移除多级章节编号。 |
| [`doc-readability-qa`](./doc-readability-qa/) | 中英技术文档可读性与风格质检器 / Bilingual Tech-Doc Readability & Style QA | `cloud_mcp` | `MIT` | 评估中英文技术文档的 Flesch/FK 可读性等级、中文句长方差、被动语态与行话密度，检测无语言标记代码块与标题跳级并输出改进建议。 |
| [`doc-reading-path`](./doc-reading-path/) | 技术文档前置依赖图与学习路径生成器 / Docs Prerequisite DAG & Learning Path Gen | `cloud_mcp` | `MIT` | 根据文档前置依赖、难度等级与预计阅读时长构建有向无环图，检测循环依赖与断链并生成拓扑排序学习路径与 Mermaid 图。 |
| [`doc-semantic-diff`](./doc-semantic-diff/) | 文档语义差异对比器 / Doc Semantic Diff | `cloud_mcp` | `MIT` | 支持段落/章节/句子级 Markdown 与文本差异对比，输出统一 diff、相似度、移动章节检测和独立 HTML 并排报告。 |
| [`doc-style-lint`](./doc-style-lint/) | 中英技术写作标点空格与排版风格审计器 / Bilingual Technical Writing Style Linter | `cloud_mcp` | `MIT` | 审计中英文技术文档中的盘古之白间距、全半角标点混用、弯引号、连续空格与行尾空白，并支持自动无损排版修复。 |
| [`doc-toc-depth-qa`](./doc-toc-depth-qa/) | 长文结构均衡度与章节字数分布审计器 / Long-Form Document Structure & Balance QA | `cloud_mcp` | `MIT` | 分析长篇 Markdown 文档各章节字数分布、标题嵌套深度方差、缺失摘要与超长段落，输出结构均衡度评分与纯 SVG 分布图。 |
| [`erd-sql-diagram`](./erd-sql-diagram/) | SQL 建表语句转 ER 图渲染器 / SQL DDL to Mermaid & SVG ER Diagrammer | `cloud_mcp` | `MIT` | 解析含主键、外键与唯一约束的 SQL CREATE TABLE 建表语句，校验外键引用完整性，并渲染 Mermaid erDiagram |
| [`faq-kb-structurer`](./faq-kb-structurer/) | 帮助中心 FAQ 与知识库结构审计器 / Support FAQ & Knowledge-Base Auditor | `cloud_mcp` | `MIT` | 解析 Q&A 知识库 Markdown，聚类检测重复或相似问题，校验内部交叉引用，并生成 FAQPage JSON-LD 结构化数据与零 |
| [`gantt-timeline-svg`](./gantt-timeline-svg/) | 项目里程碑与甘特图纯 SVG 渲染器 / Milestone & Dependency Gantt SVG Renderer | `cloud_mcp` | `MIT` | 基于关键路径法（CPM）对含依赖任务进行排期并计算浮动时间与环检测，渲染带里程碑菱形、关键路径高亮与进度条的零外链纯 SVG 甘特图及  |
| [`glossary-term-lint`](./glossary-term-lint/) | 中英文术语表一致性校验器 / Bilingual Glossary & Terminology Auditor | `cloud_mcp` | `MIT` | 对照受控中英文术语表校验双语文档中的禁用术语、不一致译法与未展开缩略语，生成规范化替换建议并导出排序后的 Markdown 术语索引表。 |
| [`html-email-inline`](./html-email-inline/) | 邮件 CSS 样式内联化与兼容性编译器 / CSS-to-Inline-Style Email HTML Compiler | `cloud_mcp` | `MIT` | 基于纯标准库 html.parser 将邮件模板中的 <style> 样式内联到匹配元素，剔除不兼容属性并输出邮件客户端兼容性警告。 |
| [`invoice-pdf-html`](./invoice-pdf-html/) | 可打印报价单与对账单排版引擎 / Print-Ready Invoice & Quote HTML Engine | `cloud_mcp` | `MIT` | 使用精确 Decimal 计算行项目小计、折扣与税额，审计账单算术一致性，并渲染支持中英文表头与 A4 打印样式的零外链 HTML 报价 |
| [`latex-table-forge`](./latex-table-forge/) | 数据转 LaTeX 学术三线表工坊 / Data-to-LaTeX Booktabs Table Forge | `cloud_mcp` | `MIT` | 将 CSV、JSON 或 Markdown 表格转换为符合学术规范的 LaTeX booktabs/longtable/tabularx |
| [`legal-privacy-map`](./legal-privacy-map/) | 数据流向与隐私声明合规核对套件 / Data Flow & Privacy Notice Checklist Kit | `cloud_mcp` | `MIT` | 审计应用数据收集清单中的收集目的、合法依据、留存期限、加密与删除路径，生成双语隐私声明摘要表（Record of Processing  |
| [`md-book-assembler`](./md-book-assembler/) | 多章 Markdown 电子书组装器 / Multi-Chapter Markdown Book Assembler | `cloud_mcp` | `MIT` | 按章节清单组装多章 Markdown 电子书，校验跨章链接与锚点完整性，自动关联术语表，并渲染含阅读时长与打印样式的零外链单文件 HTM |
| [`md-callout-convert`](./md-callout-convert/) | 跨平台 Markdown 提示框语法转换器 / Cross-Platform Markdown Callout Converter | `cloud_mcp` | `MIT` | 在 GitHub Alerts、Obsidian、MkDocs/PyMdown、Docusaurus 指令与语义化 HTML aside |
| [`md-code-excerpt`](./md-code-excerpt/) | 文档代码摘录与源码行号同步校验器 / Source Snippet Sync & Line-Anchor Sync | `cloud_mcp` | `MIT` | 校验嵌入 Markdown 文档的代码摘录与标准源码块是否一致，精准标记过期漂移片段、生成统一 diff 并支持一键同步刷新。 |
| [`md-code-tabs-gen`](./md-code-tabs-gen/) | 跨平台多语言代码选项卡生成器 / Multi-Language Tabbed Code Block Forge | `cloud_mcp` | `MIT` | 将多语言代码示例组编译为 MkDocs Material 选项卡、Docusaurus <Tabs> 或零脚本纯 CSS HTML 选项 |
| [`md-codeblock-lint`](./md-codeblock-lint/) | Markdown 代码块语法与语言标注审计器 / Markdown Code-Fence Syntax & Info Auditor | `cloud_mcp` | `MIT` | 提取 Markdown 中的围栏代码块，离线校验 JSON、Python AST 与 INI 语法，标记缺失语言标识、未闭合围栏与超宽行 |
| [`md-diff-changelog`](./md-diff-changelog/) | 双版本技术文档结构差异与迁移说明器 / Two-Version Docs Diff & Migration Notes | `cloud_mcp` | `MIT` | 对双版本 Markdown 文档执行章节级结构化对比（标题、表格、代码块），自动生成清晰的迁移说明与变更摘要。 |
| [`md-doc-outline`](./md-doc-outline/) | Markdown 文档大纲与排版器 / Markdown Doc Outline | `cloud_mcp` | `MIT` | 将 Markdown 转换为带锚点的结构化目录大纲、可直接打印导出 PDF/Word 的独立 HTML，以及按标题拆分的 PPT 幻灯片 |
| [`md-footnote-tidy`](./md-footnote-tidy/) | Markdown 脚注与引用编号整理器 / Markdown Footnote, Citation & Ref Tidier | `cloud_mcp` | `MIT` | 自动按出现顺序重排 Markdown 脚注编号，将行内链接转换为规范引用式链接，检测孤立或未定义脚注，并生成格式化的参考文献汇总章节。 |
| [`md-footnotes-to-end`](./md-footnotes-to-end/) | 内联引用尾注与参考文献格式互转器 / Inline Citation, Endnote & Bib Converter | `cloud_mcp` | `MIT` | 在 Markdown 行内脚注、编号尾注及 IEEE/APA 风格参考文献列表之间互转，并审计悬空引用与未定义注脚。 |
| [`md-front-migrate`](./md-front-migrate/) | 静态站点文档元数据批量迁移器 / Static-Site Frontmatter Schema Migrator | `cloud_mcp` | `MIT` | 在 Hugo、Astro、Docusaurus 与 VitePress 静态站点规范间批量迁移 Markdown 前置元数据，支持字段映 |
| [`md-gloss-extract`](./md-gloss-extract/) | 技术文档高频专有术语自动提取器 / Candidate Domain Term Extractor for Docs | `cloud_mcp` | `MIT` | 基于 n-gram 与 TF-IDF 打分从 Markdown 文档中自动提取 CamelCase、短横线标识符、缩写与中文专有术语候选 |
| [`md-gloss-linker`](./md-gloss-linker/) | Markdown 术语缩写解释与标题标注器 / Markdown Abbreviation & Hover-Title Gen | `cloud_mcp` | `MIT` | 在跳过代码块的前提下管理 Markdown 缩写定义（*[ACR]: 全称），支持批量插入、审计未定义或未用缩写以及渲染 HTML <a |
| [`md-img-alt-audit`](./md-img-alt-audit/) | Markdown 图片替代文本与路径审计器 / Markdown Image Alt, Path & Size Auditor | `cloud_mcp` | `MIT` | 扫描 Markdown 文档中的缺失或文件名式图片替代文本、未优化位图格式、失效相对路径与外链盗链风险。 |
| [`md-link-doctor`](./md-link-doctor/) | Markdown 站内链接与锚点体检医生 / Markdown Internal Link & Anchor Doctor | `cloud_mcp` | `MIT` | 体检多文件 Markdown 文档集中的相对路径链接、GFM 标题锚点、重复 ID、图片 alt 描述缺失与孤儿页面，并输出可执行的修复 |
| [`md-link-ref-norm`](./md-link-ref-norm/) | Markdown 内联链接与文末引用互转整理器 / Inline vs Reference Markdown Link Tidier | `cloud_mcp` | `MIT` | 在 Markdown 内联链接与去重后的文末引用式链接之间双向互转（严格跳过代码块），并审计悬空标签、未用定义与重复引用。 |
| [`md-section-split`](./md-section-split/) | 长篇 Markdown 按章节拆分与索引构建器 / Long Markdown Splitter & Frontmatter Kit | `cloud_mcp` | `MIT` | 按标题层级将超长 Markdown 文档拆分为带 YAML Frontmatter、上下章导航链接与唯一 slug 的章节数组，并生成侧 |
| [`md-slides-notes`](./md-slides-notes/) | 演示讲稿提词与幻灯片时长同步器 / Presenter Script, Timing & Slide-Note Sync | `cloud_mcp` | `MIT` | 解析 Markdown 幻灯片与演讲者备注，计算每页讲稿时长、累计时间轴节点、超时预警，并生成零外部依赖的可打印提词手卡。 |
| [`md-table-beautify`](./md-table-beautify/) | Markdown 表格对齐排序与规范整理器 / Markdown Table Formatter, Sorter & Linter | `cloud_mcp` | `MIT` | 解析、校验、对齐并排序 GFM Markdown 表格，精确计算中英文宽字符显示宽度进行补齐，检测参差不齐的行列并支持一键转换为 CSV |
| [`md-toc-injector`](./md-toc-injector/) | GFM 文档目录自动生成与一致性校验器 / GFM Table-of-Contents Generator & Checker | `cloud_mcp` | `MIT` | 生成确定性的 GFM 风格 Markdown 目录块（兼容中英文标题并跳过代码块），检测已有目录与正文标题的漂移偏差及重复锚点，并支持无 |
| [`meeting-min-forge`](./meeting-min-forge/) | 结构化会议纪要与待办行动编译器 / Structured Meeting Minutes & Action Compiler | `cloud_mcp` | `MIT` | 将原始会议笔记解析为决议、负责人待办事项、截止日期与待确认问题，核查无主或逾期任务，并导出结构化 Markdown 纪要与按人分组的跟进 |
| [`mermaid-lint-fix`](./mermaid-lint-fix/) | Mermaid 图表语法校验与精修器 / Mermaid Diagram Syntax & Layout Linter | `cloud_mcp` | `MIT` | 解析并校验 Mermaid 流程图、时序图、状态图与 ER 图，检测未加引号特殊字符、未闭合块、保留字节点与不可达节点，并提供确定性自动 |
| [`openapi-doc-render`](./openapi-doc-render/) | OpenAPI 接口文档与示例渲染器 / OpenAPI Spec & SDK Doc Renderer | `cloud_mcp` | `MIT` | 校验 OpenAPI 3.x 接口规范，渲染 Markdown 与零外链 HTML 文档，生成 Python/TypeScript 调用 |
| [`readme-badge-audit`](./readme-badge-audit/) | 开源项目 README 结构与完整度体检器 / Open-Source README Structure & Quality QA | `cloud_mcp` | `MIT` | 评估开源项目 README 在安装、用法、API、测试、协议及双语覆盖方面的完整度，检测失效相对链接与遗留占位符，并生成规范的双语 RE |
| [`release-blog-draft`](./release-blog-draft/) | 变更日志转双语发版博客工坊 / Changelog to Bilingual Release Blog Studio | `cloud_mcp` | `MIT` | 将结构化变更日志转化为精炼的中英文双语发版博客草稿、亮点卡片、破坏性变更迁移提示、字数受控的社媒串文以及零外链 HTML 发布文章。 |
| [`report-chart-svg`](./report-chart-svg/) | 纯 SVG 数据报表图表引擎 / Pure-SVG Data Report Chart Engine | `cloud_mcp` | `MIT` | 零依赖纯 Python 渲染高质量 SVG 数据图表，支持柱状图、分组柱状图、折线图、面积图、环形图与散点图，含智能刻度缩放、图例与明暗 |
| [`resume-ats-render`](./resume-ats-render/) | 简历校验与 ATS 渲染器 / Resume ATS Renderer | `cloud_mcp` | `MIT` | 校验 JSON Resume 结构并评分完整度、对比职位描述计算 ATS 关键词匹配度，渲染中英双语 Markdown 与可打印独立 H |
| [`resume-jd-matcher`](./resume-jd-matcher/) | 双语岗位需求与能力匹配度分析器 / Bilingual JD Skill-Gap & Keyword Matcher | `cloud_mcp` | `MIT` | 从双语简历与岗位描述中抽取技能关键词，按必备与加分项权重计算匹配度得分，并生成按优先级排序的技能缺口补齐学习清单 Markdown 报告 |
| [`rfc-adr-studio`](./rfc-adr-studio/) | RFC 与架构决策记录工坊 / RFC & ADR Architecture Decision Studio | `cloud_mcp` | `MIT` | 校验 ADR 与 RFC 文档前置元数据及章节结构，约束生命周期状态流转，生成带引用一致性检查的目录索引与 Mermaid 依赖关系图。 |
| [`runbook-drill-gen`](./runbook-drill-gen/) | 演练剧本与故障桌面推演生成器 / GameDay Chaos Drill & Tabletop Script Kit | `cloud_mcp` | `MIT` | 将服务架构与依赖清单编译为 GameDay 故障桌面推演剧本、按分钟编排的故障注入时间轴、观察员检查清单以及可量化的演练复盘评分报告。 |
| [`slide-deck-compiler`](./slide-deck-compiler/) | Markdown 演示文稿编译器 / Markdown Slide Deck Compiler | `cloud_mcp` | `MIT` | 将带前置元数据、演讲者备注与双栏布局的 Markdown 编译为零外链独立 HTML 演示文稿，并提供演讲时长估算与内容密度检查。 |
| [`slides-outline-qa`](./slides-outline-qa/) | 高管汇报 PPT 逻辑主线与页数质检器 / Executive Presentation Storyline & Arc QA | `cloud_mcp` | `MIT` | 按 SCQA 与金字塔原理审计高管汇报 PPT 大纲，检查结论式标题、逻辑闭环完整性、要点密度与单页时长分配，并生成多场景汇报大纲模板。 |
| [`sop-runbook-lint`](./sop-runbook-lint/) | 运维手册与 SOP 规范质检器 / Runbook & SOP Completeness Auditor | `cloud_mcp` | `MIT` | 质检 Markdown 运维手册与 SOP 的前置条件、回滚步骤、验收核查项、复审日期新鲜度与内部失效锚点，并导出可执行的 JSON 检 |
| [`spec-glossary-xref`](./spec-glossary-xref/) | 技术文档术语自动内链与索引生成器 / Auto-Cross-Reference Technical Spec Linker | `cloud_mcp` | `MIT` | 在技术文档首次出现的术语上自动注入内链（跳过标题、代码块和已有链接），检测别名歧义并生成文末术语索引。 |
| [`spec-open-qs-log`](./spec-open-qs-log/) | 技术方案待决问题与签审台账引擎 / Design Doc Open-Questions & Signoff Log | `cloud_mcp` | `MIT` | 扫描技术方案与 RFC 草案中的 [OPEN]/[TBD]/[DECISION] 标记，追踪负责人与截止日期，拦截未闭环 P0 项并生成 |
| [`spec-req-tracer`](./spec-req-tracer/) | 需求到测试用例追溯矩阵引擎 / PRD-to-Test Requirement Traceability Matrix | `cloud_mcp` | `MIT` | 将 PRD 需求与设计章节、API 接口及测试用例 ID 交叉关联，审计未覆盖需求与孤儿产物并计算优先级加权覆盖率，输出 Markdow |
| [`superai-office-preview`](./superai-office-preview/) | SuperAI Office 文档只读预览器 / SuperAI Office Preview | `local_bridge` | `MIT` | 零依赖纯标准库 Office 文档（DOCX/XLSX/PPTX/CSV）只读解析与 Markdown 预览器，内置 VBA 宏与外链安 |
| [`svg-bar-spark-cmp`](./svg-bar-spark-cmp/) | 子弹图与目标达成对比纯 SVG 工坊 / Bullet Chart & Target-Benchmark SVG Lab | `cloud_mcp` | `MIT` | 将指标实际值、目标值与三档定性区间渲染为零外部依赖的纯 SVG 子弹图，支持暗亮双主题、达成率计算与 Markdown 对比报表。 |
| [`svg-funnel-chart`](./svg-funnel-chart/) | 转化漏斗与阶段流失纯 SVG 渲染工坊 / Conversion Funnel & Cohort Flow SVG Lab | `cloud_mcp` | `MIT` | 将阶段转化数据渲染为零外部依赖的纯 SVG 漏斗图（水平/阶梯双布局），自动计算留存与流失率并支持暗亮双主题与双组对比。 |
| [`svg-heatmap-grid`](./svg-heatmap-grid/) | 贡献热力网格与日历活动纯 SVG 引擎 / GitHub-Style Contribution & Activity SVG | `cloud_mcp` | `MIT` | 将日期活动计数与二维矩阵数据渲染为零外部依赖的纯 SVG 贡献热力网格，支持自适应色阶、tooltip 提示与暗亮双主题。 |
| [`svg-kanban-board`](./svg-kanban-board/) | 敏捷看板与冲刺泳道纯 SVG 渲染器 / Sprint Kanban & Milestone Board SVG Engine | `cloud_mcp` | `MIT` | 将包含列、卡片与在制品上限的 JSON 敏捷看板编译为零外部依赖 SVG 泳道图、Markdown 摘要及阻塞瓶颈审计报告。 |
| [`svg-org-chart-gen`](./svg-org-chart-gen/) | 组织与服务归属树状图纯 SVG 引擎 / Team & Service Ownership Tree SVG Engine | `cloud_mcp` | `MIT` | 基于团队或服务归属 JSON 自动计算整洁的层级树布局，审计管理幅度、层级深度与缺失负责人，并渲染支持明暗主题的零外链纯 SVG 组织与 |
| [`svg-radar-chart`](./svg-radar-chart/) | 多维能力雷达图与对比多边形纯 SVG 工坊 / Multi-Axis Spider / Radar Chart SVG Lab | `cloud_mcp` | `MIT` | 将多维指标与多系列对比数据渲染为零外部依赖的纯 SVG 雷达图/蛛网图，支持同心网格环、半透明多边形、图例与暗亮双主题。 |
| [`svg-sankey-flow`](./svg-sankey-flow/) | 比例桑基流向图纯 SVG 渲染引擎 / Proportional Sankey Flow SVG Engine | `cloud_mcp` | `MIT` | 校验加权有向流网络的节点守恒性，并将其渲染为零外部依赖的纯 SVG 桑基图，支持平滑贝塞尔流带、悬浮提示与暗亮双主题。 |
| [`svg-timeline-hor`](./svg-timeline-hor/) | 产品路线图与版本里程碑横向 SVG 渲染器 / Horizontal Product Roadmap SVG Renderer | `cloud_mcp` | `MIT` | 将多季度、多泳道的产品规划与里程碑 JSON 渲染为零外部依赖的横向纯 SVG 路线图，支持状态配色、暗亮双主题与 Markdown 摘 |
| [`svg-venn-matrix`](./svg-venn-matrix/) | 韦恩图与功能对比矩阵纯 SVG 工坊 / Venn, Euler & Feature-Matrix SVG Lab | `cloud_mcp` | `MIT` | 将集合交并数据与产品功能对比表渲染为零外部依赖的 2/3 集合纯 SVG 韦恩图及无障碍 HTML 对比矩阵。 |
| [`table-diff-render`](./table-diff-render/) | 表格数据行列级差异高亮渲染器 / Tabular Dataset Row/Cell Diff HTML Renderer | `cloud_mcp` | `MIT` | 按主键匹配 CSV 或 JSON 表格行，计算列增删与单元格级差异（含数值变化量），并输出统计摘要、Markdown 差异表与零外链高亮 |
| [`table-pivot-md`](./table-pivot-md/) | 多维数据透视与汇总 Markdown 编译器 / Multi-Dimension Pivot & Rollup MD Compiler | `cloud_mcp` | `MIT` | 对结构化记录执行行列多维透视聚合（求和、均值、计数、最值），自动计算小计与占比并输出 CJK 等宽对齐 Markdown 或零依赖 HT |
| [`table-schema-doc`](./table-schema-doc/) | 表结构文档与 ER 图生成器 / Table Schema Documenter | `cloud_mcp` | `MIT` | 解析 JSON Schema 或 SQL DDL（CREATE TABLE），自动生成 Markdown 数据字典、Mermaid ER |
| [`tech-spec-scorer`](./tech-spec-scorer/) | 技术方案与设计文档完整度评分器 / Engineering Design Doc & RFC Quality Scorer | `cloud_mcp` | `MIT` | 从目标、非目标、备选方案、安全隐私、灰度发布、回滚策略与可观测性等维度为技术方案和 RFC 评分，输出缺口清单、修订对比与分场景模板。 |
| [`wiki-orphan-graph`](./wiki-orphan-graph/) | 文档知识图谱与孤岛页面排查器 / Docs Knowledge Graph & Orphan Page Finder | `cloud_mcp` | `MIT` | 解析 Markdown 与 WikiLink 内链构建文档知识图谱，使用纯 Python PageRank 计算核心枢纽页，排查不可达孤 |
| [`yaml-doc-schema`](./yaml-doc-schema/) | YAML 配置转参考文档生成器 / YAML Config to Reference Docs Generator | `cloud_mcp` | `MIT` | 解析带注释说明的 YAML 子集配置模板，自动提取字段路径、类型与默认值，生成 Markdown/零外链 HTML 参考文档及环境变量映 |
| [`yaml-front-audit`](./yaml-front-audit/) | 文档 Frontmatter 元数据规范审计器 / Docs Frontmatter & Metadata Schema Linter | `cloud_mcp` | `MIT` | 零依赖解析 Markdown 的 YAML 子集 Frontmatter，校验必填字段、日期格式、标签数量与草稿状态，检测重复 slug |
