# Sprint Retro Facilitator Skill / 敏捷复盘主持技能包

Pure-Python 3.12 stdlib agile sprint retrospective facilitator covering Start/Stop/Continue and 4Ls clustering, dot-vote tallying, SMART action linting, and bilingual report rendering.
纯 Python 3.12 标准库实现的敏捷迭代复盘主持技能包。

- Homepage: <https://superai.fan/plugins/retro-facil-skill>
- License: MIT

## Features / 核心功能

- **Feedback Classification**: Groups raw notes into `Start/Stop/Continue` or `4Ls` (`liked`/`learned`/`lacked`/`longed_for`).
  **反馈自动归类**：支持 Start/Stop/Continue 与 4Ls 两种经典回顾框架。
- **Dot-Vote Tallying**: Tallies votes, checks per-person vote budgets, detects ties, and ranks discussion topics.
  **点票统计与防超投**：自动排序讨论优先级并标记平票项。
- **SMART Action Audit**: Validates owners, measurable outcomes, priorities, and ISO due dates (`YYYY-MM-DD`).
  **SMART 行动项审计**：确保改进项具体、可衡量、有责任人与截止日。
- **Health Summary**: Computes sentiment balance and action-item hygiene score (`A`-`D`).
  **复盘健康度汇总**：量化团队氛围与改进项质量。
- **Bilingual Report Export**: Renders a clean EN/ZH Markdown retrospective summary.
  **双语复盘报告导出**：生成规范中英文回顾文档。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_feedback` | Classify retro notes into Start/Stop/Continue or 4Ls buckets. |
| `tally_dot_votes` | Tally dot-votes with per-voter budget enforcement and tie flags. |
| `lint_smart_actions` | Validate retro action items against SMART ownership and date rules. |
| `compute_retro_health` | Compute positive/friction balance and action hygiene score. |
| `render_retro_report` | Render a crisp bilingual EN/ZH Markdown retro report. |

## CLI Usage / 命令行用法

```bash
python -m src.retro_facil_skill --list-tools
python -m src.retro_facil_skill --tool classify_feedback --args '{"format": "ssc", "notes": ["[start] Add PR checklist"]}'
```

## Python API Example / Python 调用示例

```python
from src.retro_facil_skill import handle_tool

out = handle_tool("lint_smart_actions", {"actions": [{"title": "Cut CI build time under 5m", "owner": "@ci-team", "due_date": "2027-01-20", "measure": "p95 < 5m"}]})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
