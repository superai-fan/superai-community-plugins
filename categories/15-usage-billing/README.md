# 15. 用量与计费 / Usage & Billing

Part of **[SuperAI Official Community Plugin Hub](../../README.md)** (`categories/15-usage-billing/`).

- **Official Category ID**: `usage-billing`
- **Live Plugins in This Batch**: `25` (All 6-layer Zero-Trust Audited · MIT / Permissive Open-Source)
- **Registry Index**: [superai-fan/superai-plugin-registry](https://github.com/superai-fan/superai-plugin-registry)

## Included Plugins (25)

| Plugin | Name | Mode | License | Summary |
| :--- | :--- | :--- | :--- | :--- |
| [`ai-roi-calculator`](./ai-roi-calculator/) | AI 功能人效收益与回本周期测算器 / AI Feature Productivity & Payback Modeler | `cloud_mcp` | `MIT` | 测算 AI 功能节省工时收益与推理、集成及运维总拥有成本，输出净现值（NPV）、回本月份、投资回报率及采用率敏感性矩阵。 |
| [`api-cost-diff`](./api-cost-diff/) | 大模型价目表变动与账单影响测算器 / Model Price-Sheet Change & Impact Differ | `cloud_mcp` | `MIT` | 结合历史 Token 用量结构对比新旧大模型价目表，定位核心涨跌明细、量化省费空间并计算模型迁移盈亏平衡点。 |
| [`api-margin-alerts`](./api-margin-alerts/) | 单客毛利监控与高消耗大户预警器 / Per-Customer Gross Margin & Whale Monitor | `cloud_mcp` | `MIT` | 核算各租户收入与 AI/算力直接成本，识别负毛利及低毛利账户，量化头部大户消费集中度，并提供调价与限额修复建议。 |
| [`batch-pricing-sim`](./batch-pricing-sim/) | 同步与批处理推理计费模拟器 / Sync vs Batch LLM Pricing Simulator | `cloud_mcp` | `MIT` | 对比实时、批处理、缓存与错峰推理计费档位，构建时延 SLA 与成本权衡矩阵，并计算最优负载分流与盈亏平衡点。 |
| [`bill-reconcile-kit`](./bill-reconcile-kit/) | 模型账单与用量明细自动对账器 / Provider Usage vs Invoice Reconciler | `cloud_mcp` | `MIT` | 使用精确 Decimal 算术核对原始模型用量日志与供应商发票明细，识别费率偏差、舍入漂移、重复 SKU 及缺失抵扣项。 |
| [`budget-circuit-guard`](./budget-circuit-guard/) | 预算熔断守卫 / Budget Circuit Guard | `hybrid` | `MIT` | 支持日/月/租户维度的 AI 预算守卫，内置软告警、限流与硬熔断状态机、消耗速率预测、耗尽倒计时及自动模型降级建议。 |
| [`budget-rollover`](./budget-rollover/) | 季度预算结转与部门额度调剂模拟器 / Quarterly Credit Pool & Rollover Simulator | `cloud_mcp` | `MIT` | 模拟季度云与 AI 算力预算的结转上限、跨部门额度调剂、到期作废预警及组合净利用率指标，减少预算浪费与超支风险。 |
| [`cache-hit-analyzer`](./cache-hit-analyzer/) | 提示词缓存命中分析器 / Prompt Cache Hit Analyzer | `cloud_mcp` | `MIT` | 提示词缓存命中率分析器：计算前缀缓存节省金额与净 ROI，诊断时间戳、UUID 等动态字段导致的缓存未命中根因，并推荐最优 TTL 策略 |
| [`cloud-bill-split`](./cloud-bill-split/) | 共享集群与多命名空间成本分摊器 / Shared Kubernetes/Cluster Cost Splitter | `cloud_mcp` | `MIT` | 按 CPU 与内存申请/实耗权重将共享集群节点、存储及闲置开销精确分摊到各命名空间，支持多种闲置成本归因模式。 |
| [`cloud-commit-opt`](./cloud-commit-opt/) | 包年预留与按需算力配比优化器 / Reserved vs On-Demand Cloud Commit Advisor | `cloud_mcp` | `MIT` | 基于小时级资源利用率曲线求解 1 年/3 年包年预留与按需算力最优配比，权衡折扣收益、闲置浪费风险与回本周期。 |
| [`cloud-egress-calc`](./cloud-egress-calc/) | 云存储与流量出口成本建模器 / Cloud Storage & Egress Cost Modeler | `cloud_mcp` | `MIT` | 建模对象存储冷热分层、生命周期转存、跨区复制开销与阶梯出口流量费用，并预测多月增长场景及 CDN 分流节省。 |
| [`cloud-egress-map`](./cloud-egress-map/) | 跨可用区与跨地域流量传输成本优化器 / Cross-AZ & Cross-Region Transfer Optimizer | `cloud_mcp` | `MIT` | 分析多服务跨可用区与跨地域流量矩阵，精准识别高额跨区调用链路并测算就近部署与缓存优化后的节省空间。 |
| [`cloud-log-cost`](./cloud-log-cost/) | 可观测性日志与指标采集存储成本测算器 / Observability Log & Metric Ingestion Calc | `cloud_mcp` | `MIT` | 测算日志采集量、留存存储、高基数指标时间序列与链路采样账单，精准量化丢弃规则、降采样与冷热分层归档的节省空间。 |
| [`cloud-nat-egress`](./cloud-nat-egress/) | NAT 网关与私网终端节点流量成本优化器 / NAT Gateway vs VPC Endpoint Optimizer | `cloud_mcp` | `MIT` | 对比 NAT 网关固定小时费及按 GB 流量处理费与 VPC 网关/接口终端节点成本，精确求解盈亏平衡流量阈值与分服务迁移省费空间。 |
| [`cloud-spot-hedge`](./cloud-spot-hedge/) | 竞价实例与按需回退成本建模器 / Spot vs On-Demand Fallback Cost Modeler | `cloud_mcp` | `MIT` | 建模竞价实例抢占中断率、检查点恢复开销与自动按需回退配比，计算经风险折算后的有效算力成本与最优对冲比例。 |
| [`cloud-waste-scan`](./cloud-waste-scan/) | 闲置磁盘快照与孤儿资源浪费审计器 / Orphan Volume, Snapshot & Idle-IP Auditor | `cloud_mcp` | `MIT` | 审计云资源清册快照，自动识别未挂载磁盘、超期快照、闲置公网 IP 与零流量负载均衡器，输出月度浪费排行与安全清理计划。 |
| [`cost-alert-tuning`](./cost-alert-tuning/) | 账单异常告警阈值与误报调优器 / Billing Anomaly Threshold & Alert Tuner | `cloud_mcp` | `MIT` | 基于历史消费序列与已标注异常事件回测绝对值、环比涨幅与季节基线告警规则，调优阈值以兼顾高召回率与低误报。 |
| [`cost-alloc-tagger`](./cost-alloc-tagger/) | FinOps 成本中心分摊与标签审计器 / FinOps Cost-Center Allocation & Tag Auditor | `cloud_mcp` | `MIT` | 审计云与 AI 用量明细中缺失的 team、env 与 project 标签，校验标签规范枚举，并按权重比例分摊共享基础设施费用至各成本 |
| [`cost-spike-rca`](./cost-spike-rca/) | 多维云账单环比波动归因瀑布分析器 / Multi-Dimension Spend Variance Bridge | `cloud_mcp` | `MIT` | 将多维云与 AI 账单环比波动精确拆解为单价变动、调用量变化、模型结构偏移及新增/流失租户效应，并生成对账瀑布表与零外部依赖 SVG 图 |
| [`credit-burn-alert`](./credit-burn-alert/) | 预付代金券与承诺额度消耗预测器 / Prepaid Grant & Commitment Burn Projector | `cloud_mcp` | `MIT` | 基于线性、指数与季节性消耗模型预测预付代金券与承诺额度续航，预警提前耗尽风险与到期未使用浪费金额。 |
| [`credit-ledger-audit`](./credit-ledger-audit/) | 预付额度账本与对账审计器 / Prepaid Credit & Quota Ledger Auditor | `cloud_mcp` | `MIT` | 校验预付额度复式账本的发放、扣减、过期与退款不变量，识别透支泄漏、重复流水与账实差异，输出对账审计报告。 |
| [`embed-cost-planner`](./embed-cost-planner/) | 向量嵌入与索引存储成本规划器 / Vector Embedding & Index Storage Cost Planner | `cloud_mcp` | `MIT` | 估算文档切片、全量与增量重嵌入费用，以及不同维度（384–3072）与 FP32/INT8/二值量化下的 HNSW/IVF 向量索引内存 |
| [`finops-alloc-qa`](./finops-alloc-qa/) | 未分摊云支出比例与标签覆盖率审计器 / Unallocated Cloud Spend & Tag Coverage | `cloud_mcp` | `MIT` | 审计云账单导出明细，量化按金额加权的标签覆盖率、未分摊支出占比与关键标签缺失分布，并输出按服务排序的补标修复清单。 |
| [`finops-anomaly-eye`](./finops-anomaly-eye/) | AI 算力消费异常检测器 / AI FinOps Spend Anomaly Detector | `cloud_mcp` | `MIT` | 基于滚动 Z-score、MAD 与 IQR 检测 AI 算力消费异常，诊断重试风暴与模型档位漂移，并预测月末燃烧率与预算超支风险。 |
| [`finops-budget-var`](./finops-budget-var/) | 月度云账单预算执行偏差与归因器 / Monthly Cloud Forecast vs Actual Variance | `cloud_mcp` | `MIT` | 核算各团队月度云与 AI 预算执行偏差、线性月末预测值、有利/不利变动归因及分级纠偏触发建议。 |
