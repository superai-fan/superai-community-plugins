# Async Standup & OKR Pulse Sync (`superai-standup-pulse-sync`)

Pure Python 3.12 standard-library toolkit for aggregating asynchronous standup check-ins, surfacing recurring blockers, scoring delivery risk, cross-linking tickets/OKRs, and producing weekly rollup reports.

基于 Python 3.12 纯标准库的异步站会与 OKR 进度同步工具，支持多人站会解析、重复阻塞识别、交付风险评分、工单/OKR 交叉关联及周报 Markdown 生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_standup_updates` | Parse structured or free-form bilingual standups and extract tickets/OKRs | 解析结构化或自由文本中英文站会并提取工单与 OKR |
| `detect_recurring_blockers` | Cluster blockers across members and dates to surface recurring risks | 按成员与日期聚类阻塞项，识别持续与跨人阻塞 |
| `score_team_velocity_and_risk` | Compute velocity, carry-over, mood, blocker density, and risk level | 计算交付速度、顺延率、阻塞密度与风险等级 |
| `generate_weekly_rollup` | Cross-link tickets/OKRs and build a weekly rollup Markdown report | 交叉关联工单与 OKR 并生成结构化周报汇总 |

## CLI Usage / 命令行用法

```bash
python -m src.standup_pulse_sync --list-tools

python -m src.standup_pulse_sync --tool parse_standup_updates --args '{"updates":[{"member":"alice","date":"2026-06-15","text":"Yesterday: Closed API-101 for O1-KR1\nToday: Work on API-102\nBlockers: Waiting for staging quota"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
