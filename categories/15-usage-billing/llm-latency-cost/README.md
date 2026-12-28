# Cost-vs-Latency Pareto Frontier Analyzer / 模型成本与延迟帕累托前沿分析器

`superai-llm-latency-cost` is a pure Python stdlib MCP plugin for multi-objective LLM selection across blended token cost, TTFT/end-to-end latency, TPS throughput, and quality benchmarks, with standalone SVG Pareto scatter plots.

`superai-llm-latency-cost` 是一个纯 Python 标准库实现的 MCP 插件，用于综合混合单价、TTFT/总延迟、吞吐与质量基准求解帕累托最优模型，并生成零依赖 SVG 散点图。

## Tools / 工具列表

1. **`compute_pareto_models`** — Compute blended cost per 1M tokens, end-to-end latency for a target output length, and non-dominated Pareto-optimal models across cost, latency, and quality.
   - 计算混合单价与端到端延迟，并筛选成本-延迟-质量帕累托最优模型。
2. **`recommend_under_constraints`** — Select the best model meeting max cost, max TTFT/end-to-end latency, and min quality thresholds ranked by weighted utility.
   - 在最高单价、最大延迟与最低质量约束下推荐最优模型。
3. **`compare_e2e_latency`** — Estimate TTFT + decode latency breakdown across multiple output token budgets for candidate models.
   - 对比候选模型在不同输出长度下的首字延迟与解码总耗时。
4. **`render_pareto_svg`** — Render a crisp zero-CDN SVG scatter chart plotting cost (X) vs. latency (Y) with Pareto frontier polyline and model labels.
   - 生成独立零 CDN 的 SVG 成本-延迟散点图与帕累托前沿折线。

## CLI Usage / 命令行用法

```bash
python -m src.llm_latency_cost --list-tools

python -m src.llm_latency_cost --tool compute_pareto_models --args '{"models":[{"name":"fast","input_per_1m":0.3,"output_per_1m":1.2,"ttft_ms":180,"tps":140,"quality":0.82},{"name":"pro","input_per_1m":3.0,"output_per_1m":12.0,"ttft_ms":650,"tps":60,"quality":0.94}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided benchmark tables.
