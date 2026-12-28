# KG Triple Audit / 知识图谱三元组质量审计器

Pure-Python 3.12 stdlib knowledge-graph `(s, p, o)` triple quality and ontology consistency auditor.
纯 Python 3.12 标准库离线知识图谱三元组质量与本体一致性审计工具。

- Homepage: <https://superai.fan/plugins/kg-triple-audit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Schema & Ontology Checks**: Validates cardinality (`min`/`max`), domain/range entity types, and unknown predicates against a lightweight ontology schema.
  **本体与约束校验**：检查基数上下限、定义域/值域类型与未定义谓词。
- **Logical Property Audits**: Detects missing inverse triples, symmetry violations, and missing transitive closure edges.
  **逻辑属性审计**：发现缺失逆关系、对称性违规及传递性断链。
- **Entity & Graph Hygiene**: Flags duplicate triples, dangling entity references, self-loops, and orphan nodes with a quality score (0-100).
  **实体与图谱卫生检查**：识别重复三元组、悬空实体引用、自环及孤立节点并给出质量评分。
- **Repair Suggestions**: Emits concrete suggested triples to restore inverse, symmetry, and transitivity consistency.
  **修复建议生成**：输出补齐逆关系、对称与传递约束的候选三元组。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_triples` | Run full ontology, cardinality, inverse, symmetry, transitivity, and dangling-entity audit. |
| `check_cardinality` | Validate per-subject predicate min/max cardinality constraints. |
| `check_properties` | Audit inverse, symmetric, and transitive predicates and emit suggested missing triples. |
| `find_orphans_dangling` | Identify dangling entity references, orphan nodes, duplicates, and self-loops. |
| `triple_stats` | Summarize triple count, entity/predicate frequencies, and density metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.kg_triple_audit --list-tools
python -m src.kg_triple_audit --tool triple_stats --args '{"triples": [{"subject": "a", "predicate": "knows", "object": "b"}]}'
```

## Python API Example / Python 调用示例

```python
from src.kg_triple_audit import handle_tool

triples = [{"subject": "alice", "predicate": "knows", "object": "bob"}]
schema = {"predicates": {"knows": {"symmetric": True}}}
out = handle_tool("audit_triples", {"triples": triples, "schema": schema})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
