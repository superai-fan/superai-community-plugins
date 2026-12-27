# cron-tz-scheduler

**Global Timezone Cron & Window Planner / 跨时区 Cron 与维护窗口规划器**

Pure Python 3.12 stdlib plugin powered by `zoneinfo` to parse and evaluate 5-field cron expressions across IANA timezones, detect DST spring-forward skipped runs and fall-back double runs, convert fire schedules across regional teams, and identify optimal global low-traffic maintenance windows.

纯 Python 3.12 标准库插件：基于 `zoneinfo` 解析并计算 5 字段 Cron 在 IANA 时区下的触发序列，检测夏令时跳时漏跑与回拨重跑风险，并计算多区域协同的全球低峰维护窗口。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `explain_cron_expression` | Parse a 5-field cron expression, validate field ranges, and return structured expanded sets + human summary. / 解析 5 字段 Cron 表达式，校验取值范围并输出展开集合与可读说明。 |
| `next_cron_runs` | Compute upcoming fire times in an IANA timezone with optional projection into additional viewer timezones. / 计算指定 IANA 时区下的未来触发时间，并映射至多个目标观测时区。 |
| `detect_dst_hazards` | Scan a date range to flag DST spring-forward nonexistent (skipped) times and fall-back ambiguous (double-run) times. / 扫描时间区间内的夏令时跳时漏跑与回拨重复触发隐患。 |
| `find_maintenance_windows` | Rank candidate UTC hours across regional business-hour profiles to locate global low-traffic maintenance windows. / 结合多区域工作时间画像评估 24 小时 UTC 槽位，推荐影响最小的全球维护窗口。 |

## CLI Usage / 命令行用法

```bash
python -m src.cron_tz_scheduler --list-tools

python -m src.cron_tz_scheduler --tool next_cron_runs --args '{"expression":"30 2 * * *","timezone":"America/New_York","start_iso":"2026-03-07T00:00:00Z","count":4,"display_timezones":["UTC","Asia/Shanghai"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
