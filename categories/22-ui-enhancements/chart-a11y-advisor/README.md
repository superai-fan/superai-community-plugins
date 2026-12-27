# Accessible Data Visualization Advisor (`superai-chart-a11y-advisor`)

## English

Pure Python 3.12 standard-library MCP plugin for auditing data visualizations against WCAG accessibility guidelines, generating bilingual EN/ZH screen-reader alt-text summaries, checking series palette contrast, and building zero-CDN HTML5 fallback tables.

### Tools

- `audit_chart_a11y`: Audit chart specs for color-only multi-series encoding, dense axis labels, missing alt-text/fallback table, weak color contrast against background, and excessive pie slices.
- `generate_chart_alt_text`: Compute trend direction, min/max, peak label, and mean per series and generate concise and detailed bilingual EN/ZH screen-reader alt-text.
- `build_fallback_table_html`: Render a self-contained, zero-CDN, WCAG-accessible HTML5 data table with `<caption>`, `<th scope="col">`, `<th scope="row">`, and tabular numeric alignment.
- `check_palette_contrast`: Compute WCAG 2.1 relative luminance contrast ratios for hex colors against the background and suggest safe accessible replacements when below 3:1.

### CLI Usage

```bash
python -m src.chart_a11y_advisor --list-tools
python -m src.chart_a11y_advisor --tool audit_chart_a11y --args '{"chart_type":"line","title":"Revenue","labels":["Q1","Q2","Q3"],"series":[{"name":"2025","color":"#2563eb","values":[10,14,18]},{"name":"2026","color":"#dc2626","values":[12,19,26]}]}'
python -m src.chart_a11y_advisor --tool generate_chart_alt_text --args '{"chart_type":"bar","title":"Signups","labels":["Jan","Feb","Mar"],"series":[{"name":"Web","values":[100,140,210]}]}'
python -m src.chart_a11y_advisor --tool build_fallback_table_html --args '{"title":"Signups","labels":["Jan","Feb"],"series":[{"name":"Web","values":[100,140]}]}'
python -m src.chart_a11y_advisor --tool check_palette_contrast --args '{"colors":["#0072b2","#facc15"],"background":"#ffffff"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的数据可视化无障碍与替代文本顾问，零外部依赖、零 CDN 资源。

### 工具列表

- `audit_chart_a11y`：检测图表纯颜色区分、背景对比度不足、标签过密、饼图切片过多以及缺少替代文本/数据回退表等无障碍缺陷。
- `generate_chart_alt_text`：基于数值序列自动计算趋势、极值与均值，生成简版与详版中英双语读屏替代文本。
- `build_fallback_table_html`：导出零 CDN、自包含的语义化 HTML5 数据回退表。
- `check_palette_contrast`：计算 WCAG 2.1 相对亮度与对比度，并为低对比度配色推荐安全替代色。

### 命令行用法

```bash
python -m src.chart_a11y_advisor --list-tools
python -m src.chart_a11y_advisor --tool check_palette_contrast --args '{"colors":["#0072b2","#e69f00"],"background":"#ffffff"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
