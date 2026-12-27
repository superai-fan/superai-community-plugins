# Entity Alias Vault / 实体规范化与别名解析库

Pure-Python 3.12 stdlib entity canonicalization, fuzzy alias clustering, and collision detector.
纯 Python 3.12 标准库离线实体规范化、模糊别名聚类与冲突消歧引擎。

- Homepage: <https://superai.fan/plugins/entity-alias-vault>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Hybrid Fuzzy Matching**: Scores entity pairs using Jaro-Winkler similarity, normalized Levenshtein distance, and token-Jaccard overlap after honorific and punctuation cleanup.
  **混合模糊匹配**：清洗称谓与标点后，综合 Jaro-Winkler、Levenshtein 与词元 Jaccard 相似度。
- **Deterministic Canonical Clustering**: Groups related mentions into entity clusters with stable SHA-1 canonical IDs (`ent-<hash>`).
  **确定性规范聚类**：使用连通分量聚合并生成稳定的规范实体 ID。
- **Collision & Ambiguity Detection**: Identifies shared aliases pointing to multiple canonical entities, cross-type clashes, and near-duplicate canonical names.
  **冲突与歧义检测**：识别跨实体同名别名、跨类型冲突及高度相似的规范实体。
- **Merge/Split & Index Export**: Applies audited `merge` and `split` operations and exports fast `alias_to_id` lookup indexes.
  **合并/拆分与索引导出**：支持带审计记录的合并与拆分，并导出高速别名查询索引。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_similarity` | Compute Jaro-Winkler, Levenshtein, token-Jaccard, and hybrid similarity between two names. |
| `cluster_entities` | Cluster entity mentions into canonical groups with deterministic IDs. |
| `detect_collisions` | Detect ambiguous aliases, cross-type clashes, and near-duplicate canonical entities. |
| `apply_operations` | Apply audited `merge` and `split` operations to canonical entity clusters. |
| `export_lookup_index` | Export normalized `alias_to_id`, `id_to_canonical`, and `id_to_aliases` maps. |

## CLI Usage / 命令行用法

```bash
python -m src.entity_alias_vault --list-tools
python -m src.entity_alias_vault --tool score_similarity --args '{"left": "Dr. Alice Chen", "right": "Alice Chen"}'
```

## Python API Example / Python 调用示例

```python
from src.entity_alias_vault import handle_tool

mentions = [
    {"name": "PostgreSQL", "type": "db"},
    {"name": "Postgres SQL", "type": "db"},
    {"name": "SQLite", "type": "db"},
]
out = handle_tool("cluster_entities", {"entities": mentions, "threshold": 0.78})
print(out["ok"], out["result"]["cluster_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
