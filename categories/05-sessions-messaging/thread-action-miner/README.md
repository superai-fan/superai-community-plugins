# Thread Action Miner / 会话行动项提取器

Pure-Python 3.12 stdlib offline miner that extracts structured action items, owners, deadlines, decisions, open questions, and blockers from conversation transcripts.
纯 Python 3.12 标准库离线插件，从双语会议或对话记录中提取行动项、负责人、截止日期、决策、开放问题与阻塞项。

- Homepage: <https://superai.fan/plugins/thread-action-miner>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bilingual Extraction**: Parses EN/ZH speaker-attributed transcripts (with optional timestamps) to surface actions, decisions, open questions, and blockers.
  **双语提取**：解析带说话人（及可选时间戳）的中英文会话文本，识别行动项、决策、待确认问题与阻塞点。
- **Due Date Normalization**: Converts relative expressions (`tomorrow`, `next Friday`, `EOW`, `明天`, `下周三`, `N天后`) and explicit dates into ISO `YYYY-MM-DD`.
  **日期归一化**：将相对与显式截止时间表述统一转换为 ISO 日期格式。
- **Confidence & Unassigned Detection**: Scores each extracted action item, flags unassigned work, and suggests candidate owners.
  **置信度与未指派检测**：为每条行动项计算置信度，标记缺少负责人或日期的任务并给出候选建议。
- **Deduplication & Checklist Rendering**: Merges overlapping tasks via token/CJK-bigram similarity and outputs Markdown or JSON checklists.
  **去重与清单输出**：基于词与中文二元组相似度合并重复任务，输出 Markdown 或 JSON 待办清单。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `mine_thread_items` | Extract actions, decisions, open questions, and blockers from a transcript. |
| `normalize_due_date` | Normalize a relative or explicit EN/ZH due phrase against a reference date. |
| `find_unassigned_actions` | List unassigned action items with risk flags and suggested owners. |
| `deduplicate_actions` | Merge duplicate action items using bilingual Jaccard similarity. |
| `render_checklist` | Render mined items as a structured Markdown or JSON checklist. |

## CLI Usage / 命令行用法

```bash
python -m src.thread_action_miner --list-tools
python -m src.thread_action_miner --tool normalize_due_date --args '{"phrase": "next Friday", "reference_date": "2026-05-04"}'
```

## Python API Example / Python 调用示例

```python
from src.thread_action_miner import handle_tool

out = handle_tool(
    "mine_thread_items",
    {
        "transcript": "Alice: Bob will ship the API guide by Friday.\nBob: Agreed, we will adopt v2 schema.",
        "reference_date": "2026-05-04",
    },
)
print(out["ok"], out["result"]["counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
