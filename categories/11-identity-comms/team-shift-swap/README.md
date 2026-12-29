# Team Shift Swap Validator / 团队换班公平性与休息校验

Pure-Python 3.12 stdlib validator for on-call and support shift swaps, rest-gap compliance, consecutive-day fatigue, weekend/holiday equity, and timezone handoffs.
纯 Python 3.12 标准库值班与客服换班校验、休息间隔合规、连续排班疲劳、周末/节假日公平性与时区交接评估工具。

- Homepage: <https://superai.fan/plugins/team-shift-swap>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Rest-Gap & Fatigue Guardrails**: Flags overlapping double-bookings, rest intervals below `min_rest_hours`, and streaks exceeding `max_consecutive_days`.
  **休息间隔与疲劳保护**：识别班次重叠、休息不足与超长连续值班。
- **Swap Validation & PTO Checks**: Simulates two-way swaps and enforces PTO blackout windows before approval.
  **换班仿真与请假冲突**：推演双向换班并检测请假窗冲突。
- **Conflict-Free Swap Proposals**: Ranks eligible backup responders by lowest total hours and weekend shift burden.
  **无冲突替班推荐**：按工时与周末班次均衡度排序推荐替班候选人。
- **Timezone Handoff Comfort**: Evaluates local handoff hours across outgoing and incoming timezones using stdlib `zoneinfo`.
  **跨时区交接评估**：检查交接双方当地时刻是否处于合理时段。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_schedule_fairness` | Check overlaps, rest gaps, consecutive-day streaks, and equity. |
| `validate_shift_swap` | Validate a two-way shift swap against fatigue, rest, and PTO rules. |
| `propose_conflict_free_swaps` | Rank conflict-free candidate responders to cover a shift. |
| `compute_equity_report` | Compute hours, weekend, holiday, and CV equity metrics per responder. |
| `check_timezone_handoff` | Check local comfort hours at a cross-timezone shift handoff. |

## CLI Usage / 命令行用法

```bash
python -m src.team_shift_swap --list-tools
python -m src.team_shift_swap --tool check_timezone_handoff --args '{"shift_start": "2026-12-26T09:00:00Z", "shift_end": "2026-12-26T17:00:00Z", "from_tz": "UTC", "to_tz": "UTC+08:00"}'
```

## Python API Example / Python 调用示例

```python
from src.team_shift_swap import handle_tool

out = handle_tool(
    "compute_equity_report",
    {"shifts": [{"id": "s1", "responder": "alice", "start": "2026-12-26T09:00:00Z", "end": "2026-12-26T17:00:00Z"}]},
)
print(out["ok"], out["result"]["imbalance_cv"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
