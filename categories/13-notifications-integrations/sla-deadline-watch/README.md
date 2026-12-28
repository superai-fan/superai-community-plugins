# SLA Deadline Watch / SLA 截止期限监控器

`superai-sla-deadline-watch` is a pure-Python 3.12 standard-library plugin for computing business-hours aware SLA deadlines (excluding weekends and holidays), classifying burn-rate risk tiers, and building milestone escalation schedules.

本插件基于纯 Python 3.12 标准库，提供考虑工作时间、周末与节假日排除的 SLA 截止期限计算、燃尽率风险分级以及里程碑升级通知计划生成功能。

## Features / 核心特性

- **Calculate Deadline (`calculate_deadline`)**: Adds SLA business minutes while respecting configurable work hours, working weekdays, UTC offset, and holiday dates.
- **Classify Burn Rate (`classify_burn_rate`)**: Evaluates elapsed vs. total SLA budget (and optional error consumption) into `healthy`, `watch`, `warning`, `critical`, or `breached`.
- **Escalation Schedule (`build_escalation_schedule`)**: Produces ordered milestone timestamps and owner tiers (e.g., 50%, 75%, 90%, 100%).

## CLI Usage / 命令行用法

```text
python -m src.sla_deadline_watch --list-tools
python -m src.sla_deadline_watch --tool classify_burn_rate --args '{"total_minutes":480,"elapsed_minutes":400}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
