# Model Cost Comparator / 多模型成本对比器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-model-cost-compare`
- **Category**: `用量与计费`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/model-cost-compare](https://superai.fan/plugins/model-cost-compare)

## Overview / 概述

**Model Cost Comparator** is a pure-Python 3.12 stdlib pricing simulator and Pareto analyzer for LLM workloads. Supply your own pricing table (input, output, cached read, reasoning tokens, and batch discount percentages) to rank models by cost and quality/latency trade-offs, estimate blended-routing savings, and generate sensitivity matrices.

**多模型成本对比器**是基于纯 Python 3.12 标准库的模型定价模拟与帕累托分析工具。支持自定义输入/输出/缓存读取/推理 Token 与批处理折扣价格表，输出帕累托前沿排序、混合路由节省估算以及缓存率/输出比敏感度矩阵。

## Features / 核心功能

- Configurable pricing tables (zero hardcoded vendor prices required).
- Full breakdown across uncached input, cached input, output, reasoning, and batch discounts.
- Non-dominated Pareto frontier ranking against quality score or latency.
- Blended traffic routing estimator comparing weighted splits against a single baseline model.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `compare_models` | Cost-rank candidate models across a workload and compute the Pareto frontier. |
| `simulate_blended_routing` | Estimate blended cost and savings vs a baseline model using traffic weights. |
| `sensitivity_matrix` | Map the lowest-cost model across cache-hit and output/input ratio grids. |

## CLI Usage / 命令行用法

```bash
python src/model_cost_compare.py --list-tools
python src/model_cost_compare.py --tool compare_models --args '{"models":[{"name":"fast","input_per_1m":0.5,"output_per_1m":1.5,"quality_score":80},{"name":"pro","input_per_1m":3.0,"output_per_1m":15.0,"quality_score":95}],"workload":{"input_tokens":100000,"output_tokens":20000}}'
```

## Python API Example / Python 调用示例

```python
from src.model_cost_compare import handle_tool

models = [
    {"name": "tier-small", "input_per_1m": 0.4, "output_per_1m": 1.2, "quality_score": 78},
    {"name": "tier-large", "input_per_1m": 3.0, "output_per_1m": 12.0, "quality_score": 94},
]
res = handle_tool("simulate_blended_routing", {
    "models": models,
    "workload": {"input_tokens": 500000, "output_tokens": 100000},
    "routes": {"tier-small": 0.75, "tier-large": 0.25},
    "baseline_model": "tier-large",
})
print(res["result"]["savings_pct"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
