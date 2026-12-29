# SQL Upsert & Merge Linter / SQL Upsert 与 Merge 幂等审计器

Pure-Python 3.12 stdlib offline linter for SQL `MERGE INTO`, `INSERT ... ON CONFLICT`, and `ON DUPLICATE KEY UPDATE` idempotency and safety.
纯 Python 3.12 标准库离线 SQL `MERGE` / `ON CONFLICT` / `ON DUPLICATE KEY` 幂等性与写入安全审计插件。

- Homepage: <https://superai.fan/plugins/sql-merge-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Conflict & Match Key Audit (`MG001`–`MG002`)**: Cross-checks `ON CONFLICT (cols)` / `MERGE ON (...)` keys against optional table DDL to flag non-unique or nullable match keys.
  **冲突键与空值键检查**：结合可选建表 DDL 检测非唯一或可空匹配键。
- **Self-Overwrite & Non-Idempotent Updates (`MG003`–`MG004`)**: Flags `col = col` no-op self-overwrites, additive `col = col + ...` non-idempotent updates, and MySQL `VALUES()` deprecation cues.
  **自覆盖与非幂等检查**：识别 `col = col` 误写与 `col = col + x` 重复执行放大问题。
- **Audit Timestamps & Guards (`MG005`–`MG007`)**: Detects `DO UPDATE` / `WHEN MATCHED` missing `updated_at` bumps, unconditional `DO UPDATE` without change-guard `WHERE`, and `MERGE` lacking `WHEN NOT MATCHED`.
  **时间戳与条件保护**：检测缺失 `updated_at` 更新与缺少变更判断条件的空写放大。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_upsert` | Run all idempotency and safety rules (`MG001`–`MG007`) on SQL upsert/merge statements. |
| `parse_upsert` | Parse statement kind (`on_conflict`, `merge`, `duplicate_key`), target table, keys, and assignments. |
| `check_idempotency` | Focus on non-idempotent arithmetic updates, self-overwrites, and unsafe match keys. |
| `suggest_safe_upsert` | Emit a hardened `INSERT ... ON CONFLICT ... DO UPDATE ... WHERE` template. |
| `explain_rule` | Explain a rule code (`MG001`–`MG007`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_merge_lint --list-tools
python -m src.sql_merge_lint --tool lint_upsert --args '{"sql": "INSERT INTO t (id, c) VALUES (1, 2) ON CONFLICT (id) DO UPDATE SET c = t.c + EXCLUDED.c;"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_merge_lint import handle_tool

out = handle_tool("lint_upsert", {"sql": "INSERT INTO items (id, qty) VALUES (1, 5) ON CONFLICT (id) DO UPDATE SET qty = items.qty + EXCLUDED.qty;"})
print(out["ok"], out["result"]["findings"][0]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
