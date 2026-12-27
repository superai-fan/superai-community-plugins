# Dialog Intent Route / 多轮意图识别与路由

Bilingual Chinese/English multi-turn intent and slot classifier with confidence scoring and structured plugin routing recommendations.

中英双语多轮对话意图与槽位分类器，支持置信度评分、上下文意图继承与结构化插件路由输出。

## Features / 核心特性

- **Bilingual Intent Scoring**: Weighted phrase/keyword rules covering chat compaction, search, export, branching, deduplication, security audit, workflow, and memory.
- **Structured Slot Extraction**: Extracts dates, export formats, token budgets, tags, quoted phrases, languages, and URLs.
- **Multi-Turn Context Carryover**: Short follow-up turns inherit prior conversation intent with decayed confidence.
- **Routing Output**: Returns `target_plugin`, `target_category`, `confidence`, `needs_clarification`, and fallback candidates.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `classify_intent` | Classify a single utterance into ranked bilingual intents with confidence scores. |
| `extract_slots` | Extract typed slots (format, date, token budget, tags, quoted text, language). |
| `route_conversation` | Perform multi-turn intent + slot analysis and emit plugin routing output. |

## CLI Usage / 命令行用法

```bash
python -m src.dialog_intent_route --list-tools
python -m src.dialog_intent_route --tool classify_intent --args '{"text":"Please export this chat as HTML"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "route_conversation",
    {
        "messages": [
            {"role": "user", "content": "帮我把这段长对话导出为 markdown 文件"},
        ]
    },
)
assert res["ok"] is True
assert res["result"]["target_plugin"] == "superai-chat-export-studio"
```

## Links & License

- Homepage: https://superai.fan/plugins/dialog-intent-route
- Community: https://github.com/superai-fan
- License: MIT
