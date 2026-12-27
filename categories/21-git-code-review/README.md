# 21. Git 与代码评审 / Git & Code Review

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/21-git-code-review/`).

- **Official Category ID**: `git-code-review`
- **Live Plugins in This Batch**: `30` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (30)

| Plugin | Name | Mode | License | Summary |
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
