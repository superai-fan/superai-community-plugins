# SQL Window Function Linter / SQL 窗口函数与排序索引审计器

Pure-Python 3.12 stdlib offline analyzer for SQL `OVER (...)` window functions, framing traps, sort consolidation, and index alignment.
纯 Python 3.12 标准库离线 SQL 窗口函数解析、框架陷阱检测、冗余排序识别与索引对齐推荐插件。

- Homepage: <https://superai.fan/plugins/sql-window-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Window Specification Parser**: Parses `FUNC(...) OVER (PARTITION BY ... ORDER BY ... ROWS/RANGE/GROUPS ...)` specifications including named `WINDOW` specs.
  **窗口规范解析**：提取函数名、`PARTITION BY`、`ORDER BY` 与窗口框架子句。
- **Semantic & Performance Lint (`WN001`–`WN006`)**: Flags missing `ORDER BY` on ranking/offset functions (`ROW_NUMBER`, `RANK`, `LAG`, `LEAD`), implicit `RANGE` peer-summing traps on running aggregates, `LAST_VALUE` default-frame pitfalls, missing `PARTITION BY`, and duplicate window sort orders.
  **语义与性能规则**：识别缺失排序、`RANGE` 隐式并列陷阱、`LAST_VALUE` 默认帧误用、缺分区及重复排序。
- **Sort-Cost & Index Alignment**: Groups compatible window specs and recommends composite `(partition_cols, order_cols)` B-tree indexes to avoid extra sorts.
  **排序合并与索引建议**：按 `(分区列, 排序列)` 推荐消除排序的复合索引 DDL。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_windows` | Parse all `OVER (...)` window function expressions from a SQL query. |
| `lint_windows` | Check rules `WN001`–`WN006` and return score, grade, and findings. |
| `suggest_indexes` | Emit composite `CREATE INDEX` DDL aligned to `PARTITION BY` + `ORDER BY`. |
| `detect_redundant_sorts` | Count distinct sort orders across window functions and identify merge candidates. |
| `explain_rule` | Explain a rule code (`WN001`–`WN006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_window_lint --list-tools
python -m src.sql_window_lint --tool lint_windows --args '{"sql": "SELECT SUM(amt) OVER (ORDER BY ts) FROM sales;"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_window_lint import handle_tool

out = handle_tool("lint_windows", {"sql": "SELECT ROW_NUMBER() OVER () FROM items;"})
print(out["ok"], out["result"]["findings"][0]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
