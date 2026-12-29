# Turn Latency Stats / 流式对话延迟分析器

Pure-Python 3.12 stdlib streaming chat/LLM latency, throughput, stall/jitter, and SLA telemetry analyzer.
纯 Python 3.12 标准库流式对话延迟、吞吐、卡顿抖动与 SLA 遥测分析插件。

- Homepage: <https://superai.fan/plugins/turn-latency-stats>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **TTFT, TPOT/ITL & Throughput**: Computes time-to-first-token, time-per-output-token / inter-token latency, total duration, and tokens/sec across runs.
  **首字与生成延迟指标**：计算 TTFT、TPOT/ITL、总耗时及吞吐速率。
- **Percentiles & SLA Gates**: Produces `p50`/`p90`/`p95`/`p99`, mean, min, max, and SLA breach counts against configurable TTFT and TPOT ceilings.
  **分位数与 SLA 校验**：输出多档分位统计及超出阈值的样本数量。
- **Stall & Jitter Detection**: Identifies mid-stream pauses exceeding threshold and computes inter-token jitter (standard deviation & CV).
  **卡顿与抖动检测**：识别流式输出停顿间隙并衡量帧间隔抖动。
- **Endpoint Comparison & Report**: Compares baseline vs candidate endpoint telemetry and renders Markdown or JSON reports.
  **双端点对比与报告**：对比两个模型运行表现并输出 Markdown 或 JSON 报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_turn_metrics` | Compute TTFT, TPOT, throughput, and total time for a single turn's token events. |
| `summarize_latency_run` | Aggregate p50/p90/p95/p99, mean, std, and SLA breaches across multiple turns. |
| `detect_stream_stalls` | Detect mid-stream stalls and calculate inter-token jitter metrics. |
| `compare_endpoint_runs` | Compare baseline vs candidate endpoint telemetry with relative deltas. |
| `render_latency_report` | Format run summaries or endpoint comparisons as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.turn_latency_stats --list-tools
python -m src.turn_latency_stats --tool compute_turn_metrics --args '{"request_start_ms": 0, "chunk_times_ms": [240, 270, 300, 335], "output_tokens": 20}'
```

## Python API Example / Python 调用示例

```python
from src.turn_latency_stats import handle_tool

out = handle_tool(
    "summarize_latency_run",
    {
        "samples": [
            {"ttft_ms": 220, "tpot_ms": 18, "tokens_per_sec": 55.0},
            {"ttft_ms": 310, "tpot_ms": 22, "tokens_per_sec": 45.0},
        ],
        "sla": {"max_ttft_ms": 500, "max_tpot_ms": 35},
    },
)
print(out["ok"], out["result"]["ttft"]["p95_ms"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
