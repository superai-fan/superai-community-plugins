# Markdown Doc Outline (`md-doc-outline`)

Pure-Python 3.12 stdlib plugin for converting Markdown documents into structured heading outlines with unique anchors, print-ready self-contained HTML layouts suitable for Word/PDF export, and heading-split PPT slide-deck outlines.

## Features / 核心功能

- **`build_outline`**: Extracts ATX headings outside fenced code blocks, builds a nested outline tree, generates duplicate-safe anchor slugs, outputs Markdown TOC, and computes word count / estimated reading time.
- **`render_print_html`**: Renders Markdown (headings, lists, code blocks, blockquotes, tables, inline formatting, safe links) into a 100% self-contained HTML document with `@media print` CSS and escaped content. Zero external scripts, stylesheets, or iframes.
- **`split_slide_outline`**: Splits Markdown by a configurable heading level into structured slide JSON and slide-by-slide Markdown, extracting bullet points, code-block counts, and blockquote speaker notes.

## Usage / 使用方式

```bash
python src/md_doc_outline.py --list-tools
python src/md_doc_outline.py --tool build_outline --args '{"markdown":"# Title\n## Section A\nHello world"}'
```

## Links / 相关链接

- Homepage: https://superai.fan
- Repository: https://github.com/superai-fan

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
