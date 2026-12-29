# Redline Clause Diff / 条款修订红线追踪器

Pure-Python 3.12 stdlib contract/spec negotiation thread differ with clause edit tracking, conflict detection, and redline Markdown rendering.
纯 Python 3.12 标准库合同与规范协商条款红线差异追踪与冲突检测插件。

- Homepage: <https://superai.fan/plugins/redline-clause-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Clause Revision Tracking**: Tracks sequential edit proposals per `clause_id` across negotiation turns and records accepted, rejected, pending, and conflicting statuses.
  **条款修订追踪**：按条款编号记录多轮提案，区分已接受、已拒绝、待定与冲突修订。
- **Word-Level Redline Diff**: Uses stdlib `difflib.SequenceMatcher` to emit inline `[-deleted-]` / `{+added+}` Markdown markup.
  **词级红线标记**：生成清晰的删除与新增内联红线标记。
- **Conflict Detection**: Flags clauses with multiple competing unresolved edits from different parties.
  **多方冲突检测**：识别同一条款上来自不同参与方的竞争性未决修订。
- **Clean Final Text Assembly**: Compiles the resulting final clause text by applying accepted revisions onto the baseline spec.
  **终稿自动合成**：将已接受修订应用至基线条款生成终稿并导出 Markdown 或 JSON。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_word_redline` | Generate word-level `[-del-]` / `{+add+}` inline diff between two clause versions. |
| `track_clause_negotiation` | Process base clauses and negotiation turns into accepted/rejected/pending/conflicting status. |
| `detect_clause_conflicts` | Flag clauses with competing pending proposals from distinct authors. |
| `assemble_clean_clauses` | Apply accepted edits onto base clauses to emit the final clean specification. |
| `render_redline_markdown` | Render tracked negotiation state as redline Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.redline_clause_diff --list-tools
python -m src.redline_clause_diff --tool compute_word_redline --args '{"before": "Payment due in 30 days.", "after": "Payment due in 45 days."}'
```

## Python API Example / Python 调用示例

```python
from src.redline_clause_diff import handle_tool

out = handle_tool(
    "track_clause_negotiation",
    {
        "base_clauses": {"3.1": "Payment due in 30 days."},
        "events": [
            {"clause_id": "3.1", "author": "Vendor", "action": "propose", "text": "Payment due in 45 days."},
            {"clause_id": "3.1", "author": "Legal", "action": "accept"},
        ],
    },
)
print(out["ok"], out["result"]["clauses"]["3.1"]["status"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
