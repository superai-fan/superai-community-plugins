# Unicode Box, Banner & Flowchart Renderer (`ascii-table-art`)

**Unicode 框线流程图与字符表格工坊** — Zero-dependency pure Python 3.12 MCP plugin rendering CJK-width-aligned multi-column Unicode tables, vertical/horizontal flowcharts with labeled arrows, nested tree diagrams, and standalone zero-CDN HTML previews.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_unicode_table` | Render aligned multi-column bordered tables with CJK East Asian display width support. | 渲染兼容中日文宽字符的多列对齐框线表格。 |
| `render_flowchart` | Render vertical or horizontal box-drawn flowcharts with connecting arrows and edge labels. | 渲染纵向或横向带箭头与连线标注的字符流程图。 |
| `render_tree_diagram` | Render nested `{label, children}` hierarchies using Unicode or ASCII branch glyphs. | 渲染基于 Unicode/ASCII 分支符号的树形结构图。 |
| `export_art_html` | Wrap rendered Unicode diagrams inside a standalone zero-CDN monospace HTML preview. | 将字符排版图导出为零外部 CDN 的等宽 HTML 预览。 |

## CLI Usage / 命令行用法

```bash
python -m src.ascii_table_art --list-tools
python -m src.ascii_table_art --tool render_unicode_table --args '{"headers": ["Name", "Score"], "rows": [["Alice", 95], ["小林", 98]]}'
python -m src.ascii_table_art --tool render_flowchart --args '{"steps": [{"label": "Plan"}, {"label": "Build"}, {"label": "Ship"}], "orientation": "horizontal"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
