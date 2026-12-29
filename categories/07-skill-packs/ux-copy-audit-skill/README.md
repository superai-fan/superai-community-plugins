# UX Copy Audit Skill / UX 文案与无障碍审查技能包

Pure-Python 3.12 stdlib UX microcopy auditor, tone-consistency checker, accessibility wording linter, and bilingual rewrite advisor.
纯 Python 3.12 标准库实现的产品 UX 微文案与无障碍用语审查技能包。

- Homepage: <https://superai.fan/plugins/ux-copy-audit-skill>
- License: MIT

## Features / 核心功能

- **Microcopy Audit**: Checks `error`, `empty`, `confirmation`, `cta`, `label`, and `tooltip` strings for length budgets, jargon, blame phrasing, vague CTAs, and missing actionability.
  **微文案审计**：按界面元素类型检查长度、术语、指责语气与可执行性。
- **Tone Consistency**: Detects mixed CTA casing, trailing periods in buttons, exclamation overuse, and tone register drift.
  **语气一致性检测**：识别按钮大小写混用、标点不统一与感叹号过多问题。
- **Accessibility Wording**: Flags color-only instructions, directional cues, generic link labels, and ambiguous destructive actions.
  **无障碍用语检查**：识别仅靠颜色或方位的提示以及缺少上下文的链接文案。
- **Bilingual Rewrite Suggestions**: Provides crisp EN/ZH replacement patterns for common UI copy issues.
  **双语替换建议**：为常见问题输出简洁的中英文改写方案。
- **Markdown Audit Report**: Exports a structured review report for design and engineering collaboration.
  **评审报告导出**：生成可直接用于设计与研发走查的 Markdown 报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_microcopy` | Audit UI microcopy strings by type, locale, jargon, tone, and length. |
| `check_tone_consistency` | Check casing, punctuation, exclamation, and register consistency. |
| `check_a11y_wording` | Flag color-only, directional, and generic screen-reader wording. |
| `suggest_rewrites` | Suggest crisp bilingual EN/ZH rewrites for flagged strings. |
| `render_copy_audit_report` | Render a complete Markdown UX copy audit report. |

## CLI Usage / 命令行用法

```bash
python -m src.ux_copy_audit_skill --list-tools
python -m src.ux_copy_audit_skill --tool suggest_rewrites --args '{"entries": [{"id": "btn", "kind": "cta", "text": "Click here"}]}'
```

## Python API Example / Python 调用示例

```python
from src.ux_copy_audit_skill import handle_tool

out = handle_tool("check_a11y_wording", {"entries": [{"id": "tip", "text": "Click the red button on the left."}]})
print(out["ok"], len(out["result"]["findings"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
