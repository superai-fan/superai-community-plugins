# Model Downgrade & Prompt-Routing Savings (`token-tier-audit`)

Bilingual FinOps audit engine that evaluates LLM request complexity logs, simulates flagship-to-flash downgrade routing, bounds quality regression risk, and recommends optimal routing thresholds.

模型降档路由与分级省费审计引擎：面向大模型网关日志，按任务复杂度评估旗舰模型降档至标准/轻量档位的成本节省，并量化质量退化风险与最优路由阈值。

## Tools / 工具列表

1. **`audit_routing_opportunities`** (`审计模型降档省费空间`): Assigns each request log to the cheapest eligible tier (`flash`, `standard`, `flagship`) based on complexity score, tool-use flag, and latency/quality constraints, reporting baseline vs routed spend.
2. **`estimate_quality_risk_bounds`** (`估算降档质量风险区间`): Computes conservative, expected, and optimistic quality-loss bounds using fallback retry overhead and per-task downgrade penalties.
3. **`sweep_complexity_thresholds`** (`扫描最优复杂度路由阈值`): Evaluates a list of `(flash_max, standard_max)` threshold pairs to find the Pareto frontier of maximum savings under a maximum quality-risk ceiling.
4. **`breakdown_savings_by_task`** (`按任务类型拆解省费贡献`): Groups requests by task category (e.g., classification, extraction, coding, reasoning) to prioritize the safest, highest-ROI migration targets.

## CLI Usage / 命令行用法

```bash
python -m src.token_tier_audit --list-tools
python -m src.token_tier_audit --tool audit_routing_opportunities --args '{"logs":[{"request_id":"r1","task_type":"classify","complexity_score":0.18,"input_tokens":500,"output_tokens":40}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
