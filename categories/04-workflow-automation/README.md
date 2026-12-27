# 04. 工作流与自动化 / Workflow & Automation

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/04-workflow-automation/`).

- **Official Category ID**: `workflow-automation`
- **Live Plugins in This Batch**: `26` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (26)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`airflow-dag-lint`](./airflow-dag-lint/) | Airflow DAG配置审计器 / Airflow DAG Config Linter | `local_bridge` | `MIT` | 纯标准库离线 Airflow 风格 Python/JSON DAG 配置审计器，检测缺失 catchup=False、owner/ret |
| [`approval-gate-flow`](./approval-gate-flow/) | 多级审批门控引擎 / Approval Gate Flow Engine | `cloud_mcp` | `MIT` | 多级人工审批门控策略引擎，支持串行/并行/法定人数审批规则、超时升级计时、委托与利益冲突校验（申请人不可自批）及确定性哈希链审计日志。 |
| [`batch-backfill-sim`](./batch-backfill-sim/) | 历史数据回填与限速规划器 / Data Backfill Catch-Up Planner | `cloud_mcp` | `MIT` | 历史数据回填规划器，支持日期与 ID 范围分片、限速追平 ETA 测算、可恢复检查点规划、成本估算及在线流量竞争护栏审计。 |
| [`batch-queue-worker`](./batch-queue-worker/) | 批量队列执行器 / Batch Queue Worker | `local_bridge` | `MIT` | 优先级批量任务队列，内置令牌桶限流、幂等键去重、断点续跑检查点与批处理指标统计。 |
| [`batch-retry-budget`](./batch-retry-budget/) | 截止时间批处理调度仿真器 / EDF & Laxity Batch Scheduler | `cloud_mcp` | `MIT` | 纯标准库截止时间驱动 EDF 与最小松弛度批处理调度仿真器，回放带截止时间与优先级的作业，对比逾期率、验证可调度性并评估容量余量。 |
| [`batch-window-pack`](./batch-window-pack/) | 流式微批窗口与削峰规划器 / Batch Windowing & Rate Planner | `hybrid` | `MIT` | 流式微批窗口与速率平滑规划器，支持滚动/滑动/会话间隙窗口、按条数/字节数/等待时间打包、刷写延迟分位数统计、削峰效果评估与参数推荐。 |
| [`binpack-load-plan`](./binpack-load-plan/) | 多维装箱与节点调度规划器 / Bin-Pack Load Scheduler | `cloud_mcp` | `MIT` | 多维 1D/2D 装箱调度规划器，支持 FFD/BFD/WFD 启发式将任务排布至固定 CPU/RAM 节点，输出利用率、空闲余量、碎片 |
| [`bulk-import-plan`](./bulk-import-plan/) | 批量数据导入分片规划器 / Bulk Import Wave Planner | `local_bridge` | `MIT` | 批量数据迁移与导入分片规划器，按外键依赖拓扑排布导入波次、计算行/字节双约束批次大小、错误预算与检查点偏移并估算总耗时。 |
| [`bully-elect-sim`](./bully-elect-sim/) | Bully与环形选举仿真器 / Bully & Ring Election Simulator | `hybrid` | `MIT` | 纯标准库 Bully 与 Chang-Roberts 环形领导者选举仿真器，追踪选举轮次、精确计算消息复杂度、模拟主节点崩溃与恢复并对比 |
| [`canary-rollout-sim`](./canary-rollout-sim/) | 金丝雀发布门控模拟器 / Canary Rollout Guardrail Simulator | `hybrid` | `MIT` | 渐进式金丝雀发布门控评估器，基于双比例 Z 检验与延迟相对增量判定门控、驱动 promote/hold/rollback 状态机并量化流 |
| [`chandy-lamport`](./chandy-lamport/) | Chandy-Lamport全局快照仿真器 / Chandy-Lamport Snapshot Simulator | `hybrid` | `MIT` | 纯标准库分布式 Chandy-Lamport 全局快照仿真器，模拟 marker 传播、在途通道消息捕获、一致性割集验证、守恒量校验与恢 |
| [`chaos-fault-sched`](./chaos-fault-sched/) | 混沌故障注入计划编排器 / Chaos Fault Schedule Planner | `cloud_mcp` | `MIT` | 确定性工作流故障注入计划编排器，按爆炸半径上限生成可复现的延迟尖峰、错误丢弃与网络分区窗口，校验中止触发器、检测窗口冲突并评估弹性覆盖度 |
| [`chaos-latency-sim`](./chaos-latency-sim/) | 混沌尾延迟与对冲仿真器 / Chaos Tail-Latency Simulator | `cloud_mcp` | `MIT` | 纯标准库网络延迟、抖动与丢包尾延迟放大仿真器，支持 Pareto 与对数正态分布采样、扇出尾延迟放大计算及对冲请求延迟收益评估。 |
| [`circuit-bulkhead`](./circuit-bulkhead/) | 舱壁隔离仿真器 / Bulkhead Isolation Simulator | `hybrid` | `MIT` | 纯标准库共享池与分区舱壁隔离仿真器，对比级联故障扩散、队列争用与资源利用率，计算最优池大小切分方案并审计舱壁隔离策略。 |
| [`config-rollout-dag`](./config-rollout-dag/) | 多环配置灰度发布规划器 / Config Rollout Ring Planner | `cloud_mcp` | `MIT` | 多环/多区域分阶段配置发布规划器，校验发布环依赖、计算浸泡期与关键路径时间线、执行爆炸半径百分比上限控制并评估自动中止条件。 |
| [`crdt-pn-counter`](./crdt-pn-counter/) | 状态型CRDT收敛仿真器 / State-Based CRDT Simulator | `hybrid` | `MIT` | 纯标准库状态型 CRDT 仿真器，覆盖 G-Counter、PN-Counter、G-Set、OR-Set 与 LWW-Register |
| [`cron-job-orchestr`](./cron-job-orchestr/) | 定时任务编排器 / Cron Job Orchestrator | `local_bridge` | `MIT` | 声明式五字段定时任务编排器，支持依赖标签解析、环检测、确定性指数退避抖动计算以及可审计的运行台账。 |
| [`cron-overlap-audit`](./cron-overlap-audit/) | Cron 调度冲突与惊群审计器 / Cron Overlap & Herd Auditor | `cloud_mcp` | `MIT` | Cron 定时调度冲突、惊群与维护窗口模拟器，在指定时间窗内展开 5 字段 Cron 表达式，检测并发尖峰与维护窗冲突并给出错峰分钟建议 |
| [`dag-checkpoint-sim`](./dag-checkpoint-sim/) | DAG检查点优化仿真器 / DAG Checkpoint Optimizer | `cloud_mcp` | `MIT` | 纯标准库崩溃恢复检查点布局优化器，基于 Young 与 Daly 公式计算最优检查点间隔，仿真重算浪费与恢复成本曲线，规划 DAG 边界 |
| [`dag-cost-frontier`](./dag-cost-frontier/) | DAG成本延迟帕累托优化器 / DAG Cost-Latency Frontier | `cloud_mcp` | `MIT` | 纯标准库工作流 DAG 帕累托前沿优化器，在不同并发度与执行配置下仿真总耗时与成本，提取非支配解集、定位性价比拐点并校验预算与 SLA  |
| [`dag-critical-path`](./dag-critical-path/) | 工作流关键路径与松弛分析器 / DAG Critical Path Analyzer | `cloud_mcp` | `MIT` | 工作流 DAG 的 PERT/CPM 关键路径与松弛分析器，计算最早/最晚起止时间、总松弛与自由松弛、环依赖检测、PERT 完工概率以及 |
| [`dag-heft-sched`](./dag-heft-sched/) | HEFT异构DAG调度器 / HEFT Heterogeneous DAG Scheduler | `cloud_mcp` | `MIT` | 纯标准库 HEFT 异构最早完成时间 DAG 调度器，基于向上秩优先级与通信开销感知 EFT 插入策略，将任务编排至 CPU/GPU/I |
| [`dag-parallel-pack`](./dag-parallel-pack/) | 限宽 DAG 并行波次调度器 / Bounded DAG Parallel Scheduler | `cloud_mcp` | `MIT` | 限宽 DAG 拓扑层级调度器，支持关键比、短作业优先与 FIFO 策略将任务排布到 K 个工作节点，识别并发瓶颈宽度、扫描节点效率并输出 |
| [`dag-pipeline-runner`](./dag-pipeline-runner/) | DAG 流水线引擎 / DAG Pipeline Runner | `hybrid` | `MIT` | 多步骤 DAG 工作流引擎，支持拓扑排序、循环检测、声明式条件分支、重试策略、结构化追踪导出与 Mermaid 流程图生成。 |
| [`dag-resource-opt`](./dag-resource-opt/) | 资源受限DAG调度优化器 / RCPSP Workflow Resource Planner | `cloud_mcp` | `MIT` | 纯标准库资源受限项目调度（RCPSP-lite）工作流规划器，在 GPU/DB/槽位等独占资源池约束下编排 DAG 任务、对比优先级规则 |
| [`deadletter-triage`](./deadletter-triage/) | 死信队列归类与安全重放规划器 / DLQ Failure Triage & Replay Planner | `local_bridge` | `MIT` | 死信队列（DLQ）故障聚类与选择性重放规划器，归一化错误指纹、区分瞬态故障与毒丸消息、统计滞留时间分布并输出有序安全重放批次。 |
