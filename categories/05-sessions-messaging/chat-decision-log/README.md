# Chat Decision Log / 会话决策记录与替代台账

Pure-Python 3.12 stdlib decision-record extractor, supersession/reversal detector, and Markdown ledger exporter.
纯 Python 3.12 标准库会话决策提取、推翻替代检测与 Markdown 决策台账插件。

- Homepage: <https://superai.fan/plugins/chat-decision-log>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Decision Extraction**: Surfaces decisions with rationale (`because`/`由于`), alternatives (`instead of`/`替代`), owner, and ISO date hints from EN/ZH transcripts.
  **决策要素提取**：从双语会话中提取决议内容、决策理由、备选方案、负责人与日期。
- **Supersession & Reversal Ledger**: Links newer rulings that supersede, reverse, or update earlier ones via explicit IDs (`supersedes: DEC-001`) or lexical topic overlap + reversal cues.
  **替代与推翻追踪**：通过显式编号或主题重合加反转词自动构建决策演进链。
- **Active vs Historical Filtering**: Queries currently effective decisions by topic keyword or owner while keeping audit history intact.
  **生效决议检索**：按主题或负责人筛选当前有效决策，保留完整历史审计链。
- **Markdown & JSON Export**: Exports chronological decision ledgers with status badges (`active`/`superseded`/`reversed`).
  **多格式导出**：输出带状态标签的 Markdown 或 JSON 决策台账。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_decision_records` | Extract decisions with rationale, alternatives, owner, and date from transcript text. |
| `build_supersession_ledger` | Link superseded or reversed decisions across chronological records. |
| `query_active_decisions` | Filter ledger entries to active rulings matching optional topic/owner filters. |
| `detect_decision_conflicts` | Flag active decisions with high topic overlap and contradicting polarity. |
| `export_decision_log` | Render the decision ledger as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.chat_decision_log --list-tools
python -m src.chat_decision_log --tool extract_decision_records --args '{"transcript": "Alice: Decided to use JSONL because it streams easily instead of XML.", "default_date": "2026-05-04"}'
```

## Python API Example / Python 调用示例

```python
from src.chat_decision_log import handle_tool

out = handle_tool(
    "build_supersession_ledger",
    {
        "decisions": [
            {"id": "DEC-001", "text": "Decided to enable weekly backups.", "date": "2026-05-01"},
            {"id": "DEC-002", "text": "Reversing weekly backups; decided to enable daily backups.", "date": "2026-05-10", "supersedes": "DEC-001"},
        ],
    },
)
print(out["ok"], out["result"]["active_count"], out["result"]["superseded_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
