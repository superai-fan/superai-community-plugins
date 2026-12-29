# Suffix Array Substring Index / 后缀数组子串索引器

Pure-Python (stdlib only, zero network) Suffix Array + Kasai LCP array index for exact multi-document substring search, longest repeated substring detection, distinct substring analytics, and snippet extraction.

纯 Python（仅标准库、零网络）后缀数组与 Kasai LCP 数组索引工具，用于多文档精确子串检索、最长重复子串挖掘、不同子串统计和上下文片段提取。

## Features / 核心特性

- **Prefix-doubling Suffix Array & Kasai LCP**: Builds integer-sentinel suffix arrays across multiple documents (EN + CJK safe) without cross-document boundary leaks.
- **O(|P| log N) Exact Phrase Lookup**: Binary-search range lookup with document filtering, hit counts, offsets, and context windows.
- **Longest Repeated Substrings**: LCP interval scan identifying top-K repeated motifs with cross-document filtering.
- **Distinct Substring Metrics**: Exact per-document and corpus distinct substring counts, repetition ratios, and optional n-gram profiling.
- **Multi-Phrase Snippet Extraction**: Batch phrase queries with merged non-overlapping snippet windows and coverage ranking.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_index` | Build suffix array & Kasai LCP index over documents | 构建多文档后缀数组与 LCP 索引 |
| `search_substring` | Exact substring lookup with offsets & snippets | 精确子串检索与片段返回 |
| `longest_repeated` | Mine top-K longest repeated substrings via LCP | 基于 LCP 挖掘最长重复子串 |
| `count_distinct_substrings` | Compute distinct substring counts & repetition ratio | 统计不同子串数量与重复率 |
| `extract_snippets` | Batch multi-phrase search with merged snippet windows | 批量短语检索与去重片段提取 |

## CLI Usage / 命令行用法

```bash
python -m src.suffix_array_idx --list-tools
python -m src.suffix_array_idx --tool build_index --args '{"documents":[{"id":"d1","text":"alpha beta alpha"}]}'
python -m src.suffix_array_idx --tool search_substring --args '{"documents":[{"id":"d1","text":"alpha beta alpha"}],"query":"alpha"}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

docs = [
    {"id": "m1", "text": "memory index uses suffix array for fast recall"},
    {"id": "m2", "text": "suffix array with kasai lcp finds repeated memory"},
]
res = handle_tool("longest_repeated", {"documents": docs, "min_len": 6, "cross_doc_only": True})
print(res["result"]["patterns"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
