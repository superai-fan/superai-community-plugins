# HTML5 Outline & Semantics Auditor / HTML5 大纲与语义审计器

Pure-Python 3.12 stdlib HTML5 document outline, landmark, heading-hierarchy, and semantics auditor.
纯 Python 3.12 标准库 HTML5 文档大纲、语义地标与标题层级审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Heading Outline Extraction**: Builds a nested heading tree (`h1`-`h6`) and detects missing `h1`, multiple `h1` tags, empty headings, and skipped heading levels.
  **标题大纲提取**：构建 `h1`-`h6` 嵌套树，检测缺失/多个 `h1`、空标题及跳级标题。
- **Landmark & Document Semantics**: Verifies `<html lang>`, `<title>`, `<main>` uniqueness, `<header>`, `<nav>`, `<footer>`, and `<aside>` landmarks.
  **地标与文档语义**：校验 `<html lang>`、`<title>`、唯一 `<main>` 及常用语义地标完整性。
- **Media & ID Hygiene**: Flags images missing `alt` attributes, redundant `"image of"` alt prefixes, and duplicate element `id` values.
  **媒体与 ID 卫生检查**：识别缺失 `alt` 的图片、冗余 alt 描述及重复 `id`。
- **Markdown TOC Generation**: Exports the extracted heading outline as a clean nested Markdown table of contents.
  **Markdown 目录生成**：将提取的标题大纲转换为嵌套 Markdown 目录。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_outline` | Extract headings (`h1`-`h6`), nested tree, landmarks, and document meta from HTML. |
| `audit_heading_hierarchy` | Check single `h1`, empty headings, and skipped heading level transitions. |
| `audit_html_semantics` | Full semantics audit covering lang, title, landmarks, headings, image alt, and duplicate IDs. |
| `audit_image_alts` | Inspect all `<img>` tags for missing, empty, overly long, or redundant alt text. |
| `render_outline_markdown` | Render the HTML heading outline as a nested Markdown list/TOC. |

## CLI Usage / 命令行用法

```bash
python -m src.html_outline_audit --list-tools
python -m src.html_outline_audit --tool audit_html_semantics --args '{"html": "<html lang=\"en\"><head><title>Doc</title></head><body><main><h1>Hello</h1></main></body></html>"}'
```

## Python API Example / Python 调用示例

```python
from src.html_outline_audit import handle_tool

out = handle_tool("audit_heading_hierarchy", {"html": "<h1>Top</h1><h3>Skipped</h3>"})
print(out["ok"], out["result"]["skipped_levels"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
