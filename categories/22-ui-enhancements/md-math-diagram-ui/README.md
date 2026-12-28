# Markdown Math & Diagram Preview UI / Markdown 公式与图表预览器

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin for inspecting Markdown documents containing math spans, fenced code blocks, and Mermaid diagrams, and rendering self-contained preview cards with zero external CDNs:

- **`inspect_markdown`**: Detects code fences (backtick/tilde), Mermaid diagram types, display math (`$$...$$`), and inline math (`$...$`), ignoring escaped `\$` and code spans. Reports unclosed delimiters and unbalanced braces.
- **`render_preview_html`**: Builds a 100% self-contained HTML preview card (inline CSS, dark/light theme, strictly escaped text, zero external scripts or stylesheets).
- **`extract_outline`**: Produces heading tree, slug anchors, word count, reading time estimate, and block counts.

### CLI Usage

```bash
python -m src.md_math_diagram_ui --list-tools
python -m src.md_math_diagram_ui --tool inspect_markdown --args '{"markdown":"# Demo\n$E=mc^2$"}'
```

## 中文

纯 Python 3.12 标准库实现的 Markdown 公式与图表预览 MCP 插件，完全自包含、无任何外部 CDN 依赖：

- **`inspect_markdown`**：识别代码围栏、Mermaid 图表类型、块级公式（`$$...$$`）与行内公式（`$...$`），正确跳过转义 `\$` 与代码段，并校验定界符与花括号配对。
- **`render_preview_html`**：生成完全自包含的 HTML 预览卡片（内联 CSS，支持深浅主题，严格 HTML 转义）。
- **`extract_outline`**：提取标题大纲、锚点 slug、字数、预计阅读时长与块统计信息。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
