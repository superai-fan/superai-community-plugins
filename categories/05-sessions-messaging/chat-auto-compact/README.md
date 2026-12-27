# Chat Auto Compact / 长对话自动压缩器

Pure Python 3.12 stdlib plugin for compacting long multi-turn conversations under a strict token budget while keeping system instructions, recent context, decisions, action items, and named entities intact.

纯 Python 3.12 标准库插件，用于在严格 token 预算下压缩长对话，同时保留系统指令、最近上下文、关键决策、待办事项与重要实体。

## Features / 核心特性

- **Sliding Window + Pinning**: Keeps system messages and the most recent `keep_last` turns verbatim.
- **Extractive Key-Point Scoring**: Scores older turns by decision cues, action cues, bilingual entity density (dates, versions, URLs, backtick identifiers), and term salience.
- **Bilingual Token Estimator**: Lightweight CJK + Latin token estimator with no external dependencies.
- **Zero-Trust Offline**: No network access, no external packages, no state mutation.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `compact_conversation` | Compact messages to fit `max_tokens`, returning summary bullets, retained messages, dropped count, and savings ratio. |
| `extract_key_points` | Extract ranked decisions, action items, and entities from a conversation transcript. |
| `estimate_tokens` | Estimate token usage per message and across the full transcript. |

## CLI Usage / 命令行用法

```bash
python -m src.chat_auto_compact --list-tools
python -m src.chat_auto_compact --tool estimate_tokens --args '{"messages":[{"role":"user","content":"Hello world 你好"}]}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "compact_conversation",
    {
        "messages": [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "We decided to use v2.1.0 by 2026-12-30."},
            {"role": "assistant", "content": "Acknowledged, TODO: update changelog."},
        ],
        "max_tokens": 120,
        "keep_last": 1,
    },
)
assert res["ok"] is True
```

## Links & License

- Homepage: https://superai.fan/plugins/chat-auto-compact
- Community: https://github.com/superai-fan
- License: MIT
