# Memory Merge 3-Way / 三路记忆结构化合并器

Pure-Python 3.12 stdlib structured 3-way merger for memory objects, profiles, and JSON docs.
纯 Python 3.12 标准库离线三路记忆对象结构化合并与冲突审计插件。

- Homepage: <https://superai.fan/plugins/memory-merge-3way>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Recursive 3-Way Merge**: Compares `base`, `ours`, and `theirs` recursively across nested dicts to auto-merge disjoint edits cleanly.
  **递归三路合并**：在嵌套字典上对比三版快照并自动合入无冲突变更。
- **List-Set Reconciliation**: Applies 3-way add/remove semantics on list fields (tags, aliases, links) so concurrent adds persist and concurrent deletes stay deleted.
  **列表集合三路协调**：对标签、别名等列表执行精确增删合并。
- **Conflict Resolution Strategies**: Supports `manual` (flag conflict markers), `ours`, `theirs`, and `prefer_non_null`.
  **冲突消解策略**：支持人工标记、保留我方、保留对方及非空优先策略。
- **Audit Trail & Diff**: Records every auto-merge, conflict, and resolution decision with JSON-path keys.
  **审计与差异追踪**：按字段路径记录每次合并与冲突决策。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `merge_three_way` | Merge `base`, `ours`, and `theirs` dicts with configurable conflict strategy. |
| `detect_conflicts` | Dry-run 3-way comparison listing only conflicting paths and candidate values. |
| `merge_lists` | Perform standalone 3-way set-style reconciliation for list fields. |
| `apply_resolutions` | Apply user-chosen overrides to unresolved conflict paths from a prior merge. |
| `diff_objects` | Compute recursive field-level differences between two JSON objects. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_merge_3way --list-tools
python -m src.memory_merge_3way --tool merge_lists --args '{"base": ["a", "b"], "ours": ["a", "b", "c"], "theirs": ["b", "d"]}'
```

## Python API Example / Python 调用示例

```python
from src.memory_merge_3way import handle_tool

out = handle_tool("merge_three_way", {
    "base": {"city": "Tokyo", "tags": ["ir"]},
    "ours": {"city": "Osaka", "tags": ["ir", "bm25"]},
    "theirs": {"city": "Tokyo", "tags": ["ir", "rrf"]},
})
print(out["ok"], out["result"]["merged"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
