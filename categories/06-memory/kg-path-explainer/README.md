# KG Path Rationale Explainer / 知识图谱路径解释器

Pure-Python (stdlib only, zero network) multi-hop knowledge-graph rationale explainer converting `(s, p, o)` triple chains into concise bilingual EN/ZH explanations with weakest-link confidence propagation.

纯 Python（仅标准库、零网络）多跳知识图谱推理路径解释工具，将 `(s, p, o)` 三元组链路转为清晰的双语自然语言解释，并计算最弱环节、乘积与几何平均置信度。

## Features / 核心特性

- **Bilingual Rationale Rendering**: Translates common predicates (`is_a`, `part_of`, `depends_on`, `causes`, `located_in`, `works_at`, etc.) and arbitrary predicates into fluent EN/ZH sentences.
- **Confidence Propagation**: Reports weakest-link (`min`), chain product (`prod`), geometric mean, and highlights the exact weakest hop.
- **Multi-Hop Path Discovery**: Bounded DFS/BFS finder over directed or undirected graphs ranked by confidence aggregation strategy.
- **Path Comparison & Weak-Link Audit**: Compares alternative explanations side by side and spots recurring fragile edges across many reasoning chains.
- **Evidence Card Formatting**: Generates structured Markdown + JSON evidence cards with provenance summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `explain_path` | Explain a single triple chain with confidence metrics | 解释单条三元组推理链路与置信度 |
| `find_and_explain_paths` | Find, rank, and explain paths between two entities | 发现、排序并解释两点间多跳路径 |
| `compare_paths` | Compare candidate paths and pick strongest rationale | 对比多条候选路径并推荐最优证据 |
| `audit_weak_links` | Identify recurring weak or single-source hops | 审计多条路径中的薄弱环节与瓶颈边 |
| `format_evidence_card` | Render bilingual Markdown + JSON evidence card | 生成双语 Markdown 与 JSON 证据卡片 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_path_explainer --list-tools
python -m src.kg_path_explainer --tool explain_path --args '{"path":[{"s":"cat","p":"is_a","o":"mammal","confidence":0.95}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

triples = [
    {"s": "service_a", "p": "depends_on", "o": "auth_gw", "confidence": 0.9},
    {"s": "auth_gw", "p": "located_in", "o": "zone_1", "confidence": 0.7},
]
res = handle_tool("find_and_explain_paths", {"triples": triples, "source": "service_a", "target": "zone_1"})
print(res["result"]["paths"][0]["explanation_zh"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
