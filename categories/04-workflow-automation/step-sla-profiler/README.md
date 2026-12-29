# Workflow Step SLA Profiler / 工作流步骤延迟与瓶颈剖析器

Pure-Python 3.12 stdlib multi-step workflow latency profiler with percentile breakdowns, straggler detection, Amdahl speedup bounds, and regression diffs.
纯 Python 3.12 标准库多步骤工作流延迟剖析器，提供分位数统计、拖尾瓶颈识别、阿姆达尔加速比上限与回归对比。

- Homepage: <https://superai.fan/plugins/step-sla-profiler>
- License: MIT

## Features / 核心功能

- **Step Percentile Profiling**: Computes `mean`, `min`, `p50`, `p95`, `p99`, `max`, `tail_ratio`, and total time share for every workflow step.
  **步骤分位数剖析**：计算每步均值、最值、P50/P95/P99、尾偏比及总耗时占比。
- **Tail-Latency Straggler Detection**: Flags steps breaching high `p99/p50` tail ratios or explicit SLA budgets.
  **尾延迟拖尾识别**：定位高尾偏比与超预算瓶颈步骤。
- **Amdahl Speedup Bounds**: Splits serial vs parallel step durations to project theoretical speedup across worker counts.
  **阿姆达尔加速上限**：拆解串并行占比并测算不同并发度下的理论加速比。
- **Profile Regression Diff**: Compares baseline vs candidate runs to highlight p95/p99 improvements and regressions.
  **性能回归对比**：量化版本间各步骤延迟增减与整体改善幅度。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `profile_step_latencies` | Compute percentile stats and share of total time per step. |
| `find_stragglers` | Flag tail-latency stragglers and SLA-budget violators. |
| `analyze_amdahl_bounds` | Compute serial fraction and Amdahl speedup across worker counts. |
| `check_workflow_sla` | Validate end-to-end durations against p50/p95/p99 SLA budgets. |
| `compare_profiles` | Diff baseline vs candidate step latency profiles. |

## CLI Usage / 命令行用法

```bash
python -m src.step_sla_profiler --list-tools
python -m src.step_sla_profiler --tool analyze_amdahl_bounds --args '{"steps": [{"id": "prep", "duration_ms": 200, "parallelizable": false}, {"id": "map", "duration_ms": 800, "parallelizable": true}]}'
```

## Python API Example / Python 调用示例

```python
from src.step_sla_profiler import handle_tool

samples = {"fetch": [100, 110, 105, 420], "parse": [20, 22, 21, 25]}
out = handle_tool("profile_step_latencies", {"step_durations": samples})
print(out["ok"], out["result"]["steps"][0]["p95_ms"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
