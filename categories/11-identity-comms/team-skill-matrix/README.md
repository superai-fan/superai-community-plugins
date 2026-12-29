# Team Skill Matrix Analyzer / 团队技能矩阵与巴士系数分析器

Offline team skills and bus-factor matrix analyzer built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线团队技能矩阵与巴士系数分析工具，零网络调用。

## Features / 核心特性

- **Proficiency depth scoring / 熟练度深度评估**: Classifies team members into levels `0` (none), `1` (shadow), `2` (backup), and `3` (primary/expert) per skill.
- **Bus-factor & SPOF detection / 单点风险检测**: Identifies critical skills with zero or one capable owner and computes overall team resilience score.
- **Cross-training pairing / 交叉培训结对**: Recommends high-impact mentor-to-learner pairings prioritizing critical single-owner skills.
- **Matrix revision diffing / 版本差异对比**: Tracks skill upgrades, departures, and newly introduced risk gaps across quarters.
- **Markdown export / 表格导出**: Generates clean team capability tables and action plans in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_skill_coverage` | Compute primary/backup counts and coverage health per skill. | 统计各技能主备人数与覆盖健康度。 |
| `detect_bus_factor_risks` | Flag SPOF and uncovered skills plus team bus-factor index. | 识别单点/缺口技能并计算团队巴士系数。 |
| `suggest_crosstraining_pairs` | Recommend mentor-learner pairings to lift vulnerable skills. | 为薄弱技能推荐导师与学员结对方案。 |
| `diff_skill_matrices` | Compare two skill matrix snapshots for gains and regressions. | 对比两版技能矩阵的提升与退化项。 |
| `render_matrix_markdown` | Export a Markdown skill coverage matrix and pairing plan. | 导出 Markdown 格式技能矩阵与培训计划。 |

## CLI Usage / 命令行用法

```text
python src/team_skill_matrix.py --list-tools
python src/team_skill_matrix.py --tool analyze_skill_coverage --args '{"matrix":{"alice":{"k8s":3,"sql":2},"bob":{"k8s":1,"sql":3}}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "detect_bus_factor_risks",
    {"matrix": {"alice": {"k8s": 3, "sql": 2}, "bob": {"k8s": 1, "sql": 3}}},
)
print(res["ok"], res["result"]["spof_skills"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
