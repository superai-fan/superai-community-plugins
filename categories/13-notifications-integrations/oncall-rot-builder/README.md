# Fair On-Call Rotation & Override Planner (`superai-oncall-rot-builder`)

Pure Python 3.12 standard-library planner for sustainable, fair on-call rotations. Generates weekly, daily, or follow-the-sun schedules, applies holiday and OOO overrides, detects back-to-back or coverage conflicts, scores fairness equity, and exports RFC 5545 `.ics` calendars.

基于 Python 3.12 纯标准库的公平值班排班与调班冲突规划器，支持按周/按日/跨时区排班、休假替班覆盖、冲突检测、公平性评估与 ICS 日历导出。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_rotation_schedule` | Generate weekly, daily, or follow-the-sun shifts with primary/secondary layers | 生成含主备层级的按周/按日/跨时区值班排班表 |
| `apply_rotation_overrides` | Apply OOO/holiday overrides and detect unavailable or double-booked conflicts | 应用休假与节假日替班覆盖并检测排班冲突 |
| `score_rotation_fairness` | Compute shift hours, weekend counts, holiday weight, and equity score (0–100) | 统计值班时长、周末/节假日分布与公平性得分 |
| `export_rotation_ics` | Export a rotation schedule as a clean RFC 5545 VCALENDAR/VEVENT block | 将排班表导出为标准 RFC 5545 ICS 日历文本 |

## CLI Usage / 命令行用法

```bash
python -m src.oncall_rot_builder --list-tools

python -m src.oncall_rot_builder --tool generate_rotation_schedule --args '{"members":["alice","bob","carol","dave"],"start_date":"2026-07-06","weeks":4,"mode":"weekly"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
