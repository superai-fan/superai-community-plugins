# Markdown Abbreviation & Hover-Title Gen (`md-gloss-linker`)

**Markdown 术语缩写解释与标题标注器** — Pure Python 3.12 stdlib engine managing Python-Markdown / MkDocs abbreviation syntax (`*[API]: Application Programming Interface`), auditing missing or unused definitions, and rendering accessible HTML `<abbr title="...">` hover annotations safely outside code fences.

## MCP Tools

- `extract_abbreviations`: parses existing `*[TERM]: definition` lines and reports duplicate or blank definitions.
- `inject_abbreviation_defs`: appends sorted deduplicated `*[TERM]: definition` lines for terms actually used in document prose.
- `render_abbr_html`: converts prose occurrences of defined abbreviations into escaped HTML `<abbr title="...">TERM</abbr>` tags (skipping code fences and inline code).
- `audit_abbreviations`: flags uppercase acronyms missing definitions, unused abbreviation defs, and duplicates.

## CLI Usage

```bash
python -m src.md_gloss_linker --list-tools
python -m src.md_gloss_linker --tool inject_abbreviation_defs --args '{"markdown": "Our SLA is strict.", "definitions": {"SLA": "Service Level Agreement"}}'
```

## 中文说明

纯 Python 标准库 Markdown 缩写定义标注工具，跳过代码块管理 `*[ACR]: 全称` 定义、检查未定义或未用项并渲染无障碍 HTML `<abbr>` 悬浮提示。
