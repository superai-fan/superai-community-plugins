# Multi-Source Incident Timeline Correlator (`superai-incident-timeline`)

Pure Python 3.12 standard-library incident forensics utility. Correlates deploy, alert, chat, and status-page logs into a single UTC chronology, calculates milestone intervals (deploy->alert, alert->mitigation, mitigation->resolve), and renders zero-CDN SVG and Markdown timelines.

基于 Python 3.12 纯标准库的多源故障时间线关联与里程碑还原器，支持归并发布、告警、协作与状态页日志，计算关键阶段耗时并输出零外部 CDN 的 SVG 与 Markdown 时间线。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `correlate_timeline_logs` | Merge and deduplicate deploy, alert, chat, and status logs chronologically | 合并去重发布、告警、会话与状态页多源日志并按 UTC 排序 |
| `extract_milestone_gaps` | Extract key lifecycle milestones and compute phase-to-phase durations | 提取故障关键里程碑并计算各阶段间隔分钟数 |
| `render_timeline_markdown` | Render a concise Markdown table summarizing the correlated timeline | 输出结构化多源故障时间线 Markdown 表格 |
| `render_timeline_svg` | Render a crisp standalone zero-CDN SVG horizontal timeline diagram | 生成独立零外部 CDN 的 SVG 横向故障时间线图 |

## CLI Usage / 命令行用法

```bash
python -m src.incident_timeline --list-tools

python -m src.incident_timeline --tool correlate_timeline_logs --args '{"logs":[{"source":"deploy","timestamp":"2026-06-29T10:00:00Z","message":"Released v3.1"},{"source":"alert","timestamp":"2026-06-29T10:05:00Z","message":"5xx spike detected"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
