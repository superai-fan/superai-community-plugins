# Watermark & Window Simulator (`superai-stream-watermark`)

Pure-stdlib simulator for event-time watermarks, tumbling/sliding windows, allowed lateness, late-event drops, and trigger latency.

纯标准库事件时间水位线、滚动窗口、允许迟到时间、迟到丢弃与触发延迟仿真器。

## Features / 功能特性

- **Tumbling Window Simulation / 滚动窗口仿真**: Advances bounded-out-of-orderness watermarks and tracks window emission, late retractions, and dropped events.
- **Lateness Sweep / 迟到容忍扫描**: Compares drop rate vs trigger latency and active window state across allowed-lateness candidates.
- **Skew Analysis / 时钟偏斜分析**: Measures event-time vs processing-time drift quantiles and flags stalled watermarks.
- **Session Gap Windows / 会话窗口估算**: Groups events by inactivity gap threshold to inspect session counts and peak open windows.
- **Window Policy Audit / 窗口策略审计**: Flags missing late-data side outputs, excessive open-window retention, and zero out-of-orderness bounds.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_tumbling_windows` | Replay event/proc timestamps with watermark firing | 回放事件与处理时间戳模拟滚动窗口触发 |
| `sweep_allowed_lateness` | Compare drop rate vs buffer across lateness values | 对比不同允许迟到值的丢弃率与缓冲 |
| `analyze_time_skew` | Measure event-vs-processing skew and lag quantiles | 计算事件时间与处理时间偏斜分位 |
| `sim_session_windows` | Group stream events into inactivity-gap sessions | 按静默间隔将事件划分为会话窗口 |
| `audit_watermark_policy` | Audit watermark lag, lateness, and side-output rules | 审计水位线、迟到与侧输出策略 |

## CLI Usage / 命令行用法

```text
python -m src.stream_watermark --list-tools
python -m src.stream_watermark --tool sim_tumbling_windows --args '{"window_sec":60,"out_of_order_sec":10,"events":[{"event_ts":5,"proc_ts":6}]}'
```

## Python API Example / Python 调用示例

```python
from stream_watermark import handle_tool

events = [
    {"event_ts": 10, "proc_ts": 11},
    {"event_ts": 75, "proc_ts": 76},
    {"event_ts": 55, "proc_ts": 78},
]
print(handle_tool("sim_tumbling_windows", {"window_sec": 60, "out_of_order_sec": 10, "allowed_lateness_sec": 5, "events": events})["result"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
