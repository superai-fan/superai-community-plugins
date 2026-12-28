# Meeting Timezone Fairness Optimizer / 跨时区会议公平轮换优化器

Offline multi-region recurring-meeting timezone fairness optimizer built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线跨时区周期会议公平轮换优化工具，零网络调用。

## Features / 核心特性

- **Pain-curve slot scoring / 时段痛苦度评分**: Maps each attendee's local meeting hour to a transparent tier (`core`, `stretch`, `off_hours`, `graveyard`) with numeric pain scores.
- **Best single-slot search / 最优固定时段**: Evaluates all 24 UTC hours to minimize total pain while optionally respecting a max-pain ceiling.
- **Fair rotation builder / 公平轮换排期**: Generates multi-week rotating UTC slots so no region suffers chronic late-night meetings.
- **Equity auditing / 公平性审计**: Measures cumulative pain per region, max/min spread, and Gini equity coefficient.
- **Markdown rotation export / 排期导出**: Outputs clean weekly rotation calendars and attendee local times.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_meeting_slot` | Score a single UTC hour across all attendees' local timezones. | 评估单一 UTC 时段对各时区参会者的痛苦分。 |
| `find_best_single_slot` | Rank all 24 UTC hours to find the fairest fixed meeting slot. | 遍历 24 个 UTC 小时找出最公平固定时段。 |
| `build_rotation_schedule` | Generate a rotating multi-week schedule balancing regional burden. | 生成多周公平轮换排期以均衡跨区熬夜负担。 |
| `audit_pain_distribution` | Measure cumulative pain spread, chronic burden, and equity Gini. | 统计累计痛苦分布、长期熬夜风险与基尼系数。 |
| `render_fairness_markdown` | Export the rotation schedule and regional pain table as Markdown. | 导出 Markdown 格式轮换排期与公平性报告。 |

## CLI Usage / 命令行用法

```text
python src/ics_attendee_opt.py --list-tools
python src/ics_attendee_opt.py --tool find_best_single_slot --args '{"attendees":[{"name":"sf","tz_offset":-8},{"name":"berlin","tz_offset":1},{"name":"tokyo","tz_offset":9}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "build_rotation_schedule",
    {"attendees": [{"name": "sf", "tz_offset": -8}, {"name": "berlin", "tz_offset": 1}, {"name": "tokyo", "tz_offset": 9}], "weeks": 4},
)
print(res["ok"], len(res["result"]["schedule"]))
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
