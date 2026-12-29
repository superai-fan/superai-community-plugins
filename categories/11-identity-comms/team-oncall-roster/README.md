# Team On-Call Roster / 团队值班排班与升级链

Timezone-aware on-call rotation generator with holiday overrides, shift swap resolution, escalation chain construction, and Markdown/ICS calendar export.

支持时区的团队值班轮班排班器，内置节假日覆盖、换班与疲劳预警、多级升级链生成以及 Markdown / RFC-5545 ICS 日历导出。

## Features / 核心特性

- **Rotating Schedules**: Generates `daily` or `weekly` shifts with ISO-8601 timezone-aware timestamps (supports `UTC`, fixed offsets like `+08:00`, common zones, and `zoneinfo` when available).
- **Overrides & Swaps**: Applies holiday reassignments and explicit shift swaps with audit history and back-to-back fatigue warnings.
- **Escalation Chains**: Builds tiered L1/L2/L3 escalation policies with configurable acknowledgment timeouts and fallback owners.
- **Roster Exporters**: Renders schedules as readable Markdown tables or RFC-5545 `.ics` calendar feeds.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `generate_oncall_schedule` | Generate a timezone-aware daily or weekly rotating on-call schedule. |
| `resolve_swaps_and_overrides` | Apply holiday overrides and swaps to a schedule with audit logs and fatigue warnings. |
| `build_escalation_chain` | Build an L1/L2/L3 escalation chain for a shift index or ISO timestamp. |
| `export_roster` | Export an on-call schedule to Markdown or RFC-5545 ICS format. |

## CLI Usage / 命令行用法

```bash
python -m src.team_oncall_roster --list-tools
python -m src.team_oncall_roster --tool generate_oncall_schedule --args '{"members":["alice","bob"],"start_date":"2026-01-05","cadence":"weekly","shift_count":4,"timezone":"Asia/Shanghai"}'
```

## Python API Example

```python
from src import handle_tool

sched = handle_tool(
    "generate_oncall_schedule",
    {
        "members": [{"name": "Alice", "handle": "alice"}, {"name": "Bob", "handle": "bob"}],
        "start_date": "2026-01-05",
        "cadence": "weekly",
        "shift_count": 2,
        "timezone": "+08:00",
    },
)
assert sched["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/team-oncall-roster
- Community: https://github.com/superai-fan
- License: MIT
