# Plugin Release Calendar / 插件发版日历规划器

Plugin release-cadence and freeze-window calendar planner. Pure Python 3.12 standard library, zero network calls.

插件发版节奏与封板窗口日历规划工具，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Schedule plugin releases into recurring batch train slots while skipping blackout dates and respecting per-train caps.
- Detect freeze-window conflicts, weekend holds, and insufficient lead time on proposed release dates.
- Measure SemVer release velocity (major/minor/patch mix, mean and median release interval, stability ratio).
- Balance maintenance backlog items across upcoming trains by severity, age, and slot capacity.
- Render structured Markdown release calendar reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `schedule_release_trains` | Assign candidate plugin releases to non-frozen batch train slots. | 为候选插件分配避开封板期的批次火车排期。 |
| `detect_freeze_conflicts` | Flag proposed releases overlapping freeze windows or weekends. | 检测计划发版日期与封板窗口或周末的冲突。 |
| `compute_semver_velocity` | Summarize SemVer bump mix and release cadence metrics. | 统计 SemVer 变更分布与发版周期指标。 |
| `balance_maintenance_backlog` | Prioritize and pack backlog items into train capacity budgets. | 按严重度与账龄将维护积压均衡填入火车容量。 |
| `render_release_calendar` | Render a Markdown release calendar and conflict summary. | 输出 Markdown 格式的发版日历与冲突汇总报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_release_cal --list-tools
python -m src.plugin_release_cal --tool compute_semver_velocity --args '{"history": [{"plugin_id": "demo", "version": "1.0.0", "date": "2026-09-01"}, {"plugin_id": "demo", "version": "1.1.0", "date": "2026-10-01"}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_release_cal import handle_tool

result = handle_tool(
    "detect_freeze_conflicts",
    {
        "proposals": [{"plugin_id": "demo-a", "date": "2026-12-25", "bump": "minor"}],
        "blackouts": [{"name": "Year-End Freeze", "start": "2026-12-24", "end": "2026-12-31"}],
    },
)
print(result["ok"], result["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
