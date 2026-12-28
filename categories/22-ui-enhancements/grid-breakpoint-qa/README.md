# Responsive Layout Overflow & Reflow QA (`grid-breakpoint-qa`)

响应式断点溢出与 320px 重排审计器。

Pure Python 3.12 stdlib plugin that audits declarative CSS rules and component width specifications across standard viewports (`320px` to `1920px`) for horizontal-scroll overflow risks, fixed-width traps, and **WCAG 1.4.10 Reflow** compliance, and generates zero-CDN SVG diagnostic reports.

纯 Python 3.12 标准库实现的布局 QA 工具，用于检查声明式 CSS 与组件宽度规格在 `320px`–`1920px` 视口下的横向溢出风险、固定宽度陷阱及 WCAG 1.4.10 重排合规性，并输出零外部 CDN 的 SVG 诊断报告。

## MCP Tools / 工具列表

1. **`audit_reflow_320`**: Checks a list of component layout specs against the WCAG 1.4.10 320px reflow requirement (detects fixed `min_width`, `width`, `padding`, `columns`, and `allow_2d_scroll` exemptions).
   按 WCAG 1.4.10 标准检查组件在 320px 宽度下是否可无横向滚动重排，识别固定宽度/内边距/多列陷阱及合法二维滚动豁免（如数据表格、代码视窗）。
2. **`check_breakpoint_matrix`**: Evaluates component specs across a configurable set of breakpoints (`320, 375, 480, 640, 768, 1024, 1280, 1440, 1920`) and reports per-viewport overflow deltas, effective content width, and severity matrix.
   在多组视口断点上评估组件宽度与内边距组合，输出各断点溢出像素、可用内容宽度与风险矩阵。
3. **`scan_css_overflow_risks`**: Parses CSS text with stdlib regex/scanner (no external parser) to flag fixed pixel widths/min-widths, `100vw` scrollbar bugs, `white-space: nowrap` without ellipsis, unbreakable flex children, and oversized `grid-template-columns`.
   扫描原生 CSS 文本，定位固定像素宽度/最小宽度、`100vw` 滚动条溢出、`white-space: nowrap` 缺省略号、缺少 `min-width: 0` 的 flex 容器及超宽网格列定义。
4. **`render_breakpoint_report_svg`**: Generates a self-contained, zero-CDN inline SVG viewport chart visualizing component effective widths against breakpoint lines (`320px` highlighted as WCAG 1.4.10 threshold).
   生成零外部 CDN、可内嵌的 SVG 断点宽度与溢出诊断图，突出显示 320px WCAG 重排阈值线。

## CLI Usage / 命令行用法

```bash
python -m src.grid_breakpoint_qa --list-tools
python -m src.grid_breakpoint_qa --tool audit_reflow_320 --args '{"components":[{"name":"hero","min_width":480,"padding_x":24}]}'
python -m src.grid_breakpoint_qa --tool check_breakpoint_matrix --args '{"components":[{"name":"sidebar","width":360,"padding_x":16}],"breakpoints":[320,768,1280]}'
python -m src.grid_breakpoint_qa --tool scan_css_overflow_risks --args '{"css":".card { width: 420px; white-space: nowrap; }"}'
python -m src.grid_breakpoint_qa --tool render_breakpoint_report_svg --args '{"components":[{"name":"card","min_width":380,"padding_x":16}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
