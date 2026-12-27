# Tech Doc Style Skill / 技术文档风格技能包

Pure-Python 3.12 stdlib technical documentation style linter, readability scorer, bilingual parity checker, and edit suggester.
纯 Python 3.12 标准库实现的技术文档风格检查、可读性评分、双语一致性校验与修改建议技能包。

- Homepage: <https://superai.fan/plugins/doc-style-skill>
- License: MIT

## Features / 核心功能

- **Structure Auditing**: Checks heading hierarchy (no skipped levels), single `H1`, fenced code-block balance, and missing language tags.
  **结构审计**：检查标题层级、单 H1 规范、代码块闭合与语言标识。
- **Prose Clarity Audit**: Detects passive voice, long sentences, filler/weasel words, and potentially undefined acronyms.
  **语言风格审计**：识别被动语态、超长句、空泛副词与未定义缩写。
- **Bilingual Parity Check**: Compares EN and ZH docs for aligned heading, code-block, and link counts.
  **双语一致性校验**：比对中英文版本的标题、代码块与链接数量。
- **Readability Scoring**: Produces a 0-100 readability score (`A`-`D`).
  **可读性评分**：量化文档清晰度与规范度。
- **Edit Suggestions**: Lists concrete, line-indexed rewrite suggestions.
  **修改建议输出**：给出可定位到行号的改写建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_markdown_structure` | Audit heading hierarchy, H1 count, and code-block fences/language tags. |
| `audit_prose_style` | Audit passive voice, sentence length, weasel words, and acronyms. |
| `check_bilingual_parity` | Compare EN and ZH docs for heading, code-block, and link parity. |
| `score_readability` | Compute overall documentation readability score (0-100, Grade A-D). |
| `suggest_doc_edits` | Generate prioritized line-level edit suggestions. |

## CLI Usage / 命令行用法

```bash
python -m src.doc_style_skill --list-tools
python -m src.doc_style_skill --tool score_readability --args '{"markdown": "# Title\n\nShort active sentence.\n"}'
```

## Python API Example / Python 调用示例

```python
from src.doc_style_skill import handle_tool

out = handle_tool("audit_prose_style", {"markdown": "Simply run the build; it can easily be verified by users."})
print(out["ok"], len(out["result"]["findings"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
