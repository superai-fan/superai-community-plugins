# Project Knowledge Graph Builder (`superai-project-kg-builder`)

Pure-Python 3.12 stdlib entity-relation knowledge graph store backed by SQLite with JSON import/export, triple upsert, **BFS multi-hop queries**, and **Mermaid** diagram export.

纯 Python 3.12 标准库实现的实体关系知识图谱存储，支持 SQLite 持久化、JSON 导入导出、三元组写入、**BFS 多跳关系查询** 与 **Mermaid 图谱导出**。

## Features / 核心特性

- **Triple Upsert / 三元组写入与更新**: Auto-creates normalized entity nodes with optional types and properties.
- **BFS Multi-Hop Query / 多跳广度遍历**: Traverse `out`, `in`, or `both` edges with `max_hops` and `predicate_filter`, returning shortest paths.
- **Mermaid Export / 图谱可视化**: Exports the full graph or a localized subgraph into clean `flowchart LR` Mermaid syntax.
- **JSON Interop / JSON 导入导出**: Snapshot and restore graph state cleanly as portable JSON.

## Tool Specs (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `kg_upsert_triple` | Upsert a `(subject, predicate, object)` relation triple and entity metadata. |
| `kg_query_hops` | Run BFS multi-hop traversal starting from an entity name or ID. |
| `kg_export_mermaid` | Export the full graph or a multi-hop subgraph as Mermaid flowchart text. |
| `kg_export_json` | Export all entities and triples as a structured JSON dictionary. |

## CLI Usage / 命令行用法

```bash
python src/project_kg_builder.py --list-tools
python src/project_kg_builder.py --tool kg_upsert_triple --args '{"subject": "API", "predicate": "depends_on", "object": "AuthDB"}'
python src/project_kg_builder.py --tool kg_export_mermaid --args '{"root": "API", "max_hops": 2}'
```

## Python API Example

```python
from project_kg_builder import handle_tool

handle_tool("kg_upsert_triple", {"subject": "Web", "predicate": "calls", "object": "API", "db_path": "kg.sqlite3"})
res = handle_tool("kg_query_hops", {"entity": "Web", "max_hops": 2, "db_path": "kg.sqlite3"})
print(res["result"]["nodes"])
```

## Links & License

- Homepage: https://superai.fan/plugins/project-kg-builder
- Repository: https://github.com/superai-fan
- License: MIT
