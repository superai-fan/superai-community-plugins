# Cross Chat Search / 跨会话全文检索引擎

Offline BM25 full-text search engine for multi-session chat transcripts with role, date range, and tag filters plus snippet highlighting.

纯离线多会话聊天记录 BM25 全文检索引擎，支持角色、日期范围与标签过滤，并返回高亮摘要片段。

## Features / 核心特性

- **Bilingual BM25 Ranking**: Okapi BM25 scoring with Latin word tokens and CJK character bigrams.
- **Structured Filters**: Filter by `role`, `tags`, `date_from`, `date_to`, and `session_ids`.
- **Snippet Highlighting**: Produces compact context snippets with configurable highlight markers.
- **Context Window Lookup**: Retrieve surrounding messages for any hit inside a session.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `search_sessions` | Run BM25 search across sessions with role/date/tag filters and highlighted snippets. |
| `get_session_context` | Return a window of messages surrounding a specific message index in a session. |
| `build_index_stats` | Compute session count, message count, role distribution, date span, and top terms. |

## CLI Usage / 命令行用法

```bash
python -m src.cross_chat_search --list-tools
python -m src.cross_chat_search --tool build_index_stats --args '{"sessions":[{"id":"s1","messages":[{"role":"user","content":"hello"}]}]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "search_sessions",
    {
        "query": "deployment rollback",
        "sessions": [
            {
                "id": "s1",
                "title": "Ops",
                "tags": ["ops"],
                "messages": [
                    {"role": "user", "timestamp": "2026-12-01", "content": "Run deployment rollback plan."}
                ],
            }
        ],
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/cross-chat-search
- Community: https://github.com/superai-fan
- License: MIT
