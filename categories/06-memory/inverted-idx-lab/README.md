# Inverted Idx Lab / 布尔短语与邻近倒排索引器

Pure-Python 3.12 stdlib positional inverted search index for boolean, phrase, and proximity queries.
纯 Python 3.12 标准库离线位置倒排索引实验室，支持布尔、短语与邻近检索。

- Homepage: <https://superai.fan/plugins/inverted-idx-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Boolean Queries**: Supports `AND`, `OR`, `NOT`, parentheses, and quoted phrases with exact AST evaluation.
  **布尔检索**：支持 `AND`、`OR`、`NOT`、括号分组与引号短语表达式。
- **Exact Phrase & Proximity**: Uses positional posting lists to match ordered exact phrases and unordered term pairs within max distance `k`.
  **短语与邻近查询**：基于词项位置表实现精确短语与指定窗口内的邻近匹配。
- **Delta-Gap Compression Stats**: Computes raw vs delta-gap encoded byte estimates for posting lists.
  **差值编码统计**：估算倒排表差值间隔压缩后的字节节省率。
- **Explainable Scoring**: Returns matched positions, TF-IDF scores, and per-clause boolean match traces.
  **可解释得分**：输出命中位置、TF-IDF 得分与子句匹配拆解。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `boolean_search` | Execute `AND`/`OR`/`NOT` and quoted-phrase boolean queries over documents. |
| `phrase_search` | Find documents containing an exact ordered phrase with character/token positions. |
| `proximity_search` | Match documents where two terms occur within `max_distance` tokens. |
| `posting_stats` | Compute delta-gap posting list compression stats and top frequent terms. |
| `explain_boolean` | Explain term hits, TF-IDF score, and matching positions for one document. |

## CLI Usage / 命令行用法

```bash
python -m src.inverted_idx_lab --list-tools
python -m src.inverted_idx_lab --tool proximity_search --args '{"documents": [{"id": "d1", "text": "alpha beta gamma delta"}], "term_a": "alpha", "term_b": "gamma", "max_distance": 3}'
```

## Python API Example / Python 调用示例

```python
from src.inverted_idx_lab import handle_tool

docs = [{"id": "d1", "text": "fast inverted index search"}, {"id": "d2", "text": "graph traversal engine"}]
out = handle_tool("boolean_search", {"documents": docs, "query": "inverted AND search AND NOT graph"})
print(out["ok"], out["result"]["matched_ids"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
