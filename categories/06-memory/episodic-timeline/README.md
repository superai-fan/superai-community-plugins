# Episodic Timeline Journal (`superai-episodic-timeline`)

Pure-Python 3.12 stdlib chronological episodic memory journal backed by SQLite, with **temporal range search** and **daily / weekly rollup summaries**.

纯 Python 3.12 标准库实现的情景记忆时间线日志，基于 SQLite 持久化，支持 **时间范围/关键词/重要性检索** 以及 **每日/每周滚动摘要汇总**。

## Features / 核心特性

- **Chronological Journal / 时间线记录**: Stores timestamped episodes in normalized UTC ISO-8601 with `title`, `content`, `importance` (1–5), `tags`, and `entities`.
- **Temporal Range Search / 时间范围检索**: Filter by `start_time`, `end_time`, `query`, `tags`, and `min_importance` in ascending or descending order.
- **Daily & Weekly Rollups / 日报与周报汇总**: Groups events by `YYYY-MM-DD` or ISO week `YYYY-Www`, computing counts, average/max importance, top tags/entities, highlights, and compact markdown summaries.

## Tool Specs (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `episode_record` | Record or update a timestamped episodic memory entry. |
| `episode_search` | Query episodes within a temporal window with optional keyword, tag, and importance filters. |
| `episode_rollup` | Build daily or weekly rollup summaries across a time window. |

## CLI Usage / 命令行用法

```bash
python src/episodic_timeline.py --list-tools
python src/episodic_timeline.py --tool episode_record --args '{"title": "Schema v2 shipped", "content": "Migrated memory store cleanly", "importance": 5, "timestamp": "2026-12-20T09:00:00Z"}'
python src/episodic_timeline.py --tool episode_rollup --args '{"granularity": "daily"}'
```

## Python API Example

```python
from episodic_timeline import handle_tool

handle_tool("episode_record", {"title": "Kickoff", "content": "Planned Wave 1 plugins", "importance": 4, "db_path": "journal.sqlite3"})
summary = handle_tool("episode_rollup", {"granularity": "weekly", "db_path": "journal.sqlite3"})
print(summary["result"]["markdown"])
```

## Links & License

- Homepage: https://superai.fan/plugins/episodic-timeline
- Repository: https://github.com/superai-fan
- License: MIT
