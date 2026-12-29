# 04. 工作流与自动化 / Workflow & Automation

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/04-workflow-automation/`).

- **Official Category ID / 官方分类 ID**: `workflow-automation`
- **Live Plugins / 收录插件数**: `79` (6-Layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Official Registry / 总注册中心**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins / 本分类插件清单 (79)

| Plugin | Name / 名称 | Mode | License | Summary / 简介 |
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
| [`etl-cdc-merger`](./etl-cdc-merger/) | CDC快照与日志合并仿真器 / CDC Snapshot & Binlog Merger | `local_bridge` | `MIT` | 纯标准库 CDC 快照与增量日志合并仿真器，支持按 LSN 顺序应用插入、更新与墓碑删除，检测乱序回放与模式漂移，并审计同步流水线配置。 |
| [`etl-dq-expect`](./etl-dq-expect/) | ETL数据质量断言评估器 / ETL Data-Quality Expectations | `local_bridge` | `MIT` | 纯标准库表格数据质量断言套件评估器，支持唯一性、空值率、数值范围、正则格式、枚举集合与新鲜度 SLA 校验，并输出加权数据质量评分卡。 |
| [`etl-lineage-graph`](./etl-lineage-graph/) | 字段级数据血缘图分析器 / ETL Column Lineage Analyzer | `cloud_mcp` | `MIT` | 字段级 SQL/ETL 数据血缘 DAG 分析器，追踪上游源字段与下游受影响表/看板，识别孤立转换与循环依赖并生成变更影响面报告。 |
| [`etl-stream-mapper`](./etl-stream-mapper/) | 声明式数据流转换器 / ETL Stream Mapper | `local_bridge` | `MIT` | 声明式记录转换管道插件，支持字段筛选/重命名/类型转换/默认值/合并/拆分/拼接/字典映射/过滤/去重/聚合，提供 Schema 与空值 |
| [`event-bus-router`](./event-bus-router/) | 事件总线路由模拟器 / Event Bus Router Simulator | `hybrid` | `MIT` | 基于主题的发布/订阅事件路由与过滤模拟器，支持 MQTT/AMQP 通配符订阅（*/+/#）、载荷谓词过滤、死信队列路由、扇出追踪与订阅 |
| [`event-order-audit`](./event-order-audit/) | 事件序与分区倾斜审计器 / Event Order & Skew Auditor | `local_bridge` | `MIT` | 纯标准库分布式事件流顺序与分区键倾斜分析器，支持因果倒置检测、热点分区基尼系数倾斜度分析、水位线延迟估算、重排缓冲大小计算与流策略审计。 |
| [`event-schema-evolve`](./event-schema-evolve/) | 事件 Schema 演化兼容性检查器 / Event Schema Evolution Checker | `local_bridge` | `MIT` | 事件驱动 JSON-Schema 演化兼容性检查器，支持 backward/forward/full 与传递性兼容性评估，精确定位字段、 |
| [`event-sourcing-cqrs`](./event-sourcing-cqrs/) | CQRS 读写分离与投影校验器 / CQRS & Projection Validator | `cloud_mcp` | `MIT` | CQRS 命令、事件与读模型投影校验器，验证命令幂等性、事件版本连续性、确定性投影重建一致性以及最终一致性读延迟边界。 |
| [`event-window-join`](./event-window-join/) | 流式时间窗口连接模拟器 / Stream Window Join Simulator | `cloud_mcp` | `MIT` | 流式时间区间连接模拟器，支持带水位线滞后的 inner/left 窗口连接仿真、迟到事件丢弃统计、水位线阈值推荐以及内存状态容量估算。 |
| [`fanout-pool-sim`](./fanout-pool-sim/) | 有界工作池与背压模拟器 / Bounded Fanout Pool Simulator | `hybrid` | `MIT` | 有界工作池与背压模拟器，支持 block/drop_oldest/drop_newest/shed_load 四种背压策略，输出吞吐量、 |
| [`feature-flag-eval`](./feature-flag-eval/) | 特性开关与灰度发布评估器 / Feature Flag Rollout Evaluator | `hybrid` | `MIT` | 确定性特性开关与渐进灰度发布评估器，支持定向规则、SHA-256 稳定百分比分桶、互斥实验组、前置依赖开关校验以及发布爆炸半径审计。 |
| [`folder-auto-archive`](./folder-auto-archive/) | 目录自动归档器 / Folder Auto Archive | `local_bridge` | `MIT` | 规则驱动的目录自动归档工具，按扩展名、账龄、大小与正则筛选文件，支持防越界演练计划、冲突处理、执行模式及 SHA-256 回滚日志。 |
| [`gossip-rumor-sim`](./gossip-rumor-sim/) | Gossip谣言传播仿真器 / Epidemic Gossip Simulator | `cloud_mcp` | `MIT` | 纯标准库 Epidemic 与 SWIM Gossip 收敛仿真器，对比 push/pull/push-pull 扇出策略、感染轮次、分 |
| [`idempotency-ledger`](./idempotency-ledger/) | 幂等键账本与重放模拟器 / Idempotency Key Ledger | `local_bridge` | `MIT` | 工作流幂等键去重与重放模拟器，追踪 in_flight/succeeded/failed 状态、TTL 过期、SHA-256 载荷哈希冲 |
| [`lamport-vec-clock`](./lamport-vec-clock/) | 逻辑时钟与因果关系分析器 / Lamport & Vector Clock Analyzer | `cloud_mcp` | `MIT` | 纯标准库分布式 Lamport 与向量时钟因果分析器，追踪事件偏序、构建 happens-before DAG、比较向量时间戳、识别并发 |
| [`matrix-job-planner`](./matrix-job-planner/) | 构建矩阵与分片调度规划器 / Matrix Job & Shard Planner | `cloud_mcp` | `MIT` | CI/自动化构建矩阵展开与分片优化器，支持笛卡尔积与 include/exclude 规则、fail-fast 与最大并发仿真、基于 L |
| [`outbox-relay-sim`](./outbox-relay-sim/) | 事务外箱与 CDC 中继模拟器 / Outbox & CDC Relay Simulator | `local_bridge` | `MIT` | 事务外箱（Outbox）与 CDC 中继模拟器，建模批量轮询、游标检查点、分区保序、重试退避与消费延迟分位数，识别吞吐瓶颈并推荐最优批大 |
| [`paxos-quorum-sim`](./paxos-quorum-sim/) | Paxos与灵活法定人数仿真器 / Paxos & Flexible Quorum Simulator | `hybrid` | `MIT` | 纯标准库单法令 Paxos 与灵活法定人数（R+W>N）共识仿真器，模拟 prepare/promise/accept 阶段、双提议者活 |
| [`pipeline-backpress`](./pipeline-backpress/) | 响应式背压信用仿真器 / Reactive Backpressure Simulator | `cloud_mcp` | `MIT` | 纯标准库响应式流需求与背压信用仿真器，模拟 request(n) 拉取协议、慢消费者缓冲、溢出丢弃/落盘/阻塞策略、峰值内存占用与配置审 |
| [`pipeline-cost-est`](./pipeline-cost-est/) | 工作流成本预测与优化分析器 / Pipeline Cost Forecaster | `cloud_mcp` | `MIT` | 自动化工作流算力、并发、重试与存储成本预测器，计算单次期望与 P95 成本、月度预算外推、帕累托成本热点排序、优化方案对比及预算门控判定 |
| [`playbook-step-sim`](./playbook-step-sim/) | 运维剧本分支推演模拟器 / Playbook Step Simulator | `cloud_mcp` | `MIT` | 确定性运维剧本与操作手册推演模拟器，支持 command/verify/manual_gate/rollback 分支步骤、前置条件变量 |
| [`priority-q-sched`](./priority-q-sched/) | 加权公平队列与 DRR 调度模拟器 / WFQ & DRR Queue Scheduler | `cloud_mcp` | `MIT` | 加权公平队列（WFQ）与差额轮询（DRR）调度模拟器，重放多租户任务队列、识别饥饿与垄断行为、计算 Jain 公平指数及分等级等待延迟分 |
| [`queue-little-law`](./queue-little-law/) | 排队论与利特尔法则容量模拟器 / Queueing & Little's Law Simulator | `cloud_mcp` | `MIT` | 排队论（利特尔法则与 M/M/c Erlang-C）容量模拟器，计算利用率、平均与 P95 等待时长、满足 SLA 的最小工作池规模、饱 |
| [`raft-term-sim`](./raft-term-sim/) | Raft共识任期仿真器 / Raft Consensus Term Simulator | `hybrid` | `MIT` | 纯标准库 Raft 风格分布式共识仿真器，模拟领导者选举、任期递增、多数派投票、日志复制、网络分区与愈合时间线，并审计法定人数安全性。 |
| [`rate-adaptive-aimd`](./rate-adaptive-aimd/) | 自适应AIMD并发限流仿真器 / Adaptive AIMD Rate Controller | `hybrid` | `MIT` | 纯标准库 AIMD 与 Vegas-lite 自适应并发限流控制器仿真器，支持回放延迟与错误轨迹、跟踪窗口探测与退避、对比吞吐量与 p9 |
| [`rate-plan-packer`](./rate-plan-packer/) | 多租户限流与配额容量规划器 / Multi-Tenant Rate Plan Packer | `cloud_mcp` | `MIT` | 多租户 API 速率套餐与配额容量规划器，支持突发与持续 QPS 评估、滑动积分池模拟、最大最小公平调度防吵闹邻居、集群余量计算及套餐升 |
| [`rate-shaper-token`](./rate-shaper-token/) | 流量整形算法对比模拟器 / Traffic Shaper Comparator | `cloud_mcp` | `MIT` | 流量整形算法对比模拟器，支持在同一突发到达序列上仿真令牌桶、漏桶与 GCRA 算法，量化放行率、延迟率、丢弃率与出口平滑度。 |
| [`retry-circuit-flow`](./retry-circuit-flow/) | 重试熔断限流模拟器 / Retry & Circuit Breaker Flow | `hybrid` | `MIT` | 离线弹性策略模拟与计算插件，支持指数/线性/去相关抖动退避计划、确定性熔断器状态机推演、令牌桶与滑动窗口限流模拟及 SLA 重试预算分析 |
| [`rule-decision-table`](./rule-decision-table/) | DMN 规则决策表引擎 / Rule Decision Table Engine | `cloud_mcp` | `MIT` | 受 DMN 启发的规则决策表引擎，支持多种类型条件与命中策略（first/collect/priority/unique），可检测不可达 |
| [`saga-choreo-lint`](./saga-choreo-lint/) | Saga编舞事件流审计器 / Saga Choreography Flow Linter | `cloud_mcp` | `MIT` | 纯标准库 Saga 编舞与编排事件流分析器，检测孤立事件、循环触发、缺失补偿处理器、重复订阅竞态，并评估架构就绪度与推荐模式。 |
| [`saga-compensate-sim`](./saga-compensate-sim/) | 分布式 Saga 补偿模拟器 / Saga Compensation Simulator | `hybrid` | `MIT` | 分布式 Saga 编排与补偿回滚模拟器，支持正向步骤与逆序补偿推演、故障注入、枢轴步骤语义、幂等性审计、全步骤故障矩阵分析与确定性审计时 |
| [`saga-deadlock-chk`](./saga-deadlock-chk/) | 分布式等待图死锁检测器 / Wait-For Deadlock Detector | `local_bridge` | `MIT` | 分布式等待图死锁检测器，识别并发工作流中的锁循环依赖、选择最低代价中止牺牲者、发现加锁顺序冲突并推荐全局规范锁序。 |
| [`saga-idemp-audit`](./saga-idemp-audit/) | Saga幂等性与副作用审计器 / Saga Idempotency Auditor | `local_bridge` | `MIT` | 纯标准库 Saga 步骤顺序、外部副作用、枢纽事务与补偿动作幂等性静态审计器，识别不安全重试、位置错误的不可逆步骤与补偿缺口。 |
| [`saga-state-verify`](./saga-state-verify/) | 工作流状态机与Petri网验证器 / FSM & Petri-Net Workflow Verifier | `cloud_mcp` | `MIT` | 纯标准库有限状态机与轻量 Petri 网工作流验证器，检测状态可达性、死锁、活锁、不可达终态、有界性及安全不变式。 |
| [`saga-timeout-calc`](./saga-timeout-calc/) | 级联超时预算计算器 / Cascade Timeout Budget Calculator | `cloud_mcp` | `MIT` | 纯标准库级联微服务超时预算计算器，支持调用树截止时间传播、重试放大倍数估算、对冲请求截断计算、扇出风险评估与超时配置审计。 |
| [`sla-budget-burn`](./sla-budget-burn/) | SLO错误预算燃烧率计算器 / SLO Error-Budget Burn Engine | `cloud_mcp` | `MIT` | 纯标准库 SRE 多窗口多燃烧率错误预算计算器，支持 1h/6h/3d 燃烧告警判定、预算耗尽 ETA、发布冻结门禁、恢复周期估算及 S |
| [`sla-escalation-eng`](./sla-escalation-eng/) | SLA 计时与升级策略引擎 / SLA & Escalation Engine | `cloud_mcp` | `MIT` | SLA/SLO 计时与升级策略评估引擎，支持工作时间与 7x24 违约倒计时、预警/严重阈值判断、多级升级路由、策略体检及工单积压合规率 |
| [`state-diff-replay`](./state-diff-replay/) | 事件溯源状态回放模拟器 / Event State Replay Simulator | `local_bridge` | `MIT` | 事件溯源状态归约与快照时光回溯模拟器，支持有序领域事件应用、快照恢复与压缩、版本差异对比、单调版本与不变量校验及审计回放日志导出。 |
| [`state-machine-flow`](./state-machine-flow/) | 状态机流转引擎 / State Machine Flow | `cloud_mcp` | `MIT` | 声明式有限状态机编译器与执行器，支持安全守卫条件、上下文更新、流转审计日志与 Mermaid 状态图导出。 |
| [`step-sla-profiler`](./step-sla-profiler/) | 工作流步骤延迟与瓶颈剖析器 / Workflow Step SLA Profiler | `cloud_mcp` | `MIT` | 多步骤工作流延迟剖析器，聚合步骤 P50/P95/P99 耗时、识别尾延迟拖尾节点、基于阿姆达尔定律计算串并行加速上限并支持基线与候选性 |
| [`stream-dedup-ttl`](./stream-dedup-ttl/) | 流式去重TTL窗口仿真器 / Stream Deduplicator TTL Lab | `local_bridge` | `MIT` | 纯标准库滑动窗口事件去重仿真器，模拟哈希/时间环 TTL 存储、迟到重复漏检曲线、内存占用、淘汰抖动并审计去重策略配置。 |
| [`stream-join-asof`](./stream-join-asof/) | 时序AS-OF流连接引擎 / Temporal AS-OF Stream Join | `cloud_mcp` | `MIT` | 纯标准库时序 AS-OF 事件流连接引擎，支持 backward、forward 与 nearest 三种对齐模式及容差限制，并提供匹配 |
| [`stream-top-k`](./stream-top-k/) | 流式高频Top-K重击者分析器 / Streaming Heavy-Hitters Top-K | `local_bridge` | `MIT` | 纯标准库流式高频 Top-K 重击者分析器，实现 Space-Saving 与 Misra-Gries 算法，在有界内存下追踪热点项、计 |
| [`stream-watermark`](./stream-watermark/) | 流式水位线与窗口仿真器 / Watermark & Window Simulator | `cloud_mcp` | `MIT` | 纯标准库流处理水位线与允许迟到时间仿真器，模拟事件时间与处理时间偏斜、滚动窗口触发、迟到数据丢弃、触发延迟与活跃窗口缓冲占用。 |
| [`superai-desktop-control`](./superai-desktop-control/) | SuperAI 桌面自动化操控编排器 / SuperAI Desktop Control | `local_bridge` | `MIT` | 净室声明式桌面自动化宏编译器，内置高分屏 DPI 坐标映射、敏感窗口/高危快捷键二次确认护栏及零副作用干跑模拟。 |
| [`token-lease-lock`](./token-lease-lock/) | 分布式租约与围栏令牌模拟器 / Lease Lock & Fencing Simulator | `hybrid` | `MIT` | 分布式租约与围栏令牌竞争模拟器，建模时钟偏移下的获取、续约、过期、接管与写入事件，识别陈旧写入脑裂隐患并校验围栏令牌不变量。 |
| [`token-ring-sched`](./token-ring-sched/) | 一致性哈希环对比器 / Consistent Hash Ring Comparator | `local_bridge` | `MIT` | 纯标准库一致性哈希对比器，涵盖 Ketama 虚拟节点环、Jump Consistent Hash 与 Rendezvous HRW，评 |
| [`two-phase-commit`](./two-phase-commit/) | 两阶段提交协议仿真器 / Two-Phase Commit Simulator | `hybrid` | `MIT` | 纯标准库分布式两阶段提交（2PC）与推定中止仿真器，回放 prepare/vote/commit/abort 日志，模拟协调者崩溃恢复、 |
| [`webhook-event-hub`](./webhook-event-hub/) | Webhook 事件中心 / Webhook Event Hub | `cloud_mcp` | `MIT` | 离线 HMAC-SHA256 Webhook 事件中心，支持防重放时间窗校验、通配符主题路由、JSON 路径载荷转换与死信队列管理。 |
| [`webhook-retry-plan`](./webhook-retry-plan/) | Webhook 重试队列规划器 / Webhook Retry & Queue Planner | `cloud_mcp` | `MIT` | Webhook 投递队列与重试策略规划器，支持抖动指数退避计划、死信阈值、按端点限速、顺序保序约束模拟以及预期延迟与丢弃率分析。 |
| [`workflow-dag-diff`](./workflow-dag-diff/) | 工作流 DAG 版本差异分析器 / Workflow DAG Revision Differ | `local_bridge` | `MIT` | 工作流 DAG 版本差异分析器，对比 v1 与 v2 步骤图的增删与重连边、重算关键路径变化、识别新增串行瓶颈并输出向后兼容性判定。 |
| [`workflow-lint-check`](./workflow-lint-check/) | 声明式工作流图检查器 / Workflow Graph Linter | `cloud_mcp` | `MIT` | 声明式工作流与 CI 图检查器，识别不可达步骤、循环 needs 依赖、缺失超时与重试上限、重复步骤 ID、未锁定动作引用及未使用输入输 |
| [`workflow-mutex-sim`](./workflow-mutex-sim/) | 工作流并发原语仿真器 / Concurrency Primitive Simulator | `hybrid` | `MIT` | 纯标准库工作流并发原语仿真器，支持屏障、信号量与读写锁交错执行模拟，分析读写饥饿、公平性策略、加锁顺序安全性与临界区时间线。 |
