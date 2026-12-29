# Taxonomy Tree Sync / 记忆标签层级树管理器

Pure-Python 3.12 stdlib hierarchical tag and memory taxonomy validator, analyzer, and editor.
纯 Python 3.12 标准库离线层级标签与记忆分类树校验、分析与同步工具。

- Homepage: <https://superai.fan/plugins/taxonomy-tree-sync>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tree Integrity Validation**: Detects parent-child cycles, orphan parent references, max-depth violations, and duplicate labels (globally or among siblings).
  **树完整性校验**：自动检测环路依赖、孤立父节点引用、最大深度越界及重复标签。
- **Lowest Common Ancestor (LCA)**: Finds exact ancestor chains, node depth, and lowest common ancestor for any set of category IDs.
  **最近公共祖先**：计算任意分类集合的祖先路径、深度与最近公共祖先节点。
- **Subtree Rollups**: Rolls up direct and recursive item counts across every category node.
  **子树聚合统计**：按父子层级汇总直属与递归记忆条数。
- **Merge / Reparent & Export**: Applies audited `reparent` and `merge` mutations and exports clean indented text or nested JSON trees.
  **合并/重挂与导出**：支持带校验的节点重挂与合并，并导出缩进文本或嵌套 JSON 树。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_tree` | Validate taxonomy nodes for cycles, orphans, max depth, and duplicate labels. |
| `find_lca` | Compute ancestor paths and lowest common ancestor for two or more node IDs. |
| `rollup_counts` | Aggregate direct and recursive subtree item counts per category node. |
| `apply_tree_ops` | Apply `reparent` and `merge` operations with cycle prevention and audit log. |
| `export_tree` | Export the validated taxonomy as an indented text outline or nested JSON structure. |

## CLI Usage / 命令行用法

```bash
python -m src.taxonomy_tree_sync --list-tools
python -m src.taxonomy_tree_sync --tool export_tree --args '{"nodes": [{"id": "root", "label": "Memory"}, {"id": "rag", "label": "RAG", "parent": "root"}], "format": "indented"}'
```

## Python API Example / Python 调用示例

```python
from src.taxonomy_tree_sync import handle_tool

nodes = [
    {"id": "root", "label": "Knowledge", "count": 2},
    {"id": "ir", "label": "Retrieval", "parent": "root", "count": 5},
    {"id": "bm25", "label": "BM25", "parent": "ir", "count": 3},
]
out = handle_tool("rollup_counts", {"nodes": nodes})
print(out["ok"], out["result"]["rollups"]["root"]["total_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
