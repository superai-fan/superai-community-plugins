# Rope Balanced Text Buffer / 绳索树长文本缓冲区

Pure-Python (stdlib only, zero network) Rope balanced-tree text buffer supporting O(log n) `insert`, `delete`, `replace`, `split`, `concat`, substring slicing, undo snapshots, and balance telemetry.

纯 Python（仅标准库、零网络）绳索树（Rope）长文本缓冲区，支持对数级插入、删除、替换、分裂、拼接、子串切片、撤销快照及树结构平衡遥测。

## Features / 核心特性

- **Weighted Binary Rope**: Stores chunked text leaves with internal subtree weights for fast indexed splits and concatenations.
- **Persistent-Style Snapshots**: Supports named undo checkpoints and exact revision restoration.
- **Indexed Slicing**: Extracts `[start, end)` ranges while reporting touched leaf counts vs total leaves.
- **Automatic Rebalancing**: Rebuilds skewed ropes into balanced binary trees to bound depth.
- **Structure Telemetry**: Reports height, ideal depth, leaf count, and average leaf chunk size.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `apply_edits` | Apply insert/delete/replace edits on a Rope | 在绳索树上执行插入/删除/替换编辑 |
| `slice_text` | Extract `[start, end)` substring with leaf stats | 提取指定切片并统计访问叶子数 |
| `split_concat` | Split at index or concatenate text chunks | 按位置分裂或拼接多个文本块 |
| `undo_redo_replay` | Replay edits with snapshot/restore checkpoints | 重放带快照恢复的编辑操作 |
| `inspect_structure` | Inspect height, leaf chunks, and balance ratio | 检查树高度、叶子分块与平衡度 |

## CLI Usage / 命令行用法

```bash
python -m src.rope_text_buffer --list-tools
python -m src.rope_text_buffer --tool apply_edits --args '{"text":"hello world","edits":[{"op":"insert","pos":5,"text":" superai"}],"leaf_size":8}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("apply_edits", {
    "text": "agent memory document",
    "edits": [{"op": "replace", "start": 6, "end": 12, "text": "context"}],
    "leaf_size": 8,
})
print(res["result"]["text"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
