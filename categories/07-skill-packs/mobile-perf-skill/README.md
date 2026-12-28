# Mobile Performance & Battery Review Skill / 移动端性能与耗电评审技能包

Offline mobile performance and battery review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线移动端性能与耗电评审技能包，零网络调用，覆盖冷启动预算、帧率掉帧、内存水位、后台同步批处理与离线容灾检查。

## Features / 核心特性
- **Startup budget auditor**: Evaluate cold/warm start durations and catch blocking main-thread initialization phases.
- **Frame pacing & memory check**: Score p95 frame render times vs 60Hz/120Hz budgets, jank rate, peak memory utilization, and leak counts.
- **Battery & background sync audit**: Flag excessive wakeups, unbatched background jobs, missing exponential backoff, and aggressive location accuracy.
- **Offline resilience checklist**: Verify local caching, durable write queues, conflict resolution, compression, and metered-network guards.
- **Markdown sign-off report**: Combine all checks into a release-readiness review with `PASS` / `CONDITIONAL` / `BLOCKED` gate status.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_startup_budget` | Check cold/warm start ms and flag heavy or blocking main-thread init phases. |
| `audit_frame_and_memory` | Evaluate frame pacing vs 60Hz/120Hz target, jank rate, memory footprint, and leaks. |
| `audit_battery_background` | Audit background sync batching, wakeups/hour, backoff, and radio/location usage. |
| `audit_offline_resilience` | Verify offline cache, write queueing, conflict strategy, and payload compression. |
| `render_mobile_perf_report` | Render a Markdown mobile performance and battery review report. |

## CLI Usage / 命令行用法
```text
python -m src.mobile_perf_skill --list-tools
python -m src.mobile_perf_skill --tool audit_startup_budget --args '{"cold_start_ms":1400,"warm_start_ms":350}'
```

## Python API / Python 调用示例
```python
from src.mobile_perf_skill import handle_tool

res = handle_tool(
    "audit_frame_and_memory",
    {"target_hz": 60, "p95_frame_ms": 14.2, "jank_pct": 1.1, "peak_memory_mb": 210, "memory_budget_mb": 300},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
