# 20. AGI 架构探索 / AGI Architecture Exploration

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/20-agi-architecture/`).

- **Official Category ID / 官方分类 ID**: `agi-architecture`
- **Live Plugins / 收录插件数**: `93` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (93)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
| :--- | :--- | :--- | :--- | :--- |
| [`agent-budget-sched`](./agent-budget-sched/) | 多智能体预算与时延调度器 / Multi-Agent Token & Time Budget Scheduler | `cloud_mcp` | `MIT` | 基于 DAG 关键路径的多智能体预算调度器，支持 Token 与时延预算分配、优先级抢占并发模拟以及早停检查点与降级方案规划。 |
| [`agent-cost-guard`](./agent-cost-guard/) | 单会话 Token 与费用预算实时台账器 / Per-Session Token & Dollar Budget Ledger | `cloud_mcp` | `MIT` | 实时记录单会话输入、输出与缓存命中 Token 消耗，按模型单价核算费用并执行预警与硬熔断门控。 |
| [`agent-cost-trace`](./agent-cost-trace/) | 多智能体调用树耗时与 Token 剖析器 / Hierarchical Agent Span Cost & Token Profiler | `cloud_mcp` | `MIT` | 分析多智能体嵌套执行 Span 调用树，计算含/不含子节点的耗时、Token 与成本汇总、智能体/工具分布以及关键路径瓶颈。 |
| [`agent-graph-router`](./agent-graph-router/) | 有状态多智能体图编排编译器 / Stateful Multi-Agent Graph Compiler | `cloud_mcp` | `MIT` | 校验有状态多智能体工作流图的环路、死端、孤立节点与条件边，支持确定性断点续跑仿真与 Mermaid 流程图渲染。 |
| [`agent-guard-trace`](./agent-guard-trace/) | 智能体策略拦截与人工审批审计日志器 / Policy Audit Trail & Approval Log Engine | `cloud_mcp` | `MIT` | 构建并校验基于 SHA-256 哈希链的智能体策略审计日志，核验高危操作人工审批回执并生成合规率摘要。 |
| [`agent-memory-dedup`](./agent-memory-dedup/) | 情景记忆去重合并与冲突消解引擎 / Episodic Memory Semantic Dedup & Merge Engine | `cloud_mcp` | `MIT` | 使用 SimHash 与 Jaccard 相似度聚类近重复情景记忆，基于时效性与置信度消解内容冲突，并输出保留完整溯源 ID 的合并记录 |
| [`agent-memory-ttl`](./agent-memory-ttl/) | 分层工作短期长期记忆生命周期规划器 / Tiered Working/Short/Long Memory Planner | `cloud_mcp` | `MIT` | 在工作记忆、情景记忆与语义记忆分层之间规划晋升、降级、TTL 过期与 Token 预算淘汰策略。 |
| [`agent-perm-matrix`](./agent-perm-matrix/) | 多智能体角色权限与工具矩阵审计器 / Multi-Agent RBAC & Tool Permission Matrix | `cloud_mcp` | `MIT` | 校验多智能体 RBAC 角色到工具的权限矩阵，检测角色继承环路、最小权限违背、高危能力组合以及缺失的人工审批门禁。 |
| [`agent-prompt-diff`](./agent-prompt-diff/) | 系统提示词分节策略差异与回归审计器 / Multi-Section System Prompt Policy Differ | `cloud_mcp` | `MIT` | 将结构化 Markdown 系统提示词按章节解析，对比新增/删除策略规则、安全约束缺失、语气变化与 Token 增量。 |
| [`agent-replay-audit`](./agent-replay-audit/) | 智能体轨迹回放与死循环审计器 / Agent Trajectory Trace & Loop Auditor | `cloud_mcp` | `MIT` | 审计多步智能体 JSONL 运行轨迹，检测工具调用死循环、冗余重试、时延瓶颈、错误级联与浪费 Token，并生成回放时间线摘要。 |
| [`agent-retry-policy`](./agent-retry-policy/) | 智能体工具失败分类与重试策略规划器 / Agent Tool Failure Taxonomy & Retry Planner | `cloud_mcp` | `MIT` | 对智能体工具错误进行分类（限流、超时、Schema 错误、鉴权与瞬态故障），匹配确定性重试/降级/熔断策略并仿真退避耗时预算。 |
| [`agent-state-diff`](./agent-state-diff/) | 智能体检查点状态差异与回溯器 / Agent Checkpoint State Diff & Time-Travel Lab | `cloud_mcp` | `MIT` | 对比多步智能体检查点状态快照，检测嵌套键与记忆漂移、校验状态不变量，并精确定位两条运行轨迹首次发生分叉的步骤。 |
| [`agent-state-guard`](./agent-state-guard/) | 有限状态机智能体流转守卫与合法性校验 / Finite-State-Machine Agent Workflow Guard | `cloud_mcp` | `MIT` | 校验智能体有限状态机工作流中的不可达状态、死胡同陷阱与冲突转移，并基于守卫条件模拟事件流转轨迹。 |
| [`agent-tool-audit`](./agent-tool-audit/) | MCP 工具描述歧义与参数清晰度审计器 / MCP Tool Description Ambiguity Linter | `cloud_mcp` | `MIT` | 审计 MCP 工具 Schema 中的模糊描述、缺失类型/枚举/说明约束、工具命名/动词重叠以及过深嵌套风险。 |
| [`agent-tool-budget`](./agent-tool-budget/) | 智能体单工具频次与花费上限守卫 / Per-Tool Call Quota & Cost Ceiling Guard | `cloud_mcp` | `MIT` | 对照单工具调用次数、花费上限与深度配额审计智能体执行轨迹，识别失控调用并预测剩余步骤预算。 |
| [`agent-tool-graph`](./agent-tool-graph/) | 工具输入输出数据流类型衔接匹配器 / Tool Input/Output Dataflow Type Matcher | `cloud_mcp` | `MIT` | 匹配 MCP 工具的输出与下游输入 JSON Schema 兼容性，自动发现合法的多工具数据流链、识别适配转换缺口并渲染 Mermaid |
| [`agent-tool-mock`](./agent-tool-mock/) | 确定性离线 MCP 工具仿真桩引擎 / Deterministic Offline MCP Tool Mock Server | `cloud_mcp` | `MIT` | 将声明式工具夹具（参数匹配规则、时延/故障注入与有状态计数器）编排为可复现的离线 MCP 仿真桩与回放轨迹。 |
| [`agent-tool-planner`](./agent-tool-planner/) | 智能体工具规划器 / Agent Tool Planner | `cloud_mcp` | `MIT` | 智能体工具调用规划与预检验证器，将目标匹配到工具 Schema、校验必填参数与类型、估算成本与风险等级、生成回滚方案并输出 ReAct  |
| [`agent-tool-rank`](./agent-tool-rank/) | 动态工具子集召回与上下文瘦身器 / Dynamic Tool-Subset Shortlist Selector | `cloud_mcp` | `MIT` | 基于纯标准库 BM25 与意图标签匹配为查询动态筛选 Top-K 相关 MCP 工具子集，大幅降低工具 Schema 上下文开销。 |
| [`agent-tool-trace`](./agent-tool-trace/) | 工具调用树耗时重试与失败链路剖析器 / Tool-Call Latency, Retry & Error Tree | `cloud_mcp` | `MIT` | 解析嵌套智能体工具调用树，统计单工具错误率、p50/p95 延迟、重试放大系数并定位关键路径耗时瓶颈。 |
| [`consensus-vote-eng`](./consensus-vote-eng/) | 多模型集成投票与置信度校准引擎 / Multi-Model Ensemble Voting & Calibration | `cloud_mcp` | `MIT` | 聚合多模型输出支持加权多数票、Borda 计票、Condorcet 胜出与自一致性聚类，并提供期望校准误差（ECE）与 Brier 分数 |
| [`context-cite-pack`](./context-cite-pack/) | 检索片段溯源编号与引用上下文装包器 / Chunk Provenance ID & Citation Packer | `cloud_mcp` | `MIT` | 为检索片段分配稳定短引用编号、去重重叠文本跨度、清理导航/版权样板行，并在 Token 上限内打包紧凑的证据引用上下文。 |
| [`context-window-pack`](./context-window-pack/) | 优先级加权上下文窗口装包器 / Priority-Weighted Context Window Packer | `cloud_mcp` | `MIT` | 在严格 Token 预算下通过优先级加权背包策略装填系统指令、置顶事实、检索片段与对话历史，并生成完整的保留/裁剪与截断回执。 |
| [`cot-step-pruner`](./cot-step-pruner/) | 推理链冗余步骤剪枝与精简分析器 / Reasoning Trace Redundancy & Step Pruner | `cloud_mcp` | `MIT` | 识别思维链推理轨迹中的重复前提、循环自检与填充步骤，计算可压缩率并提取保留核心结论的最小忠实推理骨架。 |
| [`cot-trace-verifier`](./cot-trace-verifier/) | 思维链推理审计器 / CoT Trace Verifier | `cloud_mcp` | `MIT` | 结构化思维链推理审计工具，检查步骤编号、前提-结论引用链、矛盾与无依据断言启发式检测，并基于安全 AST 算术解析核验数值等式一致性。 |
| [`dag-parallel-plan`](./dag-parallel-plan/) | 并行工具调用波次与依赖调度器 / Parallel Tool-Call Wave & Dependency Planner | `cloud_mcp` | `MIT` | 在尊重显式依赖与读写资源锁的前提下，将智能体工具调用图划分为最大并行度执行波次，并计算加速比、关键路径与冲突明细。 |
| [`eval-bench-harness`](./eval-bench-harness/) | 智能体评测基准与量表引擎 / LLM Agent Benchmark & Rubric Harness | `cloud_mcp` | `MIT` | 离线智能体评测引擎，支持量表/正则/JSON Schema 打分、无偏 pass@k 估计、Elo 与 Bradley-Terry 两两 |
| [`eval-bootstrap-ci`](./eval-bootstrap-ci/) | 成对自助法与置换检验评测显著性实验室 / Paired Bootstrap & Permutation Eval Lab | `cloud_mcp` | `MIT` | 在两组模型成对评测分数向量上执行确定性自助法置信区间、符号置换显著性检验、Cohen's d 效应量与胜平负统计。 |
| [`eval-ci-gatekeeper`](./eval-ci-gatekeeper/) | 大模型评测回归拦截与发版门禁 / LLM Eval Regression & Release Gatekeeper | `cloud_mcp` | `MIT` | 按指标与数据切片对比基线与候选大模型评测结果，依据容忍阈值拦截回归退化并生成 CI Markdown/JSON 发版门禁报告。 |
| [`eval-conf-matrix`](./eval-conf-matrix/) | 多分类混淆矩阵宏微 F1 与校准分析器 / Multi-Class Classification & Calibration QA | `cloud_mcp` | `MIT` | 计算多分类混淆矩阵、宏/微/加权 F1、MCC 相关系数、Brier 分数与 ECE 概率校准度，以及二分类阈值扫描曲线。 |
| [`eval-error-bucket`](./eval-error-bucket/) | 评测失败样本归类与错误模式聚类分析器 / Failure-Mode Taxonomy & Error Cluster Lab | `cloud_mcp` | `MIT` | 将评测失败样本归类到错误模式分类体系，通过 n-gram Jaccard 聚类未分类错误并输出帕累托根因修复优先级。 |
| [`eval-golden-diff`](./eval-golden-diff/) | 评测金标准集版本变更与基线漂移审计器 / Golden Reference Version Diff & Drift QA | `cloud_mcp` | `MIT` | 对比新旧两版评测金标准集，追踪样本增删、改标与题面编辑、类别分布漂移并计算跨版本成绩可比性评分。 |
| [`eval-human-kappa`](./eval-human-kappa/) | 多标注员一致性与金标准集质量审计器 / Multi-Annotator Agreement & Golden-Set QA | `cloud_mcp` | `MIT` | 计算多标注员成对 Cohen Kappa、Fleiss Kappa、一致率、混淆矩阵与分歧样本分流清单，保障金标准集质量。 |
| [`eval-metric-agg`](./eval-metric-agg/) | 多基准加权榜单与归一化聚合引擎 / Multi-Benchmark Weighted Leaderboard Eng | `cloud_mcp` | `MIT` | 通过 Min-Max、Z-Score 或排名归一化聚合准确率、F1、pass@1、Elo 与延迟等异构评测基准，生成加权榜单与自助法置信 |
| [`eval-pairwise-elo`](./eval-pairwise-elo/) | 模型两两对战 Elo 与 Bradley-Terry 排位器 / Pairwise Arena Elo & Bradley-Terry Lab | `cloud_mcp` | `MIT` | 基于两两对战日志运行在线 Elo、迭代 Bradley-Terry 极大似然拟合、自助法置信区间与爆冷对局检测。 |
| [`eval-rubric-calib`](./eval-rubric-calib/) | 大模型裁判量表与偏置校准分析器 / LLM-as-a-Judge Rubric & Bias Calibrator | `cloud_mcp` | `MIT` | 量化大模型裁判（LLM-as-a-Judge）的位置偏置（A/B 交换一致性）、长度偏置相关性、分数漂移以及与人类金标准的一致性与校准误 |
| [`eval-rubric-diff`](./eval-rubric-diff/) | 评测评分量表版本差异与权重对齐审计器 / Eval Rubric Version Diff & Weight Parity | `cloud_mcp` | `MIT` | 对比两版大模型评分量表，追踪维度增删、权重漂移与归一化偏差、分值量纲变化、锚点描述修改及总分换算影响。 |
| [`eval-slice-report`](./eval-slice-report/) | 分层子集评测与长尾短板剖析器 / Subgroup & Stratified Eval Breakdown Lab | `cloud_mcp` | `MIT` | 按类别、语言、难度或长度对离线评测结果分层切片，计算 Wilson 置信区间、最差子集短板与辛普森悖论反转预警。 |
| [`fewshot-selector`](./fewshot-selector/) | 多样化少样本示例筛选与去重器 / Diverse Few-Shot Example Selector & Pruner | `cloud_mcp` | `MIT` | 基于纯标准库 TF-IDF 最大边际相关性（MMR）与类别平衡约束，在严格 Token 预算内筛选相关且多样化的少样本示例并去除近重复条 |
| [`guardrail-rule-sim`](./guardrail-rule-sim/) | 输入输出护栏策略规则与延迟模拟器 / Input/Output Policy Rule & Latency Simulator | `cloud_mcp` | `MIT` | 模拟评估声明式防御性允许/拒绝/脱敏/升级护栏规则流水线，支持短路顺序执行、规则冲突与遮蔽检测以及 P95 延迟预算核算。 |
| [`halluc-cite-check`](./halluc-cite-check/) | RAG 引用溯源与幻觉核验器 / RAG Citation Grounding & Attribution Auditor | `cloud_mcp` | `MIT` | 通过词法与数值重叠核验回答中的行内 [1] 与 [doc-id] 引用，标记缺少支撑的断言、悬空引用 ID、未引用段落与归因偏移。 |
| [`json-repair-guard`](./json-repair-guard/) | 大模型残缺 JSON 修复与契约校验器 / Malformed LLM JSON Repair & Validator | `cloud_mcp` | `MIT` | 确定性修复大模型输出中的残缺 JSON（代码块围栏、冗余前缀、尾随逗号、单引号、未加引号键名与截断括号），并提供 Schema 类型强转 |
| [`mcp-contract-diff`](./mcp-contract-diff/) | MCP 工具契约差异与兼容性审计器 / MCP Tool Contract Diff & Compatibility QA | `cloud_mcp` | `MIT` | 对比两版 MCP 工具目录快照，检测工具删除、入参 Schema 破坏性变更、边界收紧与 SemVer 兼容性判定。 |
| [`mcp-replay-assert`](./mcp-replay-assert/) | MCP 工具调用轨迹契约回放断言器 / MCP Tool Call Transcript & Contract Assert | `cloud_mcp` | `MIT` | 对照工具 JSON Schema 校验多步 MCP 调用轨迹，并执行顺序、错误码与返回字段的确定性回放断言。 |
| [`mcp-schema-fuzzer`](./mcp-schema-fuzzer/) | MCP 工具 Schema 契约与边界测试生成器 / MCP Tool Schema Contract & Edge-Case Tester | `cloud_mcp` | `MIT` | 校验 MCP 工具 inputSchema 契约质量，确定性生成边界与异常测试用例，识别模糊描述并评估工具定义带来的上下文 Token  |
| [`memory-decay-sim`](./memory-decay-sim/) | 认知记忆衰减与巩固引擎 / Cognitive Memory Consolidation & Decay Engine | `cloud_mcp` | `MIT` | 实现艾宾浩斯遗忘曲线与 SM-2 间隔重复调度、BM25/TF-IDF 混合检索评分、情景到语义记忆巩固以及上下文 Token 预算裁剪 |
| [`multi-agent-debate`](./multi-agent-debate/) | 多智能体辩论裁决 / Multi-Agent Debate | `cloud_mcp` | `MIT` | 结构化多智能体辩论与裁决框架，编排正方、反方与评审多轮交锋，构建论点关系图谱，执行加权量规评分并生成裁决结论。 |
| [`multi-agent-sla`](./multi-agent-sla/) | 蜂群并发扇出与轮次预算模拟器 / Swarm Concurrency, Fan-Out & Turn Budgeter | `cloud_mcp` | `MIT` | 模拟协调者加多工作节点蜂群的执行波次、并发队列瓶颈、校验返工循环以及总耗时与 Token 预算是否满足 SLA 上限。 |
| [`multi-turn-drift`](./multi-turn-drift/) | 多轮对话人设与约束遵循漂移审计器 / Multi-Turn Persona & Constraint Drift QA | `cloud_mcp` | `MIT` | 对照系统约束（语言、格式、语气、禁用词与长度）审计多轮对话记录，逐轮计算遵循率并定位约束漂移起始轮次。 |
| [`prompt-ab-power`](./prompt-ab-power/) | 大模型评测样本量与统计功效计算器 / Eval Sample-Size & Statistical Power Lab | `cloud_mcp` | `MIT` | 计算大模型 A/B 评测所需样本量、最小可检测效应（MDE）、实际统计功效以及成对显著性检验与置信区间。 |
| [`prompt-ab-router`](./prompt-ab-router/) | 提示词确定性分流与多臂老虎机路由器 / Deterministic Traffic Split & Bandit Router | `cloud_mcp` | `MIT` | 使用确定性一致性哈希分桶对多变体提示词执行灰度分流，并离线仿真 UCB1 与 Thompson Sampling 多臂老虎机动态流量分配 |
| [`prompt-cache-split`](./prompt-cache-split/) | 提示词静态前缀与动态后缀缓存拆分器 / Prompt Prefix/Suffix Cache Layout Optimizer | `cloud_mcp` | `MIT` | 识别并拆分提示词模板与调用中的静态不变前缀和动态易变后缀，重排提示词结构以最大化前缀缓存命中率并估算省费收益。 |
| [`prompt-cite-lint`](./prompt-cite-lint/) | 提示词引用格式与拒答策略审计器 / Prompt Citation & Abstention Policy Linter | `cloud_mcp` | `MIT` | 审计 RAG 提示词中的引用格式规范、强制溯源要求、不确定拒答兜底条款以及与防幻觉规则冲突的指令。 |
| [`prompt-compress-qa`](./prompt-compress-qa/) | 提示词压缩保真度与信息损失质检器 / Prompt Compression Fidelity & Info-Loss QA | `cloud_mcp` | `MIT` | 对比原始与压缩后的提示词，核验约束词、数值、否定词、模板变量、JSON 键名与格式规则是否完整保留，并输出压缩率与保真度评分。 |
| [`prompt-diff-abtest`](./prompt-diff-abtest/) | 提示词版本差异与 A/B 统计分析器 / Prompt Variant A/B Diff & Stat Analyzer | `cloud_mcp` | `MIT` | 对提示词模板变体执行结构化差异分析（变量、段落与 Token 变化），并基于离线评测结果运行配对 Bootstrap、McNemar 与 |
| [`prompt-eval-scorer`](./prompt-eval-scorer/) | 提示词离线评测打分器 / Prompt Eval Scorer | `cloud_mcp` | `MIT` | 离线提示词与输出评测工具，内置精确匹配、正则、JSON Schema、关键词、量规、长度与敏感词打分器，支持 A/B 提示词矩阵对比及  |
| [`prompt-fewshot-qa`](./prompt-fewshot-qa/) | 少样本示例格式一致性与类别偏置审计器 / Few-Shot Format Consistency & Bias QA | `cloud_mcp` | `MIT` | 检查少样本提示词示例中的标签分布偏斜、结尾近因偏置、输出格式漂移、重复示例与 Token 长度失衡。 |
| [`prompt-guard-set`](./prompt-guard-set/) | 防御性提示词安全边界评测集构建器 / Defensive Red-Team Prompt Test-Suite Spec | `cloud_mcp` | `MIT` | 构建并审计结构化的防御性提示词安全边界评测集（覆盖拒绝、边界包装、证据对齐与格式完整性断言），用于自动化 CI 验收。 |
| [`prompt-inject-lint`](./prompt-inject-lint/) | 提示词注入风险与边界卫生审计器 / Prompt Injection & Boundary Hygiene Linter | `cloud_mcp` | `MIT` | 防御性提示词模板审计工具，检查分隔符隔离、不可信数据包装、指令覆盖风险模式、输出契约护栏，并提供具体加固建议与安全改写模板。 |
| [`prompt-json-diff`](./prompt-json-diff/) | 大模型结构化输出 Schema 演进兼容审计器 / Structured Output Schema Evolution QA | `cloud_mcp` | `MIT` | 对比新旧两版结构化输出 JSON Schema，识别破坏性与非破坏性变更、提示词复杂度增量、SemVer 升级建议及消费方迁移清单。 |
| [`prompt-json-schema`](./prompt-json-schema/) | 提示词输出指令与 JSON Schema 对齐器 / Prompt-to-JSON-Schema Output Contract QA | `cloud_mcp` | `MIT` | 校验提示词自然语言输出指令与附带的 JSON Schema 在字段名、必填项、枚举值与类型约束上是否一一对齐。 |
| [`prompt-lang-check`](./prompt-lang-check/) | 多语言提示词指令对齐与语义漂移检查器 / Multilingual Prompt Parity & Alignment QA | `cloud_mcp` | `MIT` | 对比中英日等多语言提示词变体的占位符、数值、JSON 键名、条目数、约束词对齐与长度膨胀率。 |
| [`prompt-lint-rules`](./prompt-lint-rules/) | 提示词矛盾指令与冗余膨胀静态审计器 / Prompt Clarity, Contradiction & Bloat QA | `cloud_mcp` | `MIT` | 静态审计系统与任务提示词中的相互矛盾指令、重复句子、模糊形容词、缺失输出格式说明与 Token 冗余膨胀。 |
| [`prompt-token-diff`](./prompt-token-diff/) | 提示词修改 Token 增量与缓存失效审计器 / Prompt Edit Token-Delta & Cache-Break QA | `cloud_mcp` | `MIT` | 对比 v1 与 v2 系统提示词，精确定位前缀缓存失效的字符与 Token 偏移位置，量化 Token 增减并测算缓存击穿成本。 |
| [`prompt-token-pack`](./prompt-token-pack/) | 多文档 RAG 提示词动态配额分配器 / Multi-Document RAG Prompt Budget Slicer | `cloud_mcp` | `MIT` | 在系统指令、用户问题、历史对话与检索文档之间执行比例或注水式 Token 配额分配，并输出完整裁剪回执。 |
| [`prompt-var-linter`](./prompt-var-linter/) | 提示词模板变量与槽位契约质检器 / Prompt Template Variable & Schema Linter | `cloud_mcp` | `MIT` | 审计 {{var}} 与 {var} 提示词模板中的未声明/未使用变量、未转义花括号与缺失默认值问题，自动生成输入 JSON Schem |
| [`prompt-var-safety`](./prompt-var-safety/) | 提示词模板插槽类型校验与边界清洗器 / Template Slot Typing & Boundary Sanitizer | `cloud_mcp` | `MIT` | 对照类型化插槽模式校验提示词模板运行时变量，执行长度上限、枚举检查与定界符逃逸清洗，防止结构越界。 |
| [`rag-bm25-tuner`](./rag-bm25-tuner/) | BM25 参数 k1/b 与停用词离线调优器 / BM25 k1/b Parameter & Stopword Tuner | `cloud_mcp` | `MIT` | 在离线标注查询-文档语料上对 BM25 的 (k1, b) 超参数与停用词策略执行网格搜索，输出 MRR、NDCG@k 与 Recall |
| [`rag-chunk-overlap`](./rag-chunk-overlap/) | 文档切片断句完整性与上下文丢失审计器 / Chunk-Boundary Sentence-Split Integrity | `cloud_mcp` | `MIT` | 审计预切片 RAG 语料中的断句、表格截断、代码块腰斩、碎片孤儿块以及相邻切片重叠冗余率。 |
| [`rag-chunk-stats`](./rag-chunk-stats/) | 语料切片长度分布与词汇覆盖剖析器 / Corpus Chunk Length & Vocabulary Profiler | `cloud_mcp` | `MIT` | 剖析 RAG 语料切片的 Token/字符分位分布、直方图、异常过长或过短块、词型丰富度（TTR）、中英占比及空白噪声切片。 |
| [`rag-chunk-tuner`](./rag-chunk-tuner/) | RAG 切片策略与检索调优器 / RAG Chunking & Retrieval Quality Tuner | `cloud_mcp` | `MIT` | 对比定长、按句、按标题与滑动窗口 RAG 切片策略，量化 Token 方差、边界完整性与重叠率，并在样本查询上评测 TF-IDF rec |
| [`rag-citation-map`](./rag-citation-map/) | 回答句子与检索源对齐矩阵生成器 / Sentence-to-Source Alignment Matrix Lab | `cloud_mcp` | `MIT` | 通过 TF-IDF 与词法重叠将回答中的每一句话映射到最匹配的检索源切片，输出覆盖矩阵并标记无依据句子。 |
| [`rag-context-order`](./rag-context-order/) | 防中间遗忘检索上下文重排优化器 / Lost-in-the-Middle Context Reorderer | `cloud_mcp` | `MIT` | 将已排序的 RAG 切片重排为两端高相关、中间低相关的 U 型布局以缓解中间遗忘，并保留原始排名溯源与注意力暴露度评分。 |
| [`rag-dedup-chunks`](./rag-dedup-chunks/) | 检索语料近似重复片段去重清洗器 / Near-Duplicate Corpus Chunk Deduplicator | `cloud_mcp` | `MIT` | 利用词/中文 Shingle 与确定性 MinHash + Jaccard 相似度检测并合并 RAG 语料中的近似重复切片，同时完整保留 |
| [`rag-doc-freshness`](./rag-doc-freshness/) | 知识库文档时效性与过期内容审计器 / Knowledge-Base Staleness & Expiry Auditor | `cloud_mcp` | `MIT` | 按文档年龄、审校周期、废弃产品引用与检索流量审计知识库清单，按风险优先级生成重索引与内容更新队列。 |
| [`rag-eval-triad`](./rag-eval-triad/) | RAG 忠实度相关性与上下文覆盖评测器 / RAG Faithfulness, Relevance & Context QA | `cloud_mcp` | `MIT` | 离线 RAG 三元组评测器，基于词法、n-gram 与数值重叠量化忠实度、回答相关性及上下文精确率/召回率，并标注支撑证据片段。 |
| [`rag-filter-plan`](./rag-filter-plan/) | RAG 元数据过滤条件与混合检索下推规划器 / RAG Metadata Filter & Pushdown Planner | `cloud_mcp` | `MIT` | 校验结构化 RAG 元数据过滤条件 AST，基于语料统计估算选择率并规划预过滤、后过滤或混合下推执行策略。 |
| [`rag-hybrid-ranker`](./rag-hybrid-ranker/) | BM25 与向量检索 RRF 混合重排实验室 / BM25 + Dense Score RRF Hybrid Fusion Lab | `cloud_mcp` | `MIT` | 实现 BM25 与向量得分的倒数排名融合（RRF）、加权 Min-Max / Z-Score 融合、MMR 多样性重排以及 NDCG@k |
| [`rag-hybrid-split`](./rag-hybrid-split/) | 父子层级文档切片与索引映射器 / Parent-Child Hierarchical Document Chunker | `cloud_mcp` | `MIT` | 生成关联的父级上下文块与子级检索小块，保留完整标题路径、字符偏移量与 Token 预算，支持命中子块后按需回溯扩展父块。 |
| [`rag-index-budget`](./rag-index-budget/) | 向量索引内存占用召回与分片预算器 / Vector Index Memory, Latency & Recall Lab | `cloud_mcp` | `MIT` | 估算 Flat、IVF-PQ 与 HNSW 向量索引的内存占用、分片数量、量化压缩收益以及召回率-延迟权衡点。 |
| [`rag-query-expand`](./rag-query-expand/) | 离线查询拆解同义扩展与子问题规划器 / Offline Query Decomposition & HyDE Spec | `cloud_mcp` | `MIT` | 将多跳复杂问题拆解为原子子查询，结合领域词库进行同义扩展、生成 HyDE 模板并编排合并检索计划。 |
| [`rag-rerank-eval`](./rag-rerank-eval/) | 检索 Top-K 截断与相关性阈值调优器 / Retrieval Top-K Cutoff & Threshold Tuner | `cloud_mcp` | `MIT` | 在标注检索日志上扫描相似度阈值与 Top-K 截断组合，计算精确率/召回率/F1 曲线、冗余上下文 Token 开销并推荐最优工作点。 |
| [`react-trace-score`](./react-trace-score/) | ReAct 推理行动轨迹质量评分器 / ReAct Thought-Action-Observation Grader | `cloud_mcp` | `MIT` | 对 ReAct 思考-行动-观察轨迹进行多维评分，检测观察证据支撑度、重复工具调用、幻觉工具名、未验证结论与步数效率并输出体检报告。 |
| [`schema-align-eval`](./schema-align-eval/) | 结构化输出 Schema 一致性评测实验室 / Structured Output JSON-Schema Conformance Lab | `cloud_mcp` | `MIT` | 批量评测大模型结构化输出与 JSON Schema 规则的一致性，计算完全通过率、字段级精确率与召回率、解析失败统计及错误类型分类报告。 |
| [`self-reflect-loop`](./self-reflect-loop/) | 自我反思迭代环 / Self-Reflect Loop | `cloud_mcp` | `MIT` | 草稿-批判-修订自我反思迭代引擎，内置加权量规闸门、收敛与平台期检测、文本差异追踪及最大步数预算保护。 |
| [`skill-router-lint`](./skill-router-lint/) | 多技能触发词与路由冲突审计器 / Multi-Skill Trigger & Collision Auditor | `cloud_mcp` | `MIT` | 审计技能与插件的 intent_tags 触发词注册表，检测精确冲突、同义词重叠、未覆盖用户意图并估算路由精确率。 |
| [`task-decomp-tree`](./task-decomp-tree/) | 任务分解树构建器 / Task Decomp Tree | `cloud_mcp` | `MIT` | 目标到子任务的 HTN 分解树构建器，校验依赖关系、检测循环与孤儿节点、计算关键路径与工时汇总，并导出 Markdown 大纲与 Mer |
| [`tool-latency-sim`](./tool-latency-sim/) | 串行与并行智能体工具链延迟模拟器 / Sequential vs Parallel Agent Latency Model | `cloud_mcp` | `MIT` | 对比串行与 DAG 并行智能体工具链执行耗时，计算重试长尾 p50/p95 估计、关键路径与理论加速比。 |
| [`tool-output-trim`](./tool-output-trim/) | 超大工具返回结果智能截断与保结构压缩器 / Large Tool-Result Truncator & Summarizer | `cloud_mcp` | `MIT` | 面向超大 JSON、数组、表格与日志工具返回结果的保结构智能截断器，保留关键字段、首尾样本、计数与省略提示。 |
| [`tool-route-bench`](./tool-route-bench/) | 意图到工具路由准确率评测基准器 / Intent-to-Tool Router Accuracy Benchmarker | `cloud_mcp` | `MIT` | 在标注查询集上评测关键词、BM25 与 TF-IDF 意图到工具路由策略，输出 Top-1/Top-K 准确率、MRR、混淆矩阵与语义重 |
| [`tool-sandbox-policy`](./tool-sandbox-policy/) | 智能体工具权限与沙箱策略引擎 / Agent Tool Capability & Sandbox Planner | `cloud_mcp` | `MIT` | 评估智能体工具的最小权限能力范围，检测多步工具链的污点传播与提权风险，生成人机协同审批清单，并对比策略变更引起的权限膨胀。 |
| [`tool-schema-comp`](./tool-schema-comp/) | MCP 工具清单描述精简与省 Token 器 / MCP Tool Catalog Token-Footprint Compressor | `cloud_mcp` | `MIT` | 统计 MCP 工具清单的 JSON Schema Token 开销，无损精简冗长描述与冗余元数据，并自动校验压缩前后参数契约完全一致。 |
| [`world-state-planner`](./world-state-planner/) | 目标导向行动规划器 GOAP / STRIPS / GOAP Goal-State Action Planner | `cloud_mcp` | `MIT` | 纯标准库实现的 STRIPS / GOAP 符号行动规划器，支持带前置条件、增删效果与代价的 A*/BFS 搜索、动态重规划对比与 Me |
