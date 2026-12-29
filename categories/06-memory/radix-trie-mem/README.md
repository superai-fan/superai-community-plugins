# Radix Trie Memory Store / 基数树压缩记忆库

Pure-Python (stdlib only, zero network) compressed Radix/Patricia Trie key-value memory store supporting insert/lookup/delete, prefix scans, longest-prefix matching, wildcard segment lookup, and compression benchmarks against uncompressed tries.

纯 Python（仅标准库、零网络）压缩基数树（Radix/Patricia Trie）键值记忆库，支持增删查、前缀扫描、最长前缀匹配、通配符分段查询以及相对普通 Trie 的压缩率统计。

## Features / 核心特性

- **True Edge-Label Compression**: Automatically splits and merges compressed edge labels on insert and delete.
- **Prefix Scan**: Enumerates all stored key-value entries sharing a prefix in sorted order.
- **Longest-Prefix Match (LPM)**: Finds the deepest matching namespace or key prefix with optional boundary enforcement.
- **Wildcard Segment Queries**: Matches separator-delimited patterns with `*` and `+` / `?` wildcard segments.
- **Compression Telemetry**: Compares compressed Radix nodes vs uncompressed char-trie nodes and reports node/edge savings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `trie_ops` | Execute insert, delete, and exact lookup sequences | 执行插入、删除与精确查找操作 |
| `prefix_scan` | List sorted entries matching a prefix | 扫描匹配前缀的全部键值对 |
| `longest_prefix_match` | Match deepest stored prefix for queries | 对查询执行最长前缀匹配 |
| `wildcard_match` | Match wildcard segment patterns over keys | 按通配分段模式检索键集合 |
| `compression_stats` | Compare Radix vs uncompressed char-trie nodes | 对比压缩基数树与普通字典树压缩率 |

## CLI Usage / 命令行用法

```bash
python -m src.radix_trie_mem --list-tools
python -m src.radix_trie_mem --tool longest_prefix_match --args '{"entries":{"mem/":"root","mem/user/":"user"},"queries":["mem/user/42"]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

entries = {"mem/core": 1, "mem/core/auth": 2, "mem/notes": 3}
res = handle_tool("compression_stats", {"entries": entries})
print(res["result"]["node_reduction_ratio"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
