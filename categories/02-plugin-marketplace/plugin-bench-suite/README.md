# Plugin Benchmark Suite / 插件契约与性能基准套件

Pure-Python 3.12 stdlib offline `TOOL_SPEC` contract auditor, edge-case payload generator, latency percentile analyzer (`p50`/`p95`/`p99`), and scorecard builder.
纯 Python 3.12 标准库离线插件基准测试插件，提供工具规范审计、边界测试集生成、延迟分位统计与评分卡报告输出。

- Homepage: <https://superai.fan/plugins/plugin-bench-suite>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **TOOL_SPEC Completeness Audit**: Check tool names, uniqueness, descriptions, `inputSchema` types, `properties`/`required` alignment, and enum validity.
  **契约完整性审计**：检查工具名唯一性、描述完整性、`inputSchema` 类型及必填字段对齐情况。
- **Edge-Case & Fuzz Generator**: Generate deterministic boundary payloads (missing required, wrong type, empty values, min/max violations, invalid enums, extra properties).
  **边界用例生成**：自动构造缺失必填、类型错误、极值越界、非法枚举等确定性测试载荷。
- **Latency Percentiles & SLA**: Compute min, max, mean, stddev, `p50`, `p95`, `p99`, and ops/sec throughput with configurable SLA budgets.
  **延迟分位与 SLA**：计算调用延迟分布与吞吐量并判定 SLA 达标状态。
- **In-Process Benchmark & Scorecard**: Benchmark `handle_tool` dispatch directly via Python API (`benchmark_handler`) and render JSON/Markdown scorecards (`A`–`F`).
  **进程内基准与评分卡**：支持直接测量 `handle_tool` 调度延迟并生成结构化评分卡。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_tool_spec` | Audit a plugin `TOOL_SPEC` list for completeness and schema defects. |
| `generate_edge_cases` | Generate deterministic edge-case argument payloads from a tool's `inputSchema`. |
| `compute_latency_stats` | Compute `p50`, `p95`, `p99`, mean, stddev, throughput, and SLA check over samples. |
| `run_self_benchmark` | Benchmark this plugin's in-process `handle_tool` dispatch latency deterministically. |
| `render_scorecard` | Build a JSON and Markdown scorecard from spec audit, coverage, and latency results. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_bench_suite --list-tools
python -m src.plugin_bench_suite --tool compute_latency_stats --args '{"samples_ms": [0.4, 0.5, 0.6, 1.2, 0.5], "sla_p95_ms": 5.0}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_bench_suite import benchmark_handler, handle_tool, TOOL_SPEC

bench = benchmark_handler(handle_tool, [{"tool": "validate_tool_spec", "args": {"tool_spec": TOOL_SPEC}}], iterations=20)
print(bench["stats"]["p95_ms"], bench["error_rate"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
