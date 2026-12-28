# SPARQL-Lite KG Query Engine / SPARQL轻量图查询引擎

Pure-Python (stdlib only, zero network) SPARQL-lite query engine over `(s, p, o)` knowledge-graph triples supporting `SELECT`, `DISTINCT`, `WHERE`, `OPTIONAL`, safe `FILTER`, `ORDER BY`, `LIMIT`/`OFFSET`, `ASK`, and query-plan selectivity estimation.

纯 Python（仅标准库、零网络）SPARQL-lite 三元组查询引擎，支持 `SELECT`、`DISTINCT`、`WHERE` 连接、`OPTIONAL`、`FILTER` 安全过滤、`ORDER BY`、`LIMIT`/`OFFSET`、`ASK` 与选择性查询计划。

## Features / 核心特性

- **Multi-Pattern Join Engine**: Evaluates arbitrary triple patterns with variables (`?s`, `?p`, `?o`) and constants using index-backed lookups.
- **OPTIONAL Left-Outer Join**: Preserves unmatched bindings cleanly when optional triples are absent.
- **Safe FILTER Evaluator**: Supports numeric/string comparisons (`=`, `!=`, `<`, `<=`, `>`, `>=`), `CONTAINS()`, `REGEX()`, and `BOUND()` with zero dynamic code execution.
- **ASK, DESCRIBE & Stats**: Provides boolean existence checks, entity neighborhood dumps, and graph summary metrics.
- **Join-Order Planner**: Orders triple patterns by predicate/match selectivity and exposes the execution plan.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `execute_query` | Run SPARQL-lite `SELECT` queries over triples | 执行 SPARQL-lite 查询并返回绑定结果 |
| `ask_query` | Run boolean `ASK WHERE { ... }` queries | 执行存在性布尔 `ASK` 查询 |
| `describe_entity` | Dump incoming/outgoing triples for an entity | 查询目标实体的入边与出边三元组 |
| `explain_plan` | Show parsed AST and selectivity-ordered plan | 输出解析结构与选择性连接计划 |
| `graph_stats` | Summarize node, predicate, and triple counts | 统计图谱实体、谓词与三元组规模 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_sparql_lite --list-tools
python -m src.kg_sparql_lite --tool execute_query --args '{"triples":[["alice","knows","bob"]],"query":"SELECT ?person WHERE { ?person knows bob . }"}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

triples = [
    {"s": "alice", "p": "role", "o": "admin"},
    {"s": "alice", "p": "age", "o": 34},
    {"s": "bob", "p": "role", "o": "viewer"},
]
res = handle_tool("execute_query", {
    "triples": triples,
    "query": "SELECT ?user ?age WHERE { ?user role ?role . OPTIONAL { ?user age ?age . } } ORDER BY ?user LIMIT 5",
})
print(res["result"]["rows"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
