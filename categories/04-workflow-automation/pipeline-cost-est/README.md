# Pipeline Cost Forecaster / 工作流成本预测与优化分析器

Pure-Python 3.12 stdlib automation workflow FinOps cost calculator covering compute, concurrency, retries, storage, hotspots, and budget gates.
纯 Python 3.12 标准库自动化工作流 FinOps 成本预测器，涵盖算力、并发、重试放大、存储开销、热点排序与预算门控。

- Homepage: <https://superai.fan/plugins/pipeline-cost-est>
- License: MIT

## Features / 核心功能

- **Run Cost Breakdown**: Models per-step duration, rate, parallelism, failure-driven retries, artifact storage, and API call fees into expected, p95, and worst-case totals.
  **单次成本拆解**：建模步骤时长、费率、并发、重试放大、制品存储与 API 调用费，输出期望/P95/最坏成本。
- **Monthly & Annual Forecast**: Extrapolates run volume with optional discounts into structured budget breakdowns.
  **月度/年度预测**：按每日运行次数与折扣率外推周期预算。
- **Pareto Cost Hotspots**: Identifies top steps driving 80% of spend and attaches actionable optimization tips.
  **帕累托热点定位**：识别贡献 80% 成本的关键步骤并给出降本建议。
- **Scenario Comparison & Budget Gate**: Compares baseline vs candidate plans and checks compliance against budget ceilings.
  **方案对比与预算门控**：量化优化方案降幅并判定预算达标状态。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_run_cost` | Compute expected, p95, and worst-case cost per workflow run. |
| `forecast_monthly_cost` | Extrapolate monthly and annual costs with volume and discounts. |
| `rank_cost_hotspots` | Rank steps by cost share and highlight Pareto 80% drivers. |
| `compare_scenarios` | Compare baseline vs optimization scenarios with savings deltas. |
| `check_budget_gate` | Gate forecasted monthly spend against budget and alert thresholds. |

## CLI Usage / 命令行用法

```bash
python -m src.pipeline_cost_est --list-tools
python -m src.pipeline_cost_est --tool estimate_run_cost --args '{"steps": [{"id": "build", "duration_sec": 120, "rate_per_min": 0.008}]}'
```

## Python API Example / Python 调用示例

```python
from src.pipeline_cost_est import handle_tool

steps = [{"id": "test", "duration_sec": 300, "rate_per_min": 0.016, "parallelism": 4, "failure_prob": 0.1, "max_retries": 2}]
out = handle_tool("estimate_run_cost", {"steps": steps})
print(out["ok"], out["result"]["expected_cost"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
