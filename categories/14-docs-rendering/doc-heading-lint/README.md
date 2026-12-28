# Markdown Heading Hierarchy & Style Auditor (`doc-heading-lint`)

**Markdown 标题层级编号与风格规范校验器** — Pure Python 3.12 stdlib heading linter that skips fenced code blocks, flags hierarchy/style issues, builds structured outlines, and safely adds or strips hierarchical section numbers.

## MCP Tools

- `lint_headings`: audits missing H1, multiple H1s, skipped levels, duplicate titles, trailing punctuation, max depth, and empty headings.
- `auto_number_headings`: applies clean hierarchical numbering (`1.`, `1.1`, `1.1.1`) starting at a configurable heading level (default H2).
- `strip_heading_numbers`: removes existing numeric prefixes (`1.2`, `2.`) from headings while preserving code fences.
- `extract_heading_outline`: returns a tree-like outline list and indented Markdown summary.

## CLI Usage

```bash
python -m src.doc_heading_lint --list-tools
python -m src.doc_heading_lint --tool lint_headings --args '{"markdown": "# Title\n\n### Skipped\n"}'
```

## 中文说明

纯 Python 标准库 Markdown 标题规范审计工具，跳过代码块，检查跳级、重名、标点与过深层级，并支持无损自动编号、去编号和大纲提取。
