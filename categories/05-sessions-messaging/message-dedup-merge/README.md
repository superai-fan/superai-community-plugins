# Message Dedup Merge / 多渠道消息去重合并

Normalize heterogeneous chat message threads across channels, detect exact and SimHash near-duplicate entries, and merge them into a single chronological timeline.

归一化多渠道聊天消息线程，基于精确哈希与 64 位 SimHash 检测重复及近似重复消息，并按时间线合并保留来源渠道记录。

## Features / 核心特性

- **Channel Normalization**: Standardizes role aliases (`human`→`user`, `bot`/`ai`→`assistant`), timestamps, sender names, and whitespace.
- **Exact + 64-bit SimHash Dedup**: Groups identical normalized messages and near-duplicates within a configurable Hamming distance threshold.
- **Chronological Merger**: Orders merged messages deterministically by ISO/epoch timestamp and records all contributing `channels`.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `normalize_messages` | Normalize message payloads from one or more channels into a unified schema. |
| `find_duplicates` | Identify exact and SimHash near-duplicate message groups with Hamming distance. |
| `dedup_and_merge` | Normalize, deduplicate, and chronologically merge multiple channel threads. |

## CLI Usage / 命令行用法

```bash
python -m src.message_dedup_merge --list-tools
python -m src.message_dedup_merge --tool normalize_messages --args '{"messages":[{"role":"human","text":"Hi","channel":"web"}]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "dedup_and_merge",
    {
        "threads": [
            {"channel": "web", "messages": [{"role": "user", "timestamp": "2026-12-01T10:00:00Z", "content": "Ship v2.0 today"}]},
            {"channel": "mobile", "messages": [{"role": "human", "timestamp": "2026-12-01T10:00:05Z", "content": "Ship v2.0 today"}]},
        ]
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/message-dedup-merge
- Community: https://github.com/superai-fan
- License: MIT
