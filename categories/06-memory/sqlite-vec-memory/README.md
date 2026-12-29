# SQLite Vector Memory (`superai-sqlite-vec-memory`)

Pure-Python 3.12 stdlib local long-term memory store combining **SQLite** persistence, **TF-IDF cosine similarity**, lexical term scoring, **Reciprocal Rank Fusion (RRF)**, tag filtering, and automatic **TTL expiry**.

纯 Python 3.12 标准库实现的本地长期记忆库，结合 **SQLite** 持久化、**TF-IDF 余弦相似度**、词法匹配、**RRF 融合排序**、标签过滤与 **TTL 自动过期清理**。

## Features / 核心特性

- **Hybrid RRF Ranking / 混合融合排序**: Combines lexical term coverage with TF-IDF cosine similarity using Reciprocal Rank Fusion (`k=60`).
- **Bilingual Tokenization / 中英双语分词**: Handles English words/numbers and CJK characters/bigrams without external NLP packages.
- **Tags & Namespaces / 标签与命名空间**: Isolate memories by `namespace` and filter queries by `tags`.
- **TTL Expiry / 自动过期**: Optional `ttl_seconds` automatically purges stale entries during reads, searches, and cleanup calls.
- **Parameterized SQL / 参数化查询**: Zero string-interpolated SQL; safe local storage via Python `sqlite3`.

## Tool Specs (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `memory_upsert` | Store or update a memory item with optional `id`, `namespace`, `tags`, `metadata`, `ttl_seconds`, and `db_path`. |
| `memory_search` | Run hybrid lexical + TF-IDF cosine search fused by RRF with optional `tags` and `top_k`. |
| `memory_list` | List non-expired memories in a `namespace`, optionally filtered by `tag`. |
| `memory_delete` | Delete a memory by `id` or purge expired memories (`purge_expired=true`). |

## CLI Usage / 命令行用法

```bash
python src/sqlite_vec_memory.py --list-tools
python src/sqlite_vec_memory.py --tool memory_upsert --args '{"content": "Prefer concise Python code", "tags": ["style"], "ttl_seconds": 3600}'
python src/sqlite_vec_memory.py --tool memory_search --args '{"query": "Python style", "top_k": 5}'
```

## Python API Example

```python
from sqlite_vec_memory import handle_tool

handle_tool("memory_upsert", {"content": "Release target is Friday", "tags": ["plan"], "db_path": "memory.sqlite3"})
res = handle_tool("memory_search", {"query": "Friday release", "tags": ["plan"], "db_path": "memory.sqlite3"})
print(res["result"]["hits"])
```

## Links & License

- Homepage: https://superai.fan/plugins/sqlite-vec-memory
- Repository: https://github.com/superai-fan
- License: MIT
