# Streaming Heavy-Hitters Top-K (`superai-stream-top-k`)

Pure-stdlib bounded-memory Heavy-Hitters analyzer using Space-Saving and Misra-Gries deterministic streaming sketches.

纯标准库有界内存流式高频重击者分析器，实现 Space-Saving 与 Misra-Gries 确定性草图算法。

## Features / 功能特性

- **Space-Saving Sketch / Space-Saving 算法**: Maintains `k` counters with upper/lower error bounds guaranteeing no true heavy hitter is missed.
- **Misra-Gries Summary / Misra-Gries 算法**: Tracks frequent keys with frequency guarantee `>= N / (k + 1)` using simple decrement eviction.
- **Accuracy Benchmark / 准确率对比**: Compares both bounded algorithms against exact counts (precision, recall, max absolute error).
- **Window Burst Detector / 突发检测**: Identifies keys spiking sharply between a baseline window and a current window.
- **Counter Sizing / 计数器容量规划**: Computes counter budget `k = ceil(1 / epsilon)` for target error tolerance and byte footprint.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `space_saving_topk` | Run Space-Saving heavy-hitters sketch | 运行 Space-Saving 高频重击者统计 |
| `misra_gries_topk` | Run Misra-Gries bounded-memory summary | 运行 Misra-Gries 有界内存摘要 |
| `compare_exact_vs_sketch` | Compare sketches vs exact counts on accuracy | 对比草图算法与精确统计的准确率 |
| `detect_burst_keys` | Detect keys surging between baseline and current | 检测基线与当前窗口间的突发热点键 |
| `size_sketch_counters` | Compute counter count and bytes for epsilon | 按误差容忍度计算计数器容量与内存 |

## CLI Usage / 命令行用法

```text
python -m src.stream_top_k --list-tools
python -m src.stream_top_k --tool space_saving_topk --args '{"items":["a","b","a","c","a"],"capacity":2}'
```

## Python API Example / Python 调用示例

```python
from stream_top_k import handle_tool

stream = ["api"] * 10 + ["search"] * 6 + ["login"] * 2 + [f"u{i}" for i in range(5)]
print(handle_tool("space_saving_topk", {"items": stream, "capacity": 3})["result"]["top_items"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
