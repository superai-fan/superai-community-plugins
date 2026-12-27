# Code Card Beautifier / 代码分享卡片美化器

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin that turns code snippets into crisp, shareable SVG and HTML cards with zero external dependencies:

- **`render_svg_card`**: Produces a standalone SVG card with `macos` or `minimal` window chrome, optional title/filename, line numbers, lightweight syntax coloring, and theme/padding presets.
- **`render_html_card`**: Produces a 100% self-contained HTML card with inline CSS and escaped syntax-colored tokens.
- **`list_presets`**: Returns all available themes, chrome styles, padding presets, and supported languages.

### CLI Usage

```bash
python -m src.code_card_beautify --list-tools
python -m src.code_card_beautify --tool list_presets --args '{}'
```

## 中文

纯 Python 3.12 标准库实现的代码分享卡片美化 MCP 插件，零外部依赖：

- **`render_svg_card`**：生成独立 SVG 代码分享卡片，支持 `macos` / `minimal` 窗口栏、标题/文件名、行号、轻量语法着色及多套主题与内边距预设。
- **`render_html_card`**：生成完全自包含的 HTML 代码卡片（内联 CSS，严格转义）。
- **`list_presets`**：列出全部主题、边框风格、内边距预设与支持语言。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
