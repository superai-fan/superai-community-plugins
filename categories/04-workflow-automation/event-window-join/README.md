# Stream Window Join Simulator / 流式时间窗口连接模拟器

Pure-Python 3.12 stdlib streaming temporal interval join simulator with watermark lag, late-event drop tracking, and state-memory sizing.
纯 Python 3.12 标准库流式时间区间连接模拟器，支持水位线滞后、迟到丢弃统计、乱序评估与状态内存估算。

- Homepage: <https://superai.fan/plugins/event-window-join>
- License: MIT

## Features / 核心功能

- **Inner & Left Interval Joins**: Joins two keyed streams where `left.t + lower_ms <= right.t <= left.t + upper_ms` under watermark eviction.
  **内连接与左连接**：在水位线淘汰机制下执行按键时间区间连接。
- **Late-Event Diagnostics**: Measures out-of-orderness lag and recommends watermark settings covering p99 skew.
  **迟到事件诊断**：统计乱序延迟并推荐覆盖 P99 的水位线滞后值。
- **State-Memory Estimation**: Computes peak buffered rows and RAM footprint across join window and watermark spans.
  **状态内存测算**：计算窗口与水位线共同决定的峰值缓冲行数与内存开销。
- **Watermark Tradeoff & Config Audit**: Sweeps lag values to balance completeness against memory and flags unbounded join risks.
  **水位线权衡与配置审计**：对比不同滞后参数下的丢弃率与内存占用。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `join_streams` | Execute inner or left temporal interval join with watermark lag. |
| `detect_late_events` | Detect out-of-order late events and recommend watermark lag. |
| `estimate_state_memory` | Estimate buffered entries and memory MB for a window join. |
| `sweep_watermark_tradeoff` | Compare late-drop rate vs memory across watermark lag values. |
| `audit_join_config` | Audit join configuration for state blowup or watermark gaps. |

## CLI Usage / 命令行用法

```bash
python -m src.event_window_join --list-tools
python -m src.event_window_join --tool estimate_state_memory --args '{"left_rps": 200, "right_rps": 300, "window_span_ms": 5000, "watermark_lag_ms": 1000}'
```

## Python API Example / Python 调用示例

```python
from src.event_window_join import handle_tool

left = [{"key": "u1", "t_ms": 100, "id": "l1"}]
right = [{"key": "u1", "t_ms": 250, "id": "r1"}]
out = handle_tool("join_streams", {"left_events": left, "right_events": right, "lower_ms": 0, "upper_ms": 500})
print(out["ok"], out["result"]["matched_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
