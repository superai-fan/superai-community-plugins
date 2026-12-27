# DB Performance Audit Skill / 数据库性能评审技能包

Pure-Python 3.12 stdlib database performance review checklist builder, SQL hygiene auditor, compliance scorer, and optimization action-plan generator.
纯 Python 3.12 标准库实现的数据库性能评审清单、SQL 卫生审计、合规评分与瓶颈优化行动计划技能包。

- Homepage: <https://superai.fan/plugins/db-perf-audit-skill>
- License: MIT

## Features / 核心功能

- **Engine-Aware Checklists**: Covers `indexing`, `n_plus_one`, `pagination`, `pooling`, `vacuum_bloat`, and `locking` tailored to PostgreSQL, MySQL, and SQLite.
  **引擎分级清单**：针对 PostgreSQL、MySQL、SQLite 生成六大域评审清单。
- **Query Hygiene Audit**: Flags `SELECT *`, unbounded reads, leading-wildcard `LIKE`, deep `OFFSET`, function-wrapped columns, `NOT IN (SELECT ...)`, and N+1 hints.
  **SQL 卫生度检查**：自动识别常见慢查询与反模式写法。
- **Compliance Scoring**: Computes domain and weighted overall scores (`A`-`D`) from `pass`/`partial`/`missing`/`na` states.
  **合规得分评估**：输出分域与加权总分及缺口列表。
- **Bottleneck Prioritizer**: Ranks issues by impact/effort ROI into `quick_wins`, `major_projects`, `fill_ins`, and `defer`.
  **瓶颈 ROI 排序**：按收益/投入比自动分组优化优先级。
- **Action Plan Export**: Renders a clean Markdown database optimization action plan.
  **行动计划导出**：生成可直接排期的 Markdown 优化计划文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_perf_checklist` | Build a DB performance review checklist for engine and workload. |
| `audit_query_hygiene` | Audit SQL queries for anti-patterns and score query hygiene. |
| `score_checklist_compliance` | Score checklist item statuses across all six domains. |
| `prioritize_bottlenecks` | Rank bottlenecks by ROI into quick wins and major projects. |
| `render_action_plan` | Export a Markdown database optimization action plan. |

## CLI Usage / 命令行用法

```bash
python -m src.db_perf_audit_skill --list-tools
python -m src.db_perf_audit_skill --tool audit_query_hygiene --args '{"queries": ["SELECT * FROM users;"]}'
```

## Python API Example / Python 调用示例

```python
from src.db_perf_audit_skill import handle_tool

out = handle_tool("build_perf_checklist", {"engine": "postgres", "workload": "oltp"})
print(out["ok"], out["result"]["total_items"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
