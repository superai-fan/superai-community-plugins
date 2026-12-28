# Memory Compactor / 记忆账本无损压缩整合器

Pure-Python 3.12 stdlib memory ledger compactor with pinned-anchor protection and key-fact retention verification.
纯 Python 3.12 标准库离线记忆账本压缩整合与关键事实保留校验插件。

- Homepage: <https://superai.fan/plugins/memory-compactor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Supersession Folding**: Resolves `supersedes` pointers and slot-key updates so only the latest authoritative value remains active.
  **覆盖更新折叠**：依据 `supersedes` 指针与槽位键合并过期更新。
- **Near-Duplicate Collapse**: Clusters near-duplicate entries using EN+CJK token Jaccard similarity while recording provenance IDs.
  **近重复折叠**：按中英文词元 Jaccard 相似度合并重复记录并保留溯源 ID。
- **Pinned Anchor Protection**: Guarantees pinned entries survive compaction even under tight token budgets.
  **置顶锚点保护**：即使在紧凑 token 预算下也始终保留置顶关键条目。
- **Lossless Fact Verification**: Checks compacted output against required key facts/tokens to report retention ratio and missing facts.
  **关键事实保留校验**：核验压缩结果对关键事实列表的覆盖率与缺失项。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compact_ledger` | Merge superseded updates, collapse near-dupes, honor pins, and fit a token budget. |
| `verify_retention` | Check what fraction of required key facts survive in a compacted ledger. |
| `find_redundancy` | Inspect superseded chains and near-duplicate pairs before compacting. |
| `preview_budget` | Compare compacted output size and retained counts across candidate token budgets. |
| `render_compacted` | Format compacted memory entries into a crisp bulleted digest block. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_compactor --list-tools
python -m src.memory_compactor --tool find_redundancy --args '{"entries": [{"id": "m1", "text": "Use UTC timezone"}, {"id": "m2", "text": "Use UTC timezone for logs"}]}'
```

## Python API Example / Python 调用示例

```python
from src.memory_compactor import handle_tool

entries = [
    {"id": "m1", "slot": "tz", "text": "Timezone is UTC", "timestamp": "2026-01-01"},
    {"id": "m2", "slot": "tz", "text": "Timezone is UTC+8", "timestamp": "2026-06-01"},
    {"id": "m3", "text": "Never break public API", "pinned": True},
]
out = handle_tool("compact_ledger", {"entries": entries, "token_budget": 100})
print(out["ok"], len(out["result"]["compacted"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
