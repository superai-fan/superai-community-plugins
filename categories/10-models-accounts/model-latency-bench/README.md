# Model Latency Bench / 大模型延迟与吞吐基准评测器

**ID:** `superai-model-latency-bench`  
**Category:** 模型与账号接入  
**Execution Mode:** `hybrid`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Model Latency Bench evaluates LLM endpoints from raw timing samples or a caller-provided Python runner. It computes TTFT, end-to-end latency percentiles (p50/p95/p99), decode/total TPS, reliability rates, composite rankings, SLA compliance reports, and clean Markdown comparison tables using only Python 3.12 stdlib.

大模型延迟与吞吐基准评测器可从采样记录或可插拔运行器出发，计算首字延迟（TTFT）、端到端 p50/p95/p99 分位值、总吞吐与解码 TPS、可靠性、综合排名、SLA 达标报告与 Markdown 对比表。

## Features / 核心特性

- **Exact percentiles / 精确分位数**: Linear-interpolated p50, p95, p99 plus min, max, mean, and population stddev for TTFT and total latency.
- **Throughput metrics / 吞吐量指标**: Reports both end-to-end TPS and decode-only TPS (excluding TTFT).
- **Weighted ranking & Markdown / 综合评分与对比表**: Generates customizable weighted scores and ready-to-share Markdown comparison tables.
- **SLA evaluation / SLA 合规评估**: Checks TTFT p95, total latency p99, minimum TPS, and minimum success rate thresholds.
- **Pluggable runner / 可插拔运行器**: Use `benchmark_with_runner` in Python without introducing any network dependency.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `benchmark_samples` | Compute TTFT, latency percentiles, TPS, reliability, and composite ranking from sample records. |
| `compare_models` | Produce benchmark ranking, category winners, and a Markdown comparison table. |
| `evaluate_sla` | Validate benchmarked models against SLA threshold constraints. |

## CLI Usage / 命令行用法

```text
python src/model_latency_bench.py --list-tools
python src/model_latency_bench.py --tool compare_models --args '{"samples":[{"model":"alpha","ttft_ms":180,"total_ms":900,"output_tokens":72,"ok":true},{"model":"beta","ttft_ms":320,"total_ms":1200,"output_tokens":60,"ok":true}]}'
```

## Python API Example / Python 调用示例

```python
from src.model_latency_bench import handle_tool

report = handle_tool(
    "compare_models",
    {
        "samples": [
            {"model": "alpha", "ttft_ms": 180, "total_ms": 900, "output_tokens": 72, "ok": True},
            {"model": "beta", "ttft_ms": 340, "total_ms": 1100, "output_tokens": 55, "ok": True},
        ]
    },
)
assert report["ok"] is True
print(report["result"]["markdown"])
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
