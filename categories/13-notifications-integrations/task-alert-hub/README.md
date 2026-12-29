# Task Alert Hub / 任务告警路由中心

`superai-task-alert-hub` is a clean-room, pure-Python 3.12 standard-library plugin for routing task-completion alerts, suppressing low-priority events during quiet hours, escalating repeated failures, deduplicating/throttling noisy bursts, and formatting structured notification payloads.

本插件为纯 Python 3.12 标准库实现的任务完成告警路由工具，提供免打扰时段抑制、故障升级规则、去重限流窗口与结构化通知载荷格式化能力，不执行任何系统弹窗、声音播放或网络外发操作。

## Features / 核心特性

- **Alert Routing (`route_alert`)**: Applies dedup/throttle windows, quiet-hours suppression (supporting overnight spans like `22:00`–`07:00`), escalation overrides, and channel selection.
- **Severity Escalation (`evaluate_escalation`)**: Promotes severity (`info` -> `warning` -> `high` -> `critical`) based on retry counts, duration, and rule thresholds.
- **Payload Formatting (`format_payload`)**: Generates deterministic notification drafts for `json`, `markdown`, and `plain` outputs.

## Tool Specs / 工具清单

| Tool | Description |
| --- | --- |
| `route_alert` | Evaluate one alert against quiet hours, dedup history, and escalation rules. |
| `evaluate_escalation` | Compute escalated severity level and target channels from failure metrics. |
| `format_payload` | Render a formatted notification payload (`json`, `markdown`, or `plain`). |

## CLI Usage / 命令行用法

```text
python -m src.task_alert_hub --list-tools
python -m src.task_alert_hub --tool evaluate_escalation --args '{"severity":"warning","retry_count":3,"duration_seconds":900}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
