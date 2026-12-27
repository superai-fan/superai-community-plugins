# Multi-Series Chart Palette & Legend Auditor (`superai-chart-color-audit`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing categorical, sequential, and diverging chart color palettes across WCAG background contrast, CVD (protanopia/deuteranopia/tritanopia) separability, monotonicity, legend readability, and marker fallbacks.

### Tools

- `audit_chart_palette`: Evaluate a list of hex colors under `categorical`, `sequential`, or `diverging` rules including pairwise CVD distance and luminance ordering.
- `suggest_marker_fallbacks`: Pair each series color with a distinct shape marker, line dash array, and hatch pattern for non-color redundancy.
- `audit_legend_clarity`: Check legend entries for count overload, duplicate names, long labels, and weak swatch contrast.
- `render_palette_preview_svg`: Export a zero-CDN inline SVG preview showing normal colors, simulated deuteranopia colors, and assigned marker shapes.

### CLI Usage

```bash
python -m src.chart_color_audit --list-tools
python -m src.chart_color_audit --tool audit_chart_palette --args '{"colors":["#0072b2","#d55e00","#009e73","#cc79a7"],"palette_type":"categorical"}'
python -m src.chart_color_audit --tool suggest_marker_fallbacks --args '{"series_names":["Web","Mobile","API"]}'
python -m src.chart_color_audit --tool audit_legend_clarity --args '{"items":[{"label":"Web","color":"#0072b2"},{"label":"API","color":"#d55e00"}]}'
python -m src.chart_color_audit --tool render_palette_preview_svg --args '{"colors":["#0072b2","#d55e00","#009e73"]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的多序列图表配色区分度与图例审计器，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_chart_palette`：审计分类、顺序、发散型配色的背景对比度、色觉障碍模拟距离（红/绿/蓝盲）以及亮度单调性。
- `suggest_marker_fallbacks`：为每个系列自动分配不同的点形状、虚线样式与填充纹理作为非颜色冗余编码。
- `audit_legend_clarity`：检测图例项过多、重名、过长及色块对比度不足。
- `render_palette_preview_svg`：导出零 CDN 的内联 SVG 对比预览图（原色 vs 绿盲模拟）。

### 命令行用法

```bash
python -m src.chart_color_audit --list-tools
python -m src.chart_color_audit --tool audit_chart_palette --args '{"colors":["#1d4ed8","#dc2626"],"palette_type":"categorical"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
