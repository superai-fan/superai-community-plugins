# Roster Fairness Auditor / 轮班与审校公平性审计器

Pure-Python 3.12 stdlib auditor for rotation, on-call, and reviewer assignment fairness with Gini/Jain metrics, weekend/holiday equity, streak detection, and minimal swap suggestions.
纯 Python 3.12 标准库轮班、值班与审校分配公平性审计工具，支持基尼/Jain 公平指数、周末节假日均衡度、连续排班告警与最小调换建议。

- Homepage: <https://superai.fan/plugins/roster-fairness-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Gini & Jain Fairness Metrics**: Computes exact Gini coefficient (0 = perfect equity), Jain's fairness index, and min/max/spread summaries across team members.
  **基尼与 Jain 公平指标**：量化分配均衡度与成员间极差。
- **Weekend, Holiday & Streak Audits**: Tracks weekend/holiday burden distribution and flags consecutive-day assignment streaks exceeding `max_streak_days`.
  **周末假日与连续排班审查**：识别负担集中与超长连续指派风险。
- **Minimal Swap Recommendations**: Greedily proposes minimal reassignments from heaviest to lightest members with before/after Gini delta.
  **最小调换优化建议**：给出可直接落地的调换清单并展示优化前后基尼系数。
- **Markdown Report Export**: Generates clean fairness summary tables ready for team retrospectives.
  **Markdown 报告导出**：一键输出适合复盘分享的公平性报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_gini_fairness` | Compute Gini coefficient, Jain index, and per-member load counts. |
| `audit_roster_equity` | Full fairness audit covering Gini, weekends, holidays, streaks, and grade. |
| `detect_consecutive_streaks` | Identify members assigned beyond `max_streak_days` consecutively. |
| `suggest_minimal_swaps` | Recommend minimal reassignments to lower load Gini coefficient. |
| `render_fairness_markdown` | Render a Markdown roster fairness report table. |

## CLI Usage / 命令行用法

```bash
python -m src.roster_fairness_qa --list-tools
python -m src.roster_fairness_qa --tool compute_gini_fairness --args '{"assignments": [{"date": "2026-12-01", "assignee": "alice"}, {"date": "2026-12-02", "assignee": "bob"}]}'
```

## Python API Example / Python 调用示例

```python
from src.roster_fairness_qa import handle_tool

rows = [{"date": "2026-12-01", "assignee": "alice"}, {"date": "2026-12-02", "assignee": "bob"}]
out = handle_tool("compute_gini_fairness", {"assignments": rows})
print(out["ok"], out["result"]["gini"], out["result"]["jain_index"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
