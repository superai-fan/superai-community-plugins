# Budget-Aware Model Tier Routing Planner / 预算感知多档模型路由规划器

`superai-token-tier-router` is a pure Python stdlib MCP plugin for budget-aware LLM tier routing across `nano`, `mid`, and `flagship` tiers with complexity scoring, quality-floor enforcement, and Pareto cost/quality frontier analysis.

`superai-token-tier-router` 是一个纯 Python 标准库实现的 MCP 插件，用于按任务复杂度、质量底线和剩余预算进行多档模型路由规划，并输出帕累托成本-质量前沿与节省摘要。

## Tools / 工具列表

1. **`score_task_complexity`** — Score a request's complexity (`0..1`) from prompt length, reasoning depth, tool-call count, code/math signals, and strictness flags.
   - 综合上下文长度、推理深度、工具调用与代码/数学信号评估任务复杂度（`0..1`）。
2. **`route_request_batch`** — Route a batch of requests across `nano`, `mid`, and `flagship` tiers honoring quality floors and an optional total batch budget.
   - 在质量底线与批次预算约束下，将请求批量分配到轻量、中档或旗舰模型。
3. **`compute_pareto_frontier`** — Sweep routing threshold policies to build the cost-vs-quality Pareto frontier compared to an all-flagship baseline.
   - 扫描不同路由阈值组合，计算相对全旗舰基线的帕累托成本-质量前沿曲线。
4. **`generate_routing_policy`** — Produce a declarative tier-routing rule JSON mapping complexity bands and remaining budget ratios to target model tiers and fallback behavior.
   - 生成声明式路由策略 JSON，定义复杂度区间、预算水位与降级回退规则。

## CLI Usage / 命令行用法

```bash
python -m src.token_tier_router --list-tools

python -m src.token_tier_router --tool score_task_complexity --args '{"input_tokens":1200,"expected_output_tokens":400,"requires_code":true,"reasoning_steps":4}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes purely on caller-supplied request metadata and tier catalogs.
