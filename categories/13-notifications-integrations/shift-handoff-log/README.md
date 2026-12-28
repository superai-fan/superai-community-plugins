# Follow-the-Sun On-Call Handoff Builder (`superai-shift-handoff-log`)

Pure Python 3.12 standard-library toolkit for structured SRE/on-call shift handoffs. Compiles open incidents, pending alerts, expiring silences, and maintenance windows into ready-to-acknowledge handoff packets with continuity scoring.

基于 Python 3.12 纯标准库的跨班次值班交接日志生成器，自动汇总未关闭故障、待处理告警、即将到期静默与维护窗口，输出交接连续性评分与 Markdown 简报。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_handoff_packet` | Build a structured handoff packet with prioritized checklist items | 生成包含优先级确认清单的结构化值班交接包 |
| `detect_expiring_silences` | Flag silences and maintenance windows expiring during the incoming shift | 识别接班班次内即将到期的静默规则与维护窗口 |
| `score_handoff_continuity` | Score handoff completeness and risk readiness (`ready`/`caution`/`blocked`) | 评估交接完整度与风险连续性得分及准备度等级 |
| `render_handoff_markdown` | Render a bilingual-ready Markdown shift handoff briefing document | 输出结构化跨班次值班交接 Markdown 简报 |

## CLI Usage / 命令行用法

```bash
python -m src.shift_handoff_log --list-tools

python -m src.shift_handoff_log --tool render_handoff_markdown --args '{"team":"Payments SRE","outgoing":"alice","incoming":"bob","shift_start":"2026-06-22T08:00:00Z","shift_end":"2026-06-22T16:00:00Z","incidents":[{"id":"INC-1","title":"Webhook lag","severity":"SEV2","next_step":"Monitor queue drain"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
