# 20. AGI 架构探索 / AGI Architecture Exploration

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/20-agi-architecture/`).

- **Official Category ID**: `agi-architecture`
- **Live Plugins in This Batch**: `30` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (30)

| Plugin | Name | Mode | License | Summary |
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
