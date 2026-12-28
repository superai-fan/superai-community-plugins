# Scheduled Maintenance Window & Notice Kit (`superai-maintenance-win-pub`)

Pure Python 3.12 standard-library toolkit for planning and announcing scheduled maintenance windows. Renders multi-timezone status banners, customer email notices, and RFC 5545 `.ics` invites; detects overlapping maintenance windows; and computes countdown reminder schedules.

基于 Python 3.12 纯标准库的计划维护窗口公告与时区通知套件，支持多时区公告横幅、客户邮件、ICS 日历导出、窗口重叠冲突检测及维护前倒计时提醒排期。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `publish_maintenance_notice` | Build multi-timezone banner, email copy, and RFC 5545 ICS invite for a maintenance window | 生成含多时区时间、状态横幅、邮件文案与 ICS 的维护公告 |
| `detect_window_overlaps` | Check planned maintenance windows for overlapping schedules on shared services | 检测共享服务上多个计划维护窗口之间的时间重叠冲突 |
| `build_countdown_schedule` | Generate pre-maintenance reminder milestones (e.g. 72h/24h/1h/start/end) | 生成维护前倒计时提醒节点时间表（如 72h/24h/1h/开始/结束） |
| `summarize_maintenance_calendar` | Summarize total planned downtime minutes per service across a calendar | 汇总各服务的计划维护总时长与高影响窗口统计 |

## CLI Usage / 命令行用法

```bash
python -m src.maintenance_win_pub --list-tools

python -m src.maintenance_win_pub --tool publish_maintenance_notice --args '{"window_id":"MW-2026-09","title":"Primary DB upgrade","services":["orders-api"],"start_at":"2026-07-12T02:00:00Z","end_at":"2026-07-12T03:30:00Z"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
