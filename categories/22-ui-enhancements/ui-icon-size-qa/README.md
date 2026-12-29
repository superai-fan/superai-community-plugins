# Icon-to-Text Optical Alignment & Size QA (`ui-icon-size-qa`)

图标与文字视觉尺寸对齐与基线审计器。

Pure Python 3.12 stdlib optical alignment auditor validating icon sizes paired with text font sizes, line heights, SVG `viewBox` ratios, stroke widths, and inline icon-label gaps — preventing fuzzy fractional SVG scaling and cramped visual spacing.

纯 Python 3.12 标准库实现的图标与文字视觉对齐审计工具，检查图标尺寸与字号/行高比例、SVG `viewBox` 整数倍缩放、描边粗细一致性及图标文字间距。

## MCP Tools / 工具列表

1. **`audit_icon_text_pairs`**: Evaluates icon-text pairs (`font_px`, `line_height_px`, `icon_px`, `viewbox_px`, `stroke_px`, `gap_px`, `grid_px`) flagging proportional mismatches, fractional scaling, heavy strokes, cramped gaps, and off-grid sizes.
   批量评估图标与文字配对参数，识别比例失衡、非整数缩放、描边过粗、间距局促及偏离像素网格问题。
2. **`recommend_optical_icon_size`**: Suggests an ideal grid-snapped icon size, gap, stroke width, and vertical alignment CSS for a given font size and line height.
   根据字号与行高推荐对齐像素网格的最佳图标尺寸、间距、描边及垂直对齐 CSS。
3. **`check_svg_scaling_ratio`**: Inspects SVG `viewBox` dimensions versus rendered width/height for aspect distortion and sub-pixel fractional scale factors.
   校验 SVG `viewBox` 与渲染宽高比及缩放倍率，防止拉伸畸变和发虚。
4. **`export_icon_alignment_css`**: Emits reusable CSS utility classes (`.icon-inline`, `.icon-sm/.md/.lg`) ensuring consistent inline-flex optical alignment.
   生成可复用的 CSS 工具类代码，确保全站图标与文字垂直居中一致。

## CLI Usage / 命令行用法

```bash
python -m src.ui_icon_size_qa --list-tools
python -m src.ui_icon_size_qa --tool audit_icon_text_pairs --args '{"pairs":[{"name":"btn","font_px":14,"line_height_px":20,"icon_px":16,"viewbox_px":24,"stroke_px":2,"gap_px":6}]}'
python -m src.ui_icon_size_qa --tool recommend_optical_icon_size --args '{"font_px":14,"line_height_px":20}'
python -m src.ui_icon_size_qa --tool check_svg_scaling_ratio --args '{"viewbox_w":24,"viewbox_h":24,"render_w":18,"render_h":18}'
python -m src.ui_icon_size_qa --tool export_icon_alignment_css --args '{"sizes":[14,16,20,24]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
