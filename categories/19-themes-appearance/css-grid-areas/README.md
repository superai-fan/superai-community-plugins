# ASCII Template-Areas to CSS Grid Compiler (`superai-css-grid-areas`)

Pure Python 3.12 stdlib compiler transforming ASCII layout matrices into validated CSS `grid-template-areas` and zero-CDN HTML previews.

纯 Python 3.12 标准库实现的 ASCII 布局草图转 CSS Grid `grid-template-areas` 编译器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compile_grid_areas` | Parse an ASCII layout matrix, verify rectangular contiguous regions, and emit CSS Grid declarations. |
| `validate_grid_matrix` | Check ragged row lengths, non-rectangular/L-shaped areas, and invalid CSS area names. |
| `compile_responsive_grid` | Emit mobile-first CSS combining a default stacked layout with desktop ASCII breakpoint rules. |
| `render_grid_preview_html` | Render a self-contained zero-CDN HTML preview displaying each named grid region. |

## CLI Usage / 命令行用法

```bash
python -m src.css_grid_areas --list-tools

python -m src.css_grid_areas --tool compile_grid_areas --args '{"sketch": "header header header\nsidebar main main\nfooter footer footer"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
