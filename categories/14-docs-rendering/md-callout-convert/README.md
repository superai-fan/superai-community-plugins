# Cross-Platform Markdown Callout Converter (`md-callout-convert`)

**跨平台 Markdown 提示框语法转换器** — Pure Python 3.12 stdlib converter translating callout/admonition blocks seamlessly across GitHub Alerts, Obsidian, MkDocs/PyMdown, Docusaurus, and accessible HTML `<aside>` blocks while skipping fenced code blocks.

## MCP Tools

- `detect_callouts`: finds all callout blocks, source dialect, semantic kind, custom title, fold state, and line spans.
- `convert_callouts`: rewrites callouts in a Markdown document into `github`, `obsidian`, `mkdocs`, `docusaurus`, or `html`.
- `normalize_callout_kinds`: maps custom or synonym callout kinds (e.g. `danger`, `hint`, `faq`) onto canonical types.
- `summarize_callout_dialects`: returns dialect mix, kind counts, foldability metrics, and conversion portability advice.

## CLI Usage

```bash
python -m src.md_callout_convert --list-tools
python -m src.md_callout_convert --tool convert_callouts --args '{"markdown": "> [!NOTE]\n> Hello", "target_dialect": "docusaurus"}'
```

## 中文说明

自动识别并转换 GitHub `[!NOTE]`、Obsidian 折叠语法、MkDocs `!!!`/`???`、Docusaurus `:::tip` 以及 HTML `<aside>` 提示框，严格跳过代码块避免误改。
