# Fuzzy String Match & Ranker / 多算法模糊匹配与排序器

Pure-Python 3.12 stdlib fuzzy string matching, phonetic encoding, autocomplete ranking, and near-duplicate clustering engine with zero third-party packages and zero network calls.
纯 Python 3.12 标准库多算法模糊字符串匹配、语音编码、自动补全排序与近似去重聚类工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multiple Similarity Metrics**: Computes Jaro, Jaro-Winkler, optimal string alignment Damerau-Levenshtein, trigram Jaccard, and subsequence bonus scores.
  **多维度相似度指标**：涵盖编辑距离（含相邻换位）、前缀加权 Jaro-Winkler、三元组 Jaccard 与子序列匹配。
- **Phonetic Indexing**: Encodes terms using classic Soundex and Metaphone-lite rules to group homophone-like variants.
  **语音编码分组**：支持 Soundex 与 Metaphone 轻量编码并聚类同音词。
- **Autocomplete Ranking**: Ranks candidate labels using prefix, word-boundary, acronym, and consecutive-character bonuses with matched character indices.
  **自动补全排序**：返回匹配分值与高亮字符下标。
- **Near-Duplicate Clustering**: Detects candidate pairs above a threshold and merges transitive duplicate groups cleanly.
  **近似重复聚类**：自动识别并聚拢拼写接近的冗余条目。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compare_strings` | Compute Jaro-Winkler, Damerau-Levenshtein, trigram Jaccard, Soundex, and subsequence scores. |
| `rank_candidates` | Rank candidate strings against a query using selected or hybrid algorithms. |
| `phonetic_encode` | Compute Soundex and Metaphone-lite codes and group phonetic collisions. |
| `find_duplicate_pairs` | Detect near-duplicate string pairs and transitive duplicate clusters. |
| `autocomplete_filter` | Filter and rank autocomplete suggestions with prefix/boundary/subsequence bonuses. |

## CLI Usage / 命令行用法

```bash
python -m src.fuzzy_match_kit --list-tools
python -m src.fuzzy_match_kit --tool rank_candidates --args '{"query": "cfg", "candidates": ["config", "cache", "conflict"]}'
```

## Python API Example / Python 调用示例

```python
from src.fuzzy_match_kit import handle_tool

out = handle_tool("compare_strings", {"a": "martha", "b": "marhta"})
print(out["ok"], out["result"]["jaro_winkler"], out["result"]["damerau_distance"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
