# Notification Batching & Quiet-Hour Optimizer (`superai-digest-schedule-op`)

Pure Python 3.12 standard-library optimizer for reducing notification interruption fatigue. Groups non-critical notifications into user-local digest windows, respects quiet hours with urgency bypass rules, and simulates daily delivery-volume caps.

基于 Python 3.12 纯标准库的通知聚合发送与免打扰时段优化器，支持按用户时区与免打扰策略聚合摘要、紧急通知透传以及每日频控上限仿真。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `schedule_digest_batches` | Route notifications into immediate sends or next local digest window honoring quiet hours | 按接收者免打扰时段与摘要窗口路由通知为即时发送或定时聚合 |
| `simulate_volume_caps` | Enforce per-user daily notification caps with priority preservation and overflow summary | 模拟每用户每日投递频控上限并统计高优保留与溢出摘要 |
| `evaluate_quiet_hour_coverage` | Check quiet-hour interruption counts and bypassed critical alerts across users | 统计各用户免打扰时段打扰次数与紧急透传比例 |
| `recommend_digest_cadence` | Suggest optimal digest schedule cadence from notification arrival patterns | 根据通知到达频率与打扰率推荐最佳聚合发送周期 |

## CLI Usage / 命令行用法

```bash
python -m src.digest_schedule_op --list-tools

python -m src.digest_schedule_op --tool schedule_digest_batches --args '{"notifications":[{"id":"n1","user":"alice","timestamp":"2026-06-28T23:30:00Z","urgency":"normal","title":"PR merged"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
