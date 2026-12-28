# Meeting Availability & Quorum / 跨时区会议与法定人数规划

Pure-Python 3.12 stdlib multi-attendee free/busy overlap solver, timezone slot converter, candidate scorer, and RSVP quorum evaluator.
纯 Python 3.12 标准库跨时区多人空闲时段求交、候选时段加权评分、时区换算与 RSVP 法定人数校验工具。

- Homepage: <https://superai.fan/plugins/meeting-rsvp-plan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Cross-Timezone Free/Busy Overlap**: Evaluates each attendee's busy intervals and local working hours using stdlib `zoneinfo` to propose ranked meeting windows.
  **跨时区空闲求交**：结合每位参会人的忙碌区间与当地工作时间，输出最优候选会议时段。
- **Required vs Optional Weighting**: Prioritizes required attendees and ranks slots with fewer off-hours conflicts higher.
  **必需/可选加权评分**：优先保障必需参会人可用并降低非工作时段干扰。
- **RSVP Quorum Evaluation**: Checks `accepted`, `tentative`, `declined`, and `needs_action` counts against configurable quorum policies.
  **法定人数校验**：核验必需参会人确认情况与整体出席门槛。
- **Interval Merging & Local Previews**: Merges overlapping busy blocks and formats candidate slots in every attendee's local timezone.
  **忙时合并与多时区预览**：自动合并重叠忙时并标识各时区是否处于办公时间。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `find_available_slots` | Find and rank optimal meeting slots across multi-timezone attendees. |
| `check_rsvp_quorum` | Evaluate RSVP responses against required/optional quorum rules. |
| `convert_slot_timezones` | Convert a meeting slot into local displays and working-hour flags. |
| `merge_busy_intervals` | Normalize and merge overlapping or adjacent busy time intervals. |
| `score_candidate_slots` | Score explicit candidate slots across attendee availability and comfort. |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_rsvp_plan --list-tools
python -m src.meeting_rsvp_plan --tool convert_slot_timezones --args '{"slot_start": "2026-12-26T14:00:00Z", "slot_end": "2026-12-26T14:30:00Z", "timezones": ["UTC"]}'
```

## Python API Example / Python 调用示例

```python
from src.meeting_rsvp_plan import handle_tool

out = handle_tool(
    "check_rsvp_quorum",
    {"attendees": [{"name": "Alice", "role": "required", "rsvp": "accepted"}, {"name": "Bob", "role": "optional", "rsvp": "declined"}]},
)
print(out["ok"], out["result"]["quorum_met"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
