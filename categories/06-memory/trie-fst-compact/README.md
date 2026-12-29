# DAWG / FST Compact Dictionary / DAWG最小化词典压缩器

Pure-Python (stdlib only, zero network) minimal DAWG / FST-lite memory dictionary implementing Daciuk incremental minimization for prefix AND suffix sharing, exact lookup, prefix scan, and automaton-guided edit-distance-1 fuzzy search.

纯 Python（仅标准库、零网络）最小化 DAWG / FST 轻量记忆词典，采用 Daciuk 增量最小化算法实现前缀与后缀双重共享，支持精确检索、前缀扫描和基于状态机的编辑距离 1 模糊查询。

## Features / 核心特性

- **Daciuk Minimal DAWG**: Canonicalizes identical sub-automata in a state register so shared prefixes AND suffixes collapse into single nodes.
- **FST-Lite Output Map**: Associates optional integer/string payload values with terminal entries.
- **Exact & Prefix Lookup**: Fast character-transition traversal returning membership, outputs, and sorted prefix matches.
- **Edit-Distance-1 Automaton Search**: Finds matches within 1 insertion, deletion, substitution, or transposition directly over DAWG transitions.
- **Compression Benchmarks**: Quantifies state and transition savings compared to uncompressed tries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_dawg` | Build minimal DAWG/FST and report state counts | 构建最小化 DAWG/FST 并统计状态数 |
| `exact_lookup` | Test exact word membership & FST values | 批量执行精确查词与值查询 |
| `prefix_lookup` | Enumerate sorted words matching a prefix | 枚举匹配指定前缀的全部词条 |
| `edit1_lookup` | Automaton-guided edit-distance-1 fuzzy lookup | 执行编辑距离为 1 的模糊查词 |
| `compression_report` | Compare DAWG vs naive trie & raw list sizes | 对比最小自动机与普通字典树压缩率 |

## CLI Usage / 命令行用法

```bash
python -m src.trie_fst_compact --list-tools
python -m src.trie_fst_compact --tool compression_report --args '{"words":["walk","walked","walking","talk","talked","talking"]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

words = ["city", "cities", "pity", "pities", "walk", "walking", "talk", "talking"]
res = handle_tool("edit1_lookup", {"words": words, "query": "taling"})
print(res["result"]["matches"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
