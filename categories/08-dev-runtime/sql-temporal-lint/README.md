# SQL Temporal & SCD-2 Linter (`sql-temporal-lint`)

Offline SQL temporal and time-series query linter plus SCD Type-2 interval validator, zero network calls, zero third-party dependencies.

离线 SQL 时间与时序查询审计器及 SCD Type-2 拉链表区间校验器，零网络调用，零第三方依赖。

## Features / 功能特性

- **TM001 Inclusive `BETWEEN` Timestamp Trap**: Flags `created_at BETWEEN '2026-01-01' AND '2026-01-31'` recommending half-open `>= start AND < end`.
- **TM002 Naive Timezone Function**: Flags `LOCALTIMESTAMP` / `GETDATE()` / ambiguous session-tz calls without UTC conversion.
- **TM003 `DATE(col) =` Non-Sargable Filter**: Flags function-wrapped timestamp filters blocking range index scans.
- **TM004 DST-Sensitive Day/Hour Arithmetic**: Flags `INTERVAL '24 hours'` vs calendar `INTERVAL '1 day'` DST shift ambiguity.
- **TM005 SCD Type-2 Overlaps / Gaps**: Validates `{entity_id, valid_from, valid_to}` rows for overlapping ranges, inverted bounds, or unintended history gaps.
- **TM006 Hardcoded `23:59:59` End-of-Day Trap**: Flags sub-second truncation errors caused by `'... 23:59:59'` upper bounds.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_temporal_sql` | Run TM001–TM004 and TM006 checks on a SQL query and return rewrite advice. |
| `audit_temporal_batch` | Lint multiple `{name, sql}` queries and rank temporal hygiene scores. |
| `validate_scd2_ranges` | Check SCD Type-2 `{entity_id, valid_from, valid_to}` rows for overlaps, gaps, and inversions. |
| `rewrite_half_open` | Convert simple `col BETWEEN 'start' AND 'end'` predicates to half-open `>= ... AND < ...`. |
| `score_temporal_hygiene` | Return grade, rule counts, and rewrite count for a SQL statement. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_temporal_lint --list-tools
python -m src.sql_temporal_lint --tool lint_temporal_sql --args '{"sql": "SELECT * FROM events WHERE created_at BETWEEN '\''2026-01-01'\'' AND '\''2026-01-31'\'';"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

rows = [
    {"entity_id": "u1", "valid_from": "2026-01-01", "valid_to": "2026-02-01"},
    {"entity_id": "u1", "valid_from": "2026-01-20", "valid_to": "2026-03-01"},
]

res = handle_tool("validate_scd2_ranges", {"rows": rows})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["overlap_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
