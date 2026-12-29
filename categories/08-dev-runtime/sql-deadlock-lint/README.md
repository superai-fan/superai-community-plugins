# SQL Deadlock Order Linter (`sql-deadlock-lint`)

Multi-transaction SQL lock-order and deadlock-risk static analyzer, zero network calls, zero third-party dependencies.

多事务 SQL 锁顺序与死锁风险静态分析器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Transaction Lock Extraction**: Parses `SELECT ... FOR UPDATE`, `UPDATE`, `DELETE`, `INSERT`, and `LOCK TABLE` operations per transaction script.
- **Inverted Lock-Order Detection**: Spots pairs of transactions acquiring the same two tables in opposite orders (`orders -> accounts` vs `accounts -> orders`).
- **Cycle Detection Across Lock Graph**: Runs DFS over the global lock-precedence graph to surface multi-way 3+ table deadlock cycles.
- **Canonical Lock Ordering**: Computes a deterministic lexicographic/topological lock sequence and rewrites recommended acquisition order per transaction.
- **Lock Amplification Warnings**: Flags transactions holding write locks across many tables or using `LOCK TABLE ... EXCLUSIVE` / `NOWAIT`-less patterns.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `analyze_deadlock_risk` | Analyze named SQL transaction scripts for inverted orders, lock cycles, and risk score. |
| `extract_lock_sequences` | Extract ordered table/lock-mode acquisition lists from SQL transaction scripts. |
| `detect_lock_cycles` | Build the global lock-precedence graph and return direct/indirect deadlock cycles. |
| `recommend_canonical_order` | Compute canonical lock ordering and emit per-transaction reorder plans. |
| `render_lock_mermaid` | Generate a Mermaid `flowchart LR` highlighting normal vs cyclic lock edges. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_deadlock_lint --list-tools
python -m src.sql_deadlock_lint --tool analyze_deadlock_risk --args '{"transactions": [{"name": "tx_one", "sql": "UPDATE orders SET status = 1; UPDATE accounts SET balance = 0;"}, {"name": "tx_two", "sql": "UPDATE accounts SET balance = 1; UPDATE orders SET status = 2;"}]}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

txs = [
    {"name": "checkout", "sql": "UPDATE orders SET state = 'paid'; UPDATE inventory SET qty = qty - 1;"},
    {"name": "restock", "sql": "UPDATE inventory SET qty = qty + 5; UPDATE orders SET state = 'queued';"},
]

res = handle_tool("analyze_deadlock_risk", {"transactions": txs})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["cycle_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
