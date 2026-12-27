# Alert Correlation & Fatigue Reducer (`superai-alert-noise-reducer`)

Pure Python 3.12 standard-library engine for reducing on-call alert fatigue. Deduplicates bursts, suppresses flapping alerts, evaluates maintenance silences, correlates alert storms into probable root-cause groups, and produces a noisy-rule leaderboard.

基于 Python 3.12 纯标准库的告警降噪与根因聚合引擎，支持重复告警去重、抖动抑制、维护窗口静默、时间窗口根因聚合以及高噪规则排行榜。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `suppress_flapping_and_duplicates` | Deduplicate repeat alerts and suppress flapping state-transition rules | 合并重复告警并抑制短时间反复抖动的规则 |
| `apply_maintenance_silences` | Silence alerts matching active maintenance windows and label matchers | 按维护时间窗与标签匹配器执行告警静默过滤 |
| `correlate_alert_storms` | Group alerts by time window and service/region topology to rank root causes | 按时间窗与服务/区域关联告警风暴并排序疑似根因 |
| `rank_noisy_rules` | Build a noisy-rule leaderboard with concrete tuning recommendations | 输出高噪规则排行榜与可执行的阈值/路由调优建议 |

## CLI Usage / 命令行用法

```bash
python -m src.alert_noise_reducer --list-tools

python -m src.alert_noise_reducer --tool rank_noisy_rules --args '{"alerts":[{"rule":"high_cpu","service":"worker","timestamp":"2026-06-20T10:00:00Z","severity":"warning","status":"firing","actionable":false}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
