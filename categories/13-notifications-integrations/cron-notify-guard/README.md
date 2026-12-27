# Scheduled Job Missed-Heartbeat Watchdog (`superai-cron-notify-guard`)

Pure Python 3.12 standard-library watchdog engine for scheduled cron jobs. Expands 5-field cron schedules, compares them against actual heartbeat logs to flag missed runs, late starts, failures, and overrun overlaps, and produces severity-ranked escalation alerts.

基于 Python 3.12 纯标准库的定时任务失联心跳与漏跑守卫引擎，支持五字段 Cron 计划展开、实际心跳比对、漏跑/延迟/失败/超时重叠检测及分级告警生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_expected_runs` | Expand a 5-field cron expression over a UTC window into expected timestamps | 在 UTC 时间窗内展开五字段 Cron 表达式的预期执行时间点 |
| `audit_job_heartbeats` | Match expected cron runs against actual heartbeats for missed, late, and overlapping runs | 核对预期执行与实际心跳日志，检测漏跑、延迟启动与重叠执行 |
| `build_escalation_alerts` | Convert watchdog anomalies into severity-classified escalation alert payloads | 将心跳异常转换为分级（SEV1–SEV3）升级告警载荷 |
| `summarize_job_reliability` | Compute schedule adherence, on-time %, failure rate, and avg runtime per job | 按任务汇总准点率、漏跑率、失败数与平均运行时长 |

## CLI Usage / 命令行用法

```bash
python -m src.cron_notify_guard --list-tools

python -m src.cron_notify_guard --tool compute_expected_runs --args '{"cron":"*/15 * * * *","window_start":"2026-06-29T10:00:00Z","window_end":"2026-06-29T11:00:00Z"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
