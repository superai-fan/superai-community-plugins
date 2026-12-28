# OKR Check-in Miner / OKR周报进展提取器

Pure Python 3.12 stdlib extractor for team OKR weekly check-ins. Parses bilingual EN/ZH KR progress values, deltas, 0-1 confidence ratings, blockers, and help asks, then rolls them up into Red/Yellow/Green (RAG) health summaries.

纯 Python 3.12 标准库实现的团队 OKR 周报进展提取工具。解析双语关键结果（KR）进度与增量、0-1 信心指数、阻塞项与求助事项，并自动汇总红黄绿（RAG）健康度。

## Features / 功能特性

- **Check-in Parsing / 周报结构化解析**: Extracts KR identifiers, percentage progress, `+x%`/`-x%` deltas, and confidence scores (`0.7`, `7/10`, `70%`).
- **Blockers & Asks Mining / 阻塞与求助提取**: Captures bilingual blocker statements and explicit asks/needs targeting other teams.
- **Confidence Delta Tracking / 信心变化追踪**: Compares previous vs current check-in rounds to flag slipping KRs and sharp confidence drops.
- **RAG Health Rollup / 红黄绿汇总**: Classifies each KR and overall objective as green, yellow, or red with at-risk spotlighting.
- **Report Rendering / 报告生成**: Outputs Markdown check-in tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `parse_checkin_entries` | Extract KR IDs, progress %, deltas, confidence, and blockers / 解析 KR 进度、信心指数与阻塞项 |
| `extract_blockers_and_asks` | Collect blockers and cross-team asks from check-in text / 提取阻塞项与求助请求 |
| `compute_checkin_deltas` | Compare previous vs current KR check-ins for slips / 对比前后两轮进度与信心变化 |
| `rollup_rag_health` | Roll up Red/Yellow/Green health across KRs / 汇总红黄绿健康度评级 |
| `render_okr_report` | Render Markdown or JSON OKR weekly summary / 输出 Markdown 或 JSON 汇总报告 |

## CLI Usage / 命令行用法

```bash
python -m src.okr_checkin_miner --list-tools
python -m src.okr_checkin_miner --tool parse_checkin_entries --args '{"updates":[{"owner":"Alice","text":"KR1: 65% (+15%), confidence 0.8. No blockers."}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "rollup_rag_health",
    {
        "updates": [
            {"owner": "Alice", "text": "KR1: 75% (+10%), confidence 0.8."},
            {"owner": "Bob", "text": "KR2: 20% (+0%), confidence 0.3. Blocked by vendor review."},
        ]
    },
)
print(out["result"]["overall_rag"], out["result"]["rag_counts"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
