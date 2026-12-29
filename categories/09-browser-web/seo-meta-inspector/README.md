# SEO Meta Inspector / SEO 与元数据体检器

Pure-Python 3.12 stdlib HTML SEO auditor inspecting meta tags, OpenGraph, Twitter Cards, JSON-LD structured data, heading hierarchy, and image alt coverage to generate scored actionable reports.

纯 Python 3.12 标准库 HTML SEO 审计工具，全面检查 Meta 标签、OpenGraph、Twitter Card、JSON-LD、标题层级与图片 alt 覆盖率并生成评分报告。

## Features / 核心特性

- **Meta & Social Tag Audit**: Checks `<title>`, `<meta name="description">`, `canonical`, `viewport`, `robots`, `<html lang>`, charset, OpenGraph (`og:*`), and Twitter Card (`twitter:*`).
- **JSON-LD Validator**: Safely parses `<script type="application/ld+json">` blocks and reports `@type`, `@context`, and syntax errors.
- **Heading Hierarchy Checker**: Detects missing `<h1>`, multiple `<h1>`, empty headings, and skipped heading levels (e.g., `h1` → `h3`).
- **Image Alt Coverage Scorer**: Calculates descriptive vs. decorative vs. missing `alt` ratios plus missing dimension attributes.
- **Actionable Score Report**: Computes a 0–100 score with `critical`, `warning`, and `info` findings.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `inspect_seo` | Run full SEO, OpenGraph, Twitter Card, JSON-LD, heading, and image audit with score. |
| `check_headings` | Inspect `h1`–`h6` hierarchy and flag missing/multiple `h1` or skipped levels. |
| `audit_images` | Score image `alt` coverage and flag missing dimensions or alt attributes. |
| `parse_json_ld` | Extract and validate `<script type="application/ld+json">` blocks. |

## CLI Usage / 命令行用法

```bash
python -m src.seo_meta_inspector --list-tools
python -m src.seo_meta_inspector --tool inspect_seo --args '{"html":"<html lang=\"en\"><head><title>Example SEO Guide Page</title></head><body><h1>Main</h1></body></html>"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool("check_headings", {"html": "<h1>Title</h1><h3>Skipped</h3>"})
assert res["ok"] is True
assert res["result"]["issue_count"] == 1
```

## Links & License

- Homepage: https://superai.fan/plugins/seo-meta-inspector
- Community: https://github.com/superai-fan
- License: MIT
