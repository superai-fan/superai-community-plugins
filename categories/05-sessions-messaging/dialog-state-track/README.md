# Dialog State Tracker / 多轮对话状态追踪器

Pure-Python 3.12 stdlib multi-turn slot-filling, confirmation, correction, and state validation engine.
纯 Python 3.12 标准库多轮对话槽位填充、确认、修正覆盖与状态校验引擎。

- Homepage: <https://superai.fan/plugins/dialog-state-track>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Incremental State Updates**: Applies turn events (`intent`, `slots`, `confirm`, `reject`, `reset`) while recording full slot change lineage and override counts.
  **增量状态追踪**：支持意图切换、槽位填充、确认/拒绝及中途覆盖修正，保留变更记录。
- **Slot Validation**: Validates required slots, allowed enum values, regex patterns, integer/number bounds, and confirmation requirements.
  **槽位模式校验**：校验必填项、枚举值、正则、数值范围及待确认项。
- **Clarifying Prompts**: Generates focused follow-up prompts for the highest-priority missing, invalid, or unconfirmed slot.
  **澄清追问生成**：针对缺失、非法或未确认槽位生成下一步引导提示。
- **Transcript Parsing & Summary**: Extracts basic `key=value` / date / number / confirmation cues from free-form turns and emits structured completion summaries.
  **自由文本解析与摘要**：从多轮消息中提取槽位与确认信号并生成完成态摘要。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `update_dialog_state` | Apply a turn update (intent, slots, confirmation, correction) to an existing dialog state. |
| `track_conversation_slots` | Replay a list of turns against a slot schema and compute final state plus lineage. |
| `validate_dialog_state` | Validate required slots, types, enums, and confirmation status against a schema. |
| `next_clarifying_prompt` | Emit the next concise clarifying question based on missing or invalid slots. |
| `summarize_dialog_state` | Render a Markdown or JSON completion summary of the tracked state. |

## CLI Usage / 命令行用法

```bash
python -m src.dialog_state_track --list-tools
python -m src.dialog_state_track --tool validate_dialog_state --args '{"state": {"intent": "book", "slots": {"city": "Paris"}}, "schema": {"required": ["city", "date"]}}'
```

## Python API Example / Python 调用示例

```python
from src.dialog_state_track import handle_tool

out = handle_tool(
    "track_conversation_slots",
    {
        "schema": {"required": ["city", "date"], "slots": {"city": {"type": "string"}, "date": {"type": "date"}}},
        "turns": [
            {"role": "user", "intent": "book_trip", "slots": {"city": "Tokyo", "date": "2026-06-10"}},
            {"role": "user", "slots": {"city": "Osaka"}, "content": "Actually change city to Osaka."},
            {"role": "user", "content": "Yes, confirmed!"},
        ],
    },
)
print(out["ok"], out["result"]["state"]["slots"], out["result"]["state"]["confirmed"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
