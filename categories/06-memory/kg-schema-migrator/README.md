# KG Schema Migrator / 知识图谱本体迁移规划器

Pure-Python 3.12 stdlib knowledge-graph ontology migration planner with rollback generation.
纯 Python 3.12 标准库离线知识图谱本体迁移与逆向回滚规划插件。

- Homepage: <https://superai.fan/plugins/kg-schema-migrator>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Predicate & Entity Transforms**: Executes `rename_predicate`, `merge_predicates`, `split_predicate`, `drop_predicate`, `rename_entity`, and `backfill_default` cleanly on `(s, p, o)` triples.
  **谓词与实体变换**：支持谓词重命名、合并、拆分、删除、实体重命名与默认值回填。
- **Referential Constraint Checks**: Validates required predicates and allowed predicate/domain-range lists post-migration.
  **引用约束校验**：迁移后自动验证必填谓词与允许谓词清单。
- **Inverse Rollback Generation**: Automatically constructs ordered inverse operations (`rollback_ops`) to revert migrated triples cleanly.
  **逆向回滚生成**：自动输出可逆回滚指令集并支持干跑验证。
- **Migration Dry-Run & Impact Preview**: Quantifies affected triples, new duplicates, and constraint deltas before applying changes.
  **影响预览与干跑**：量化受影响三元组、新增重复及约束变化。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `apply_migration` | Apply ordered ontology migration transforms to triples and return inverse rollback ops. |
| `plan_rollback` | Generate inverse rollback operations from a migration log and target snapshot. |
| `preview_impact` | Dry-run a migration plan and quantify affected triples, added/removed edges, and duplicates. |
| `verify_constraints` | Validate triples against required predicates, max cardinality, and allowed predicates. |
| `roundtrip_check` | Apply a migration followed by its inverse rollback and verify triple-set equivalence. |

## CLI Usage / 命令行用法

```bash
python -m src.kg_schema_migrator --list-tools
python -m src.kg_schema_migrator --tool preview_impact --args '{"triples": [{"s": "a", "p": "city", "o": "Tokyo"}], "steps": [{"op": "rename_predicate", "from": "city", "to": "lives_in"}]}'
```

## Python API Example / Python 调用示例

```python
from src.kg_schema_migrator import handle_tool

triples = [{"s": "alice", "p": "city", "o": "Tokyo"}]
steps = [{"op": "rename_predicate", "from": "city", "to": "lives_in"}]
out = handle_tool("apply_migration", {"triples": triples, "steps": steps})
print(out["ok"], out["result"]["triples"][0]["p"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
