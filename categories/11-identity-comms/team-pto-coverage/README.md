# Team PTO Coverage Analyzer / 休假重叠与技能覆盖分析器

Offline leave/PTO overlap and specialty-coverage analyzer built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线休假重叠与专业技能覆盖分析工具，零网络调用。

## Features / 核心特性

- **Daily staffing coverage / 每日在岗覆盖**: Computes headcount per skill and date against minimum staffing rules while respecting approved PTO ranges.
- **SPOF date detection / 单点风险识别**: Highlights days where only one qualified member remains for a critical skill or zero coverage occurs.
- **Conflict-free approval planning / 无冲突审批规划**: Orders pending leave requests by priority/submission date and approves only those keeping minimums intact.
- **Skill buffer scoring / 技能冗余度评估**: Computes bus-factor headroom per specialty across the roster.
- **Markdown report export / 覆盖报告导出**: Exports clean daily coverage and risk matrices in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_daily_coverage` | Compute per-date, per-skill active headcount and minimum staffing gaps. | 计算每日各技能在岗人数及最低编制缺口。 |
| `detect_spof_dates` | Flag single-point-of-failure (1 remaining) and uncovered (0) dates. | 标记单点风险（仅剩 1 人）与断档日期。 |
| `plan_pto_approvals` | Process pending PTO requests into approved vs deferred without breaches. | 在不突破底线前提下输出审批通过与延后方案。 |
| `compute_skill_buffer` | Evaluate roster redundancy and bus-factor buffer per skill. | 评估各技能的人员冗余度与巴士系数缓冲。 |
| `render_coverage_markdown` | Render a concise Markdown PTO coverage and SPOF report. | 输出简洁的 Markdown 休假覆盖与风险报告。 |

## CLI Usage / 命令行用法

```text
python src/team_pto_coverage.py --list-tools
python src/team_pto_coverage.py --tool compute_skill_buffer --args '{"roster":[{"name":"alice","skills":["db","api"]}],"min_coverage":{"db":1,"api":1}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "compute_skill_buffer",
    {"roster": [{"name": "alice", "skills": ["db", "api"]}], "min_coverage": {"db": 1, "api": 1}},
)
print(res["ok"], res["result"]["skills"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
