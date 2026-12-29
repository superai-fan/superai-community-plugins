# Code Syntax Highlighting Palette Studio (`superai-syntax-theme-lab`)

Pure Python 3.12 stdlib code syntax theme generator, WCAG contrast auditor, and CVD separability checker.

纯 Python 3.12 标准库实现的代码语法高亮配色工坊，支持 WCAG 对比度与色觉障碍可区分度双重审计。

## Preset Themes / 内置主题

- `midnight_slate` (dark)
- `ocean_paper` (light)
- `amber_terminal` (dark)
- `nordic_frost` (dark)

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `get_syntax_preset` | Load a curated syntax highlighting preset with full token roles and audit summary. |
| `audit_syntax_theme` | Audit WCAG 2.1 contrast against editor background and Deuteranopia/Protanopia separability of core tokens and diffs. |
| `export_syntax_theme` | Export a syntax theme as CSS token classes (`--syn-*` + `.tok-*`) or editor JSON format. |
| `tune_comment_contrast` | Adjust comment and line-number hex tones to hit an exact WCAG contrast ratio against background. |

## CLI Usage / 命令行用法

```bash
python -m src.syntax_theme_lab --list-tools

python -m src.syntax_theme_lab --tool get_syntax_preset --args '{"preset": "midnight_slate"}'

python -m src.syntax_theme_lab --tool export_syntax_theme --args '{"preset": "ocean_paper", "format": "css"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
