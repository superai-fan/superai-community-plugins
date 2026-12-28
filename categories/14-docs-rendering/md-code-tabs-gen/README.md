# Multi-Language Tabbed Code Block Forge (`md-code-tabs-gen`)

**跨平台多语言代码选项卡生成器** — Pure Python 3.12 stdlib engine compiling multi-language code snippets into MkDocs/PyMdown (`=== "Tab"`), Docusaurus (`<Tabs>`), Sphinx/MyST, or zero-JS pure-CSS radio-tab HTML blocks, plus dialect conversion.

## MCP Tools

- `render_code_tabs`: compiles a list of `{label, lang, code}` snippets into `mkdocs`, `docusaurus`, `myst`, or zero-JS `html`.
- `parse_mkdocs_tabs`: extracts MkDocs/PyMdown `=== "Label"` tab groups from Markdown text.
- `convert_mkdocs_to_docusaurus`: converts all MkDocs tab groups inside a Markdown document into Docusaurus `<Tabs>`/`<TabItem>` markup.
- `audit_code_tab_parity`: compares tab-group language coverage across a multi-group doc to flag missing languages.

## CLI Usage

```bash
python -m src.md_code_tabs_gen --list-tools
python -m src.md_code_tabs_gen --tool render_code_tabs --args '{"target": "mkdocs", "tabs": [{"label": "Python", "lang": "python", "code": "print(1)"}]}'
```

## 中文说明

纯 Python 标准库多语言代码选项卡编译器，支持 MkDocs、Docusaurus、MyST 及零 JS 纯 CSS HTML 选项卡生成、互转与语言覆盖一致性审计。
