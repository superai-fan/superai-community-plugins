# Meeting Notes Linter / 会议纪要规范检查器

Pure-Python 3.12 stdlib linter and auto-scaffolder enforcing completeness and hygiene invariants on Markdown meeting notes.
纯 Python 3.12 标准库 Markdown 会议纪要完整性规范检查与缺失章节自动补全插件。

- Homepage: <https://superai.fan/plugins/meeting-notes-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **7-Invariant Structure Check**: Verifies date, attendees, context/agenda, decisions, action items, parking lot, and next-meeting/follow-up cues across EN/ZH headings.
  **七项结构规范检查**：兼容中英文标题，检查日期、参会人、背景、决策、行动项、待议事项与下次同步信息。
- **Action-Item Hygiene**: Checks every checklist bullet (`- [ ] ...`) for an owner (`@name` / `owner:`) and a target due date (`YYYY-MM-DD`).
  **行动项规范校验**：逐条校验待办是否具备负责人与截止日期。
- **Placeholder Detection**: Flags unresolved template leftovers such as `TBD`, `TODO`, `YYYY-MM-DD`, `<owner>`, or `待补充`.
  **占位符残留检测**：定位尚未填完的模板标记。
- **Auto-Scaffold Missing Sections**: Appends clean, ready-to-fill Markdown sections for every missing invariant and generates full templates.
  **缺失章节自动补全**：为不合规纪要补齐标准章节或生成全新模板。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_meeting_notes` | Audit Markdown meeting notes across structure, action hygiene, and placeholders. |
| `check_action_item_hygiene` | Validate checklist items for explicit owners and ISO due dates. |
| `scaffold_missing_sections` | Append missing standard sections to an existing meeting notes draft. |
| `generate_notes_template` | Generate a clean EN or ZH meeting notes Markdown template. |
| `render_lint_report` | Format a lint_meeting_notes result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_notes_lint --list-tools
python -m src.meeting_notes_lint --tool lint_meeting_notes --args '{"markdown": "# Sprint Sync\n- [ ] Update docs"}'
```

## Python API Example / Python 调用示例

```python
from src.meeting_notes_lint import handle_tool

out = handle_tool(
    "lint_meeting_notes",
    {
        "markdown": (
            "# Weekly Ops\n"
            "- Date: 2026-05-04\n"
            "- Attendees: Alice, Bob\n\n"
            "## Context\nReview alerts.\n\n"
            "## Decisions\n- Keep canary at 10%.\n\n"
            "## Action Items\n- [ ] Verify latency — @Bob (due: 2026-05-08)\n\n"
            "## Parking Lot\n- None.\n"
        ),
    },
)
print(out["ok"], out["result"]["score"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
