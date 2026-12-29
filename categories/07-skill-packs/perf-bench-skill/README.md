# Benchmark & Load-Testing Review Skill / 基准测试与压测方法评审技能包

Offline micro-benchmark and load-testing methodology review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线基准测试与压测方法论评审技能包，零网络调用，覆盖预热控制、方差与离群值分析、开环/闭环发压审计、真实流量配比与性能回归门禁。

## Features / 核心特性
- **Methodology auditor**: Flag missing warm-ups, closed-loop coordinated-omission bias, synthetic-only hot-cache inputs, and unisolated runners.
- **Latency variance analyzer**: Compute mean, median, p95, p99, IQR, CV%, and outlier count from raw timing arrays.
- **Regression gate evaluator**: Compare baseline vs candidate p50/p95/p99 and throughput deltas with configurable thresholds.
- **Tailored checklist**: Emit checklists for `micro_benchmark` or `service_load_test` runs.
- **Markdown sign-off report**: Combine methodology, variance, and regression results into a concise report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_benchmark_design` | Audit warm-up, generator mode, coordinated-omission guard, traffic mix, and isolation. |
| `analyze_latency_variance` | Compute quantiles, IQR, CV%, and outlier ratios from raw sample timings. |
| `evaluate_regression_gate` | Compare baseline vs candidate latency and throughput against regression caps. |
| `build_load_test_checklist` | Generate a tailored micro-benchmark or service load-test checklist. |
| `render_bench_review` | Render a Markdown benchmark methodology review report. |

## CLI Usage / 命令行用法
```text
python -m src.perf_bench_skill --list-tools
python -m src.perf_bench_skill --tool analyze_latency_variance --args '{"samples":[10,11,12,11,13,12,14,11,12,15]}'
```

## Python API / Python 调用示例
```python
from src.perf_bench_skill import handle_tool

res = handle_tool(
    "evaluate_regression_gate",
    {"baseline": {"p95_ms": 40, "throughput_rps": 1000}, "candidate": {"p95_ms": 42, "throughput_rps": 990}},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
