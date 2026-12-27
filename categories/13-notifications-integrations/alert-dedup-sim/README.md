# Alert Storm Aggregation & Cooldown Sim / 告警风暴聚合窗口与冷却抑制模拟器

`superai-alert-dedup-sim` is a pure Python 3.12 stdlib MCP plugin that replays alert burst streams offline to compare window-grouping, cooldown suppression, and repeat-notify intervals.

`superai-alert-dedup-sim` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于离线模拟告警风暴的聚合等待窗口、冷却期抑制与重复提醒策略。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `simulate_dedup_policy` | Replays timestamped alerts through group-wait, cooldown, and re-notify policies and reports emitted pages. |
| `compare_dedup_policies` | Benchmarks multiple policy presets side by side on page reduction % and average batching delay. |
| `detect_alert_storms` | Identifies peak burst intervals exceeding a per-minute alert threshold. |
| `render_dedup_report_md` | Generates a Markdown summary comparing storm suppression policies. |

## CLI Usage / 命令行用法

```bash
python -m src.alert_dedup_sim --list-tools
python -m src.alert_dedup_sim --tool simulate_dedup_policy --args '{"alerts":[{"id":"a1","group":"api-5xx","ts_seconds":0},{"id":"a2","group":"api-5xx","ts_seconds":20}],"group_wait_seconds":30,"cooldown_seconds":300}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
