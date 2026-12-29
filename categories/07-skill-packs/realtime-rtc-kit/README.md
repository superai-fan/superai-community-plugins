# Real-Time Sync & RTC Review Kit / 实时通信与 WebSocket/RTC 评审技能包

Offline real-time WebSocket, WebRTC, and SSE sync review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线实时通信与 WebSocket/WebRTC/SSE 评审技能包，零网络调用，覆盖断线重连抖动、心跳检测、序号断层补齐、慢消费背压策略及在线状态扇出带宽测算。

## Features / 核心特性
- **Reconnect & heartbeat auditor**: Flag missing jitter, missing timeouts, aggressive polling, and abrupt restart drops.
- **Gap recovery check**: Verify monotonic sequence IDs, replay buffer window, snapshot fallback, and idempotent client deduplication.
- **Backpressure & presence audit**: Validate per-client send-buffer caps, slow-consumer eviction/coalescing, presence throttling, and room fanout caps.
- **Fanout bandwidth estimator**: Compute outbound MB/s and hourly GB egress for pub/sub room fanout.
- **Markdown sign-off report**: Combine all sections into a clear real-time architecture review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_reconnect_heartbeat` | Audit ping/pong heartbeats, timeouts, backoff jitter, and graceful drain. |
| `audit_gap_recovery` | Audit sequence IDs, replay buffers, snapshot fallbacks, and client dedup. |
| `audit_backpressure_and_fanout` | Check slow-consumer buffer caps, eviction policies, and presence throttling. |
| `estimate_fanout_bandwidth` | Estimate outbound pub/sub fanout throughput (MB/s) and hourly GB. |
| `render_realtime_review` | Render a Markdown real-time WebSocket/WebRTC/SSE review report. |

## CLI Usage / 命令行用法
```text
python -m src.realtime_rtc_kit --list-tools
python -m src.realtime_rtc_kit --tool estimate_fanout_bandwidth --args '{"messages_per_sec":100,"avg_subscribers_per_msg":40,"avg_payload_bytes":512}'
```

## Python API / Python 调用示例
```python
from src.realtime_rtc_kit import handle_tool

res = handle_tool(
    "audit_reconnect_heartbeat",
    {"heartbeat_interval_sec": 20, "pong_timeout_sec": 10, "exponential_backoff": True, "random_jitter": True, "graceful_reconnect_hint": True},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
