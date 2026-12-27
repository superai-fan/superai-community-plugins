# HTML Clean Markdown / HTML 净洁转 Markdown

Pure-Python 3.12 stdlib converter that transforms noisy HTML pages into clean, structured Markdown while extracting key document metadata.

纯 Python 3.12 标准库实现的 HTML 转 Markdown 工具，可自动剔除页面噪声并提取结构化元数据。

## Features / 核心特性

- **Noise Stripping**: Removes `<script>`, `<style>`, `<noscript>`, `<nav>`, `<footer>`, `<aside>`, `<svg>`, `<iframe>`, `<form>`, and common ad/cookie/sidebar containers.
- **Rich Markdown Preservation**: Preserves headings (`h1`–`h6`), paragraphs, bold/italic/strikethrough, inline & fenced code blocks (with language detection), nested lists, blockquotes, links, images, horizontal rules, and GFM tables.
- **Safe URL Handling**: Resolves relative URLs against an optional `base_url` and neutralizes unsafe schemes (`javascript:`, `vbscript:`, `data:`).
- **Metadata Extraction**: Extracts title, description, author, keywords, canonical URL, OpenGraph fields, HTML language, word count, and heading outline.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `html_to_markdown` | Convert HTML to clean Markdown and return extracted metadata plus stats. |
| `extract_metadata` | Extract title, meta tags, canonical link, OpenGraph fields, and heading outline. |
| `strip_html_noise` | Return sanitized semantic HTML with scripts, styles, navigation, and ads removed. |

## CLI Usage / 命令行用法

```bash
python -m src.html_clean_markdown --list-tools
python -m src.html_clean_markdown --tool html_to_markdown --args '{"html":"<h1>Hello</h1><p>World</p>"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "html_to_markdown",
    {"html": "<article><h1>Guide</h1><p>Visit <a href='/docs'>docs</a>.</p></article>", "base_url": "https://example.com"},
)
assert res["ok"] is True
print(res["result"]["markdown"])
```

## Links & License

- Homepage: https://superai.fan/plugins/html-clean-markdown
- Community: https://github.com/superai-fan
- License: MIT
