# AI SaaS Unit Economics & Margin Modeler / AI 产品单位经济与毛利测算器

`superai-unit-econ-margin` is a pure Python stdlib MCP plugin for modeling AI SaaS unit economics: per-task and per-user COGS across prompt, completion, embedding, and tool calls; gross margin sensitivity across subscription plan tiers; and break-even pricing/usage caps.

`superai-unit-econ-margin` 是一个纯 Python 标准库实现的 MCP 插件，用于测算 AI SaaS 产品的单位经济模型：拆分 Prompt、Completion、Embedding 与工具调用成本，分析各套餐档位毛利敏感性并计算盈亏平衡定价与限额。

## Tools / 工具列表

1. **`calculate_task_cogs`** — Break down per-task and per-user monthly COGS across prompt tokens, completion tokens, cached tokens, embeddings, external tool calls, and infra overhead.
   - 拆分单任务与单用户月度成本（输入/输出 Token、缓存命中、向量嵌入、工具调用及基础设施分摊）。
2. **`evaluate_plan_margins`** — Evaluate gross profit, gross margin %, and power-user underwater risk across multiple subscription tiers (e.g., Free/Starter/Pro/Team).
   - 评估免费版、基础版、专业版与团队版等套餐的毛利润、毛利率以及重度用户倒挂风险。
3. **`run_margin_sensitivity`** — Sweep usage multiplier and token price change grids to show gross margin sensitivity and identify the tipping point where margin falls below target.
   - 生成用量倍增与 Token 单价波动的二维毛利敏感性矩阵，定位毛利跌破目标的临界点。
4. **`solve_breakeven_pricing`** — Compute minimum subscription price for a target gross margin, maximum safe monthly task cap at a fixed price, and LTV/CAC payback months.
   - 根据目标毛利率反推最低订阅定价、固定定价下的安全任务限额及回本周期（CAC Payback）。

## CLI Usage / 命令行用法

```bash
python -m src.unit_econ_margin --list-tools

python -m src.unit_econ_margin --tool solve_breakeven_pricing --args '{"monthly_user_cogs_usd":6.5,"target_margin_pct":70,"payment_fee_pct":2.9,"cac_usd":45}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All financial calculations run locally on caller-provided assumptions.
