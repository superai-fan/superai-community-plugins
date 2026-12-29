# 21. Git 与代码评审 / Git & Code Review

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/21-git-code-review/`).

- **Official Category ID / 官方分类 ID**: `git-code-review`
- **Live Plugins / 收录插件数**: `98` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (98)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
| :--- | :--- | :--- | :--- | :--- |
| [`api-break-detector`](./api-break-detector/) | Python 公共 API 破坏性变更检测器 / Python Public API Breaking-Change Detector | `cloud_mcp` | `MIT` | 通过 AST 对比前后两份 Python 模块快照，检测公共符号删除、参数改名/重排、默认值收紧与类型注解变更，并推荐 SemVer 版 |
| [`branch-hygiene-audit`](./branch-hygiene-audit/) | 分支与提交卫生审计器 / Branch Hygiene Audit | `local_bridge` | `MIT` | 离线分支与提交卫生审计工具，识别过期/已合并/孤立分支、命名规范违例与超大提交，并仅以文本建议形式输出清理命令。 |
| [`branch-merge-sim`](./branch-merge-sim/) | 发版列车与多分支合入拓扑规划器 / Release Train & Branch Merge Topology Planner | `cloud_mcp` | `MIT` | 模拟多特性分支合入发版列车的最优拓扑顺序，量化冲突风险、陈旧漂移与 cherry-pick 滞后并规划集成波次。 |
| [`changelog-auto-gen`](./changelog-auto-gen/) | 变更日志自动生成器 / Changelog Auto Generator | `local_bridge` | `MIT` | Conventional Commits 解析器、SemVer 版本号递增计算器（major/minor/patch）、Keep-a-C |
| [`changelog-unrel-qa`](./changelog-unrel-qa/) | 未发布变更日志与合入提交对齐质检器 / Unreleased Changelog vs Merged PR Drift QA | `cloud_mcp` | `MIT` | 比对已合入 PR/提交记录与 Unreleased 变更日志章节，标记遗漏的用户可见变更与孤立条目，并生成待补全草稿。 |
| [`ci-cache-key-qa`](./ci-cache-key-qa/) | CI 依赖缓存键设计与命中率审计器 / CI Dependency Cache Key & Hit-Rate Audit | `cloud_mcp` | `MIT` | 审计 CI 依赖缓存键配置中的缺失锁文件哈希、易失效 SHA/时间戳键、缺少回退前缀、跨系统冲突及低命中率问题并输出优化建议。 |
| [`ci-shard-balancer`](./ci-shard-balancer/) | 基于历史耗时的 CI 测试分片均衡器 / Historical Test-Timing CI Shard Balancer | `cloud_mcp` | `MIT` | 基于历史测试耗时日志采用 LPT 装箱算法将用例均衡分配到 N 个 CI 运行器，对比轮询基线并估算并行加速比与均衡率。 |
| [`ci-workflow-lint`](./ci-workflow-lint/) | CI 流水线动作锁定与缓存效率审计器 / CI Pipeline YAML Pinning & Cache Auditor | `cloud_mcp` | `MIT` | 审计 CI 流水线 YAML 配置中的未锁定第三方动作、缺少任务超时、过宽权限声明、缓存键规范与并发取消保护。 |
| [`code-churn-decay`](./code-churn-decay/) | 代码存活率返工率与模块稳定性分析器 / Code Survival, Rewrite Rate & Stability | `cloud_mcp` | `MIT` | 基于提交历史元数据计算模块 14/30 天自返工率与代码存活率，识别高频重写热点模块、稳定性趋势并生成 Markdown 报告。 |
| [`code-comment-qa`](./code-comment-qa/) | 陈旧 TODO 标记与注释密度静态审计器 / Stale TODO, FIXME & Comment-Ratio Auditor | `cloud_mcp` | `MIT` | 基于 Python tokenize 扫描源码中的无单号 TODO/FIXME 遗留标记、疑似被注释掉的死代码块，并统计注释与代码密度比 |
| [`code-dep-license`](./code-dep-license/) | 开源依赖 SPDX 协议兼容性矩阵守卫 / SPDX License Compatibility Matrix Guard | `cloud_mcp` | `MIT` | 对照项目目标开源协议（MIT/Apache-2.0/BSD/GPL）评估依赖 SPDX 表达式兼容性，识别强传染协议冲突、未知协议与声明 |
| [`code-hotspot-radar`](./code-hotspot-radar/) | 代码热点雷达 / Code Hotspot Radar | `local_bridge` | `MIT` | 代码变更频率与复杂度热点分析器，结合提交文件变更日志与 Python AST 圈复杂度、函数长度指标，排序重构优先级与风险分值。 |
| [`code-magic-nums`](./code-magic-nums/) | 魔法数字与硬编码常量 AST 审计器 / Magic Numbers & Hardcoded Literal Auditor | `cloud_mcp` | `MIT` | 基于纯 AST 扫描 Python 模块中的魔法数字、重复硬编码常量与可疑超时阈值，自动跳过顶层大写常量、枚举与测试断言并给出命名建议。 |
| [`code-owner-drift`](./code-owner-drift/) | CODEOWNERS 过期团队与失效路径审计器 / CODEOWNERS Stale Team & Deleted-Path QA | `cloud_mcp` | `MIT` | 将 CODEOWNERS 规则与当前仓库文件树及活跃团队花名册交叉审计，识别失效路径、过期或未知团队、被遮蔽规则及无主文件。 |
| [`code-review-rubric`](./code-review-rubric/) | 结构化代码评审量表与反馈生成器 / Structured PR Review Rubric & Score Builder | `cloud_mcp` | `MIT` | 按正确性、测试、可读性、安全性、性能与文档六大加权维度评估 PR，生成分级标签与建设性评审反馈。 |
| [`code-todo-triage`](./code-todo-triage/) | 代码 TODO 技术债分级与排期清单生成器 / Prioritized Tech-Debt & TODO Backlog Gen | `cloud_mcp` | `MIT` | 从源码注释中提取 TODO/FIXME/HACK/XXX/NOTE 条目，结合严重度、工单关联、滞留天数与关键路径评分分级，并导出 Ma |
| [`codeowners-router`](./codeowners-router/) | 代码归属与评审负载均衡器 / CODEOWNERS & Review Load Router | `cloud_mcp` | `MIT` | 按 Git 优先级匹配 CODEOWNERS 规则，结合休假、负载与专长智能分配评审人，并审计无主孤儿路径与评审负载失衡。 |
| [`commit-bisect-guide`](./commit-bisect-guide/) | 回归定位与二分排查导航器 / Regression Triage & Bisect Strategy Guide | `cloud_mcp` | `MIT` | 结合提交 DAG 与堆栈线索排序可疑提交，生成支持跳过不可测提交的二分排查计划，并跟踪交互式 bisect 会话状态。 |
| [`commit-graph-stats`](./commit-graph-stats/) | 仓库贡献度巴士系数与震荡分析器 / Git History Bus-Factor & Churn Analyzer | `cloud_mcp` | `MIT` | 分析提交历史日志中的巴士系数、知识孤岛、高频震荡热点、时间耦合文件对与新成员上手风险评分。 |
| [`commit-lint-rules`](./commit-lint-rules/) | 提交信息规范检查与自动修复器 / Custom Commit Message Policy & Autofixer | `cloud_mcp` | `MIT` | 按自定义策略校验提交信息（类型/作用域白名单、祈使语气、主题长度、正文换行与关联单号），并生成确定性的自动修复建议。 |
| [`dead-code-finder`](./dead-code-finder/) | Python 死代码与冗余导入静态审计器 / Python AST Dead-Symbol & Unused-Import Auditor | `cloud_mcp` | `MIT` | 基于 AST 扫描 Python 模块中的未使用导入、return/raise 后的不可达代码、遮蔽局部变量的赋值以及未引用的私有辅助函 |
| [`diff-api-surface`](./diff-api-surface/) | 模块导出符号与 __all__ 一致性审计器 / Public Export & __all__ Drift AST Auditor | `cloud_mcp` | `MIT` | 通过纯 AST 静态审计 Python 模块的 __all__ 导出列表有效性、重复项与私有符号泄漏，并对比新旧版本的公共导出面差异。 |
| [`diff-impact-mapper`](./diff-impact-mapper/) | 变更符号与受影响测试映射器 / Diff Symbol & Test Impact Mapper | `cloud_mcp` | `MIT` | 将统一 diff 变更行映射到受影响的 Python AST 符号，沿反向导入依赖图传播并筛选最小受影响 pytest 测试集合。 |
| [`diff-noise-filter`](./diff-noise-filter/) | 生成文件与锁文件 Diff 噪音过滤器 / Generated-File & Lockfile Diff Noise Filter | `cloud_mcp` | `MIT` | 在统一 diff 中剥离锁文件、生成产物、快照与纯空白格式噪音，精准量化人工逻辑变更行与真实评审工作量。 |
| [`diff-risk-scorer`](./diff-risk-scorer/) | 变更风险与爆炸半径 PR 评分器 / Change-Risk & Blast-Radius PR Scorer | `cloud_mcp` | `MIT` | 综合关键路径权重、目录散落熵、增删震荡、测试配套缺失与热点重叠，量化 PR 变更风险分（0–100）与爆炸半径等级。 |
| [`diff-secret-audit`](./diff-secret-audit/) | 推送前 Diff 卫生与敏感模式门禁 / Pre-Push Diff Hygiene & Credential Pattern Gate | `cloud_mcp` | `MIT` | 在推送前扫描统一 diff，拦截疑似凭证模式、高熵字符串、大体积文本块、遗留调试打印与合并冲突标记。 |
| [`docstring-cov-qa`](./docstring-cov-qa/) | Python 公共接口文档字符串覆盖审计器 / Python Public API Docstring Coverage Auditor | `cloud_mcp` | `MIT` | 通过 AST 审计 Python 模块、类与函数的文档字符串，核验 Args/Returns 与签名参数一致性，并计算覆盖率与补全模板。 |
| [`env-example-sync`](./env-example-sync/) | 代码配置键与环境变量模板对齐质检器 / Code Config Keys vs Env-Template Sync QA | `cloud_mcp` | `MIT` | 扫描 Python 与 JS/TS 源码中的环境变量读取键，与 env.example 模板对齐比对，检出缺失、冗余或缺少说明的配置项。 |
| [`git-author-stats`](./git-author-stats/) | 仓库贡献者时区协作图与评审配对统计 / Bus-Factor, Timezone & Review-Pair Graph | `cloud_mcp` | `MIT` | 分析提交与评审元数据计算模块巴士因子、贡献者 UTC 时区重叠窗口、评审配对图谱及导师带教/轮换建议。 |
| [`git-bisect-score`](./git-bisect-score/) | 多信号故障提交嫌疑排序与排查助手 / Multi-Signal Failure Commit Suspect Rank | `cloud_mcp` | `MIT` | 融合堆栈命中、失败测试关联、改动体量、缺测试信号与高危模块权重对候选回归提交打分排序，并推荐最优二分排查枢轴提交。 |
| [`git-blame-hotfix`](./git-blame-hotfix/) | 故障堆栈归因与热修复路由引擎 / Incident-to-Commit Ownership & Hotfix Router | `cloud_mcp` | `MIT` | 将线上故障堆栈与 blame 行区间映射到近期提交与作者，排序热修复责任候选人并评估提交回滚安全性。 |
| [`git-branch-clean`](./git-branch-clean/) | 陈旧与已合入分支清理策略审计器 / Stale, Merged & Orphan Branch Cleanup QA | `cloud_mcp` | `MIT` | 基于分支年龄、合入状态、开放 PR 与保护规则审计分支元数据，自动分类安全可删/需保留/受保护分支并生成分阶段清理计划与 Markdow |
| [`git-cherry-track`](./git-cherry-track/) | 发版分支回溯补丁与 Cherry-Pick 追踪器 / Release-Branch Backport & Cherry-Pick QA | `cloud_mcp` | `MIT` | 通过 patch_id 或标题归一化在 main 与 release 发版分支间追踪热修复与回溯补丁，自动识别漏回溯提交与补丁内容分叉。 |
| [`git-commit-graph`](./git-commit-graph/) | 提交拓扑 DAG 与最近公共祖先分析器 / Commit DAG Topology & Merge-Base Lab | `cloud_mcp` | `MIT` | 分析 Git 提交 DAG 拓扑结构，精确查找分支最近公共祖先 merge-base、计算领先/落后分叉数、识别孤立根节点并导出 Mer |
| [`git-commit-scope`](./git-commit-scope/) | 单仓提交 Scope 规范与模块归类审计器 / Monorepo Commit Scope & Module Taxonomy | `cloud_mcp` | `MIT` | 对照单仓活跃子包目录校验约定式提交 Scope，自动给出拼写纠偏建议、标记已废弃 Scope 并统计各模块提交分布与未标注比例。 |
| [`git-commit-split`](./git-commit-split/) | 混合职责 Diff 代码块拆分建议器 / Mixed-Concern Diff Hunk Split Advisor | `cloud_mcp` | `MIT` | 按子系统、文件角色与源码/测试职责聚类统一 diff 代码块，生成原子提交拆分方案与建议 Conventional Commit 标题。 |
| [`git-commit-stats`](./git-commit-stats/) | 仓库提交速率评审轮次与活跃度统计器 / Repo Velocity, Review-Turn & Author Stats | `cloud_mcp` | `MIT` | 分析提交与 PR 时间线 JSON 日志，统计周度交付速率、工作日/时段活跃分布、PR 体量趋势、平均评审轮次与维护者集中度。 |
| [`git-diff-reviewer`](./git-diff-reviewer/) | Git Diff 自动评审器 / Git Diff Reviewer | `local_bridge` | `MIT` | 离线 Unified Git Diff 解析与自动 PR 评审工具，识别风险代码模式、缺失文档字符串/测试、过大代码段、调试输出与 TO |
| [`git-hook-composer`](./git-hook-composer/) | 声明式 Git Hook 流水线编排器 / Declarative Git Hook Pipeline Composer | `cloud_mcp` | `MIT` | 将声明式钩子配置编译为安全的 POSIX Git Hook 脚本与 pre-commit 矩阵配置，提供阶段耗时估算、文件范围过滤与绕过 |
| [`git-hooks-matrix`](./git-hooks-matrix/) | 本地钩子与 CI 门禁一致性矩阵审计器 / Local vs CI Check Parity Matrix Auditor | `cloud_mcp` | `MIT` | 对比声明式本地 pre-commit 钩子与 CI 流水线任务，识别缺失的本地快检、未受保护的 CI 缺口、重复慢检查与门禁一致性漂移。 |
| [`git-mailmap-lint`](./git-mailmap-lint/) | 仓库贡献者名录与 Mailmap 归一审计器 / Contributors, Authors & Mailmap Hygiene QA | `cloud_mcp` | `MIT` | 聚合同仓库贡献者日志中的重复姓名与邮箱别名，生成标准 .mailmap 归一规则并导出 AUTHORS.md 贡献者名录。 |
| [`git-monorepo-own`](./git-monorepo-own/) | 多目录代码归属与响应 SLA 矩阵器 / Directory-Level Ownership & SLA Matrix | `cloud_mcp` | `MIT` | 将 Monorepo 多目录映射到负责团队、评审 SLA 与备用升级人，标记无主孤儿目录、过载团队与缺失备援路径。 |
| [`git-release-cad`](./git-release-cad/) | 发版频率交付前置时间 DORA 指标引擎 / Release Frequency, Lead-Time & DORA KPI | `cloud_mcp` | `MIT` | 基于发版与故障记录计算 DORA 四大核心效能指标（部署频率、p50/p90 交付前置时间、变更失败率、MTTR）并输出精英/高/中/低 |
| [`git-release-note`](./git-release-note/) | PR 元数据自动归类与发版说明生成器 / PR-Metadata to Categorized Release Notes | `cloud_mcp` | `MIT` | 基于 PR 标签或约定式标题前缀自动归类已合入 PR，生成带破坏性变更提醒、亮点徽章与贡献者鸣谢的双语发版说明。 |
| [`git-revert-plan`](./git-revert-plan/) | 多提交安全回滚与依赖次序规划器 / Safe Multi-Commit Revert & Rollback Planner | `cloud_mcp` | `MIT` | 基于提交 DAG 与文件重叠分析规划无冲突的多提交回滚顺序，标记下游依赖提交并生成回滚执行检查清单。 |
| [`git-submodule-qa`](./git-submodule-qa/) | Git 子模块版本锁定与结构审计器 / Git Submodule & Pinning Hygiene Auditor | `cloud_mcp` | `MIT` | 解析 gitmodules 配置，审计子模块提交锁定状态、HTTPS 传输协议合规、分支追踪漂移、重复路径与嵌套深度风险。 |
| [`git-tag-policy-qa`](./git-tag-policy-qa/) | 发版标签命名与 SemVer 规范审计器 / Release Tag, Signing & SemVer Hygiene QA | `cloud_mcp` | `MIT` | 审计 Git 标签历史的 SemVer 命名合规性、版本单调递增性、附注与签名要求、缺失发版说明与异常预发布标签。 |
| [`import-layer-guard`](./import-layer-guard/) | 分层架构导入边界静态守卫 / Clean-Architecture Layer Import Boundary Guard | `cloud_mcp` | `MIT` | 基于 Python AST 强制校验分层架构导入边界规则（如 domain 禁止依赖 infra），输出越界矩阵与 Mermaid 架构 |
| [`license-header-chk`](./license-header-chk/) | 开源协议头与合规声明审计器 / SPDX License Header & Notice Auditor | `cloud_mcp` | `MIT` | 检查并为 Python/JS/TS/Go/Rust/Shell 源码插入 SPDX 协议头，识别混合或不兼容许可证，并生成 THIRD_ |
| [`monorepo-pkg-graph`](./monorepo-pkg-graph/) | Monorepo 子包依赖图与拓扑构建器 / Workspace Package Dependency & Build Orderer | `cloud_mcp` | `MIT` | 基于 Monorepo 工作区清单生成可并行的拓扑构建与测试层级，检测依赖版本偏移并追踪受影响的下游子包。 |
| [`patch-conflict-sim`](./patch-conflict-sim/) | 三路合并与补丁冲突预测分析器 / Three-Way Text & Patch Conflict Analyzer | `cloud_mcp` | `MIT` | 执行纯标准库三路文本行级合并并生成冲突标记，预测多分支统一补丁的 hunk 重叠区间，评估分支集成冲突风险。 |
| [`pr-binary-guard`](./pr-binary-guard/) | PR 二进制大文件与压缩产物拦截门禁 / Diff Binary, Minified & Oversized Gate | `cloud_mcp` | `MIT` | 审查 PR 变更文件清单，自动拦截误提交的二进制文件、sourcemap、压缩混淆包、归档包与超大测试固件，支持白名单豁免规则。 |
| [`pr-bot-summary`](./pr-bot-summary/) | PR 变更文件导览与重点评审路径生成器 / Diff-to-Reviewer File-Tour & Risk Guide | `cloud_mcp` | `MIT` | 解析 Unified Diff 或文件变更清单，按架构阅读顺序（schema -> core -> adapters -> tests  |
| [`pr-changelog-chk`](./pr-changelog-chk/) | PR 规范标题与变更日志条目对齐门禁 / PR Conventional Title vs Changelog Gate | `cloud_mcp` | `MIT` | 校验 PR 约定式标题类型与变更日志标签是否一致，并拦截遗漏 CHANGELOG 条目的用户可见 feat/fix/perf/break |
| [`pr-checklist-gate`](./pr-checklist-gate/) | PR 合入检查清单与门禁引擎 / PR Review Gate & Policy Checklist Engine | `cloud_mcp` | `MIT` | 依据自定义合入策略评估 PR 元数据（变更体量、测试占比、标签、关联单号、审批与 CI 状态），生成可审计的放行或阻塞门禁回执。 |
| [`pr-doc-sync-gate`](./pr-doc-sync-gate/) | 代码接口改动与文档同步更新门禁检查器 / Code-Change to Docs-Update Sync Gate | `cloud_mcp` | `MIT` | 将 PR 变更的源码与接口模块映射至必更新的文档与变更日志目标，拦截修改公共接口却遗漏文档同步的变更并生成检查报告。 |
| [`pr-file-hotspot`](./pr-file-hotspot/) | 高频震荡与缺陷密集文件风险雷达 / High-Churn & High-Bug Risk File Radar | `cloud_mcp` | `MIT` | 综合提交震荡频率、缺陷修复占比、代码行变动与协作人数计算文件风险分，定位高危热点文件以辅助重点评审与重构排期。 |
| [`pr-label-router`](./pr-label-router/) | 变更路径自动打标与分流规则引擎 / Diff-Path to PR Auto-Label & Triage Router | `cloud_mcp` | `MIT` | 按声明式规则评估变更文件路径与差异行数，自动输出命中标签、体量分级、建议评审人并诊断重叠或冲突规则。 |
| [`pr-review-assign`](./pr-review-assign/) | 负载与专长感知 PR 评审自动指派器 / Workload & Expertise Reviewer Assigner | `cloud_mcp` | `MIT` | 综合模块专长匹配度、当前待审队列负载、休假状态与容量上限自动指派 PR 评审人，并支持跨组见习评审配对与决策依据输出。 |
| [`pr-reviewer-fair`](./pr-reviewer-fair/) | 代码评审负载公平性与核心瓶颈审计器 / Code Review Load Equity & Bus-Factor QA | `cloud_mcp` | `MIT` | 分析 PR 评审历史计算负载基尼系数、响应耗时分布、秒批橡皮章比例与核心瓶颈集中度，并输出评审轮值均衡建议。 |
| [`pr-size-metrics`](./pr-size-metrics/) | PR 可评审度认知负荷与代码震荡评分 / PR Reviewability, Cognitive Load & Churn | `cloud_mcp` | `MIT` | 综合 hunk 分散度、嵌套深度增量、文件数与震荡比率计算 PR 可评审度分（0–100）及预计评审耗时，并给出拆分建议。 |
| [`pr-size-splitter`](./pr-size-splitter/) | 超大 PR 拆分与堆叠评审规划器 / Oversized PR Slicer & Stack Planner | `cloud_mcp` | `MIT` | 解析统一 diff 补丁，评估评审体积与风险热点，按目录与依赖关系聚类文件，并规划有序可评审的堆叠 PR 拆分方案。 |
| [`pr-stale-triage`](./pr-stale-triage/) | 积压 PR 老化冲突与催审分流看板 / Open PR Aging, Conflict & Stale Triage | `cloud_mcp` | `MIT` | 综合评估开放 PR 的老化天数、评审停滞、合并冲突、CI 状态与优先级标签，自动分流催审、变基或关闭建议并生成 Markdown 治理看 |
| [`pr-summary-writer`](./pr-summary-writer/) | PR 摘要生成器 / PR Summary Writer | `cloud_mcp` | `MIT` | Diff 到 PR 描述自动合成工具，汇总变更模块与符号、评估风险等级和影响半径，并生成评审检查清单与测试计划 Markdown。 |
| [`pr-template-lint`](./pr-template-lint/) | PR 描述规范与验证证据审计器 / Pull Request Description & Evidence Linter | `cloud_mcp` | `MIT` | 检查 PR 描述中的改动摘要、关联单号、测试证据、风险与回滚说明、检查清单勾选情况及破坏性变更声明。 |
| [`pr-test-ratio-qa`](./pr-test-ratio-qa/) | 代码改动与测试改动配比门禁评估器 / Diff Src-vs-Test Ratio & Gate Evaluator | `cloud_mcp` | `MIT` | 分析 PR Diff 或文件变更统计，按模块计算业务代码与测试代码改动配比，自动豁免配置文档文件并执行测试伴随门禁校验。 |
| [`precommit-gatekeeper`](./precommit-gatekeeper/) | 预提交门禁检查器 / Pre-commit Gatekeeper | `local_bridge` | `MIT` | 离线暂存区 Diff 与文件预提交门禁工具，拦截超大文件、模拟密钥模式、合并冲突标记、行尾空白与二进制扩展名，并输出 pass/bloc |
| [`py-api-changelog`](./py-api-changelog/) | Python AST 公共接口变更日志生成器 / Python AST Public-API Release Notes Gen | `cloud_mcp` | `MIT` | 通过 AST 对比前后两版 Python 包快照，自动生成分为 Added/Changed/Deprecated/Removed 的公共 |
| [`py-async-antipat`](./py-async-antipat/) | Python 异步阻塞与反模式静态审计器 / Python Asyncio Blocking & Anti-Pattern Lens | `cloud_mcp` | `MIT` | 基于 AST 审计 Python 异步代码，检测 async def 内阻塞睡眠与同步 I/O、遗漏 await 的协程调用、未保存引用 |
| [`py-class-mro-qa`](./py-class-mro-qa/) | Python 类继承 C3 MRO 与重写静态审计器 / Python Class MRO & Override AST Auditor | `cloud_mcp` | `MIT` | 基于纯 AST 分析 Python 类继承图并计算 C3 线性化 MRO，检测基类顺序冲突、菱形继承、遗漏 super() 调用与重写签 |
| [`py-complexity-diff`](./py-complexity-diff/) | PR 复杂度增量与技术债回归门禁 / PR Complexity-Delta & Debt Regression QA | `cloud_mcp` | `MIT` | 对比新旧 Python 模块 AST，精确检测函数圈复杂度、嵌套深度、参数数量与行数回归，并支持 PR 复杂度增量门禁与 Markdow |
| [`py-complexity-lens`](./py-complexity-lens/) | Python 复杂度与坏味道静态评审器 / Python AST Complexity & Smell Reviewer | `cloud_mcp` | `MIT` | 基于 Python AST 静态分析圈复杂度、认知复杂度、Halstead 可维护性指数，并检测深层嵌套、过多参数、重复分支等代码坏味道 |
| [`py-dataclass-lint`](./py-dataclass-lint/) | Python Dataclass 可变字段与槽位 AST 审计器 / Python Dataclass & Mutable-Field AST QA | `cloud_mcp` | `MIT` | 基于纯 AST 审计 Python @dataclass 定义中的可变默认值、frozen/eq 哈希陷阱、缺失 slots=True、 |
| [`py-doc-examples`](./py-doc-examples/) | Python 文档示例语法与一致性静态审计器 / Python Docstring Doctest & Example Linter | `cloud_mcp` | `MIT` | 从 Python 文档字符串中提取 >>> doctest 与代码块示例，基于纯 AST 静态解析检查语法错误及引用符号一致性（零代码执 |
| [`py-exception-qa`](./py-exception-qa/) | Python 异常处理层级与吞异常 AST 审计器 / Python Exception Hierarchy & Catch AST QA | `cloud_mcp` | `MIT` | 基于纯 AST 审计 Python 自定义异常命名规范、裸 except/宽泛捕获、静默吞异常、缺失 raise from 上下文链与未 |
| [`py-func-sig-lint`](./py-func-sig-lint/) | Python 函数签名参数过多与仅关键字审计器 / Python Signature, Keyword-Only & Args QA | `cloud_mcp` | `MIT` | 基于纯 AST 审计 Python 函数与方法签名中的参数过多、连续布尔标志位、可变默认参数、缺少返回类型及仅关键字参数规范。 |
| [`py-import-sorter`](./py-import-sorter/) | Python 导入分组排序与规范静态校验器 / PEP 8 & isort Import Grouping Validator | `cloud_mcp` | `MIT` | 通过 AST 检查 Python 导入语句是否符合 future、标准库、第三方与本地分组顺序及字母排序，识别重复导入并生成规范导入块。 |
| [`py-lint-cognitive`](./py-lint-cognitive/) | Python 类内聚度与函数耦合度静态分析器 / Python Function Cohesion & Coupling Lens | `cloud_mcp` | `MIT` | 基于纯 AST 计算 Python 类的 LCOM 内聚度、函数的传入/传出耦合度、上帝类风险提示，并基于连通分量给出拆分重构建议。 |
| [`py-match-audit`](./py-match-audit/) | Python 分支冗余与模式匹配静态审计器 / Python Structural Pattern & Branch QA | `cloud_mcp` | `MIT` | 基于纯 AST 审计 Python if/elif 链与 match/case 模式匹配中的重复条件、不可达/被遮蔽分支、缺失 else |
| [`py-sec-ast-lint`](./py-sec-ast-lint/) | Python 安全编码静态 AST 审计器 / Python AST Safe-Coding Hygiene Linter | `cloud_mcp` | `MIT` | 基于 Python AST 检测裸 except、可变默认参数、遮蔽内置名、星号通配导入、生产 assert 与弱哈希算法调用。 |
| [`py-test-smell-qa`](./py-test-smell-qa/) | Pytest 测试坏味道与弱断言 AST 审计器 / Pytest Suite Smell & Assertion AST Audit | `cloud_mcp` | `MIT` | 基于纯 AST 静态审计 pytest 测试源码中的无断言空测、弱断言 assert True、宽泛异常捕获、硬编码 sleep、重名测 |
| [`py-typing-auditor`](./py-typing-auditor/) | Python 类型注解覆盖率与严格度审计器 / Python Type-Annotation Coverage AST Auditor | `cloud_mcp` | `MIT` | 通过 AST 审计 Python 源码的参数与返回值类型注解覆盖率、Any 过度使用、缺少 future annotations 导入与 |
| [`py-unused-deps`](./py-unused-deps/) | Python 源码导入与依赖清单对齐审计器 / Python Imports vs Requirements Drift QA | `cloud_mcp` | `MIT` | 通过 AST 提取 Python 模块的第三方导入，与 requirements.txt 或 pyproject.toml 比对，识别缺 |
| [`release-art-check`](./release-art-check/) | 发版产物校验和清单与元数据完整性门禁 / Release Checksum, Manifest & SBOM Gate | `cloud_mcp` | `MIT` | 校验发版产物清单中的 SHA-256 格式、版本一致性、SPDX 许可证标识、重名文件与目标平台覆盖完整性，并输出 Markdown 放 |
| [`release-cut-audit`](./release-cut-audit/) | 发版前版本号同步与就绪审计器 / Pre-Release Readiness & Version Sync Auditor | `cloud_mcp` | `MIT` | 校验 pyproject.toml、package.json、superai-plugin.json、变更日志与 README 间的版本 |
| [`repo-health-score`](./repo-health-score/) | 开源仓库工程卫生与治理成熟度评分器 / Open-Source Repo Hygiene & Governance QA | `cloud_mcp` | `MIT` | 围绕开源许可、文档、安全政策、CI、测试与发版规范对仓库清单加权评分，输出 A-F 等级、缺失项优先级与整改路线图 Markdown 报 |
| [`repo-size-budget`](./repo-size-budget/) | 仓库大文件膨胀与 LFS 策略审计器 / Repo Bloat, Large-Blob & LFS Policy Audit | `cloud_mcp` | `MIT` | 基于仓库文件体积清单校验体积预算，识别超大二进制文件与误提交构建产物，并生成 Git LFS 与 .gitignore 治理规则建议。 |
| [`review-sla-metric`](./review-sla-metric/) | 代码评审周期与瓶颈 SLA 看板 / PR Cycle-Time, Bottleneck & Review SLA Board | `cloud_mcp` | `MIT` | 计算 PR 首次评审耗时、评审轮次、p50/p90 合入延迟、SLA 违约率、评审负载基尼系数与环节瓶颈拆解。 |
| [`schema-mig-diff`](./schema-mig-diff/) | JSON Schema 与接口契约破坏性变更门禁 / JSON-Schema & OpenAPI Breaking-Change Gate | `cloud_mcp` | `MIT` | 深度对比前后两版 JSON Schema 契约，检测删除字段、类型收紧、新增必填项、移除枚举值与边界收缩，并给出兼容性门禁结论。 |
| [`semver-bump-plan`](./semver-bump-plan/) | 多子包联动版本升级与发布顺序规划器 / Workspace Multi-Package Linked Bump Plan | `cloud_mcp` | `MIT` | 在单仓多子包依赖图上按固定或独立模式联动传播 SemVer 版本升级，检测循环依赖并生成拓扑分波发布顺序与计划报告。 |
| [`semver-compat-chk`](./semver-compat-chk/) | 依赖版本范围与锁文件漂移审计器 / Dependency Constraint & Lockfile Drift Auditor | `cloud_mcp` | `MIT` | 解析 SemVer 与 PEP 440 依赖版本范围，检测冲突约束、无上限/未锁定依赖、预发布版本泄漏与清单和锁文件间的版本漂移。 |
| [`semver-dep-tree`](./semver-dep-tree/) | 传递依赖树解析与菱形冲突检测器 / Transitive Dependency Tree & Diamond QA | `cloud_mcp` | `MIT` | 解析声明式传递依赖图，检测菱形版本冲突、循环依赖与最大深度，并推荐兼容的升级收敛路径。 |
| [`semver-release-mgr`](./semver-release-mgr/) | 语义化发版与里程碑规划器 / Conventional Commit & Release Planner | `cloud_mcp` | `MIT` | 解析 Conventional Commits 提交规范，计算含预发布的语义化版本号升级，提取破坏性变更并生成发版说明与准入检查清单。 |
| [`sql-migration-lint`](./sql-migration-lint/) | 数据库迁移脚本锁表风险静态审计器 / Database Migration Safety & Lock-Risk Linter | `cloud_mcp` | `MIT` | 静态审计 SQL DDL 迁移脚本，识别破坏性删除、无默认值非空加列、阻塞建索引、字段变更与缺失回滚脚本风险。 |
| [`superai-git-worktree`](./superai-git-worktree/) | SuperAI 代码变更工作树隔离管理器 / SuperAI Git Worktree | `local_bridge` | `MIT` | 净室 Git 工作树隔离管理器，支持安全创建并行特性分支工作树、汇总变更状态及清理回收集群目录。 |
| [`test-cov-gap-map`](./test-cov-gap-map/) | 变更函数与单测覆盖缺口映射器 / Changed-Function to Unit-Test Gap Mapper | `cloud_mcp` | `MIT` | 基于 AST 将 Python 源码函数与类映射到单元测试引用，标记未覆盖的变更符号，并输出按风险加权的补测优先级清单。 |
| [`test-flaky-triage`](./test-flaky-triage/) | CI JUnit 脆弱测试波动归因分析器 / CI JUnit XML Flaky-Test Pattern Triager | `cloud_mcp` | `MIT` | 解析多轮 CI JUnit XML 或 JSON 测试报告，计算测试波动翻转率、失败聚类、隔离候选名单与整体稳定性趋势。 |
| [`test-pyramid-audit`](./test-pyramid-audit/) | 单元测试金字塔比例与耗时审计器 / Unit/Integration/E2E Test Pyramid Auditor | `cloud_mcp` | `MIT` | 将测试套件自动划分为单元、集成与端到端层级，评估测试金字塔比例健康度，标记慢单元测试并规划均衡的 CI 分片方案。 |
