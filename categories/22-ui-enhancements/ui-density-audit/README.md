# Dashboard Information-Density & Clutter QA (`ui-density-audit`)

仪表盘信息密度与视觉拥挤度审计器。

Pure Python 3.12 stdlib UX auditor evaluating declarative dashboard screen specs for **cognitive load & clutter**: KPI card count, concurrent chart series, competing primary CTAs, table column width, above-the-fold saturation, and estimated whitespace ratio — emitting actionable progressive-disclosure recommendations and a zero-CDN SVG load gauge.

纯 Python 3.12 标准库仪表盘 UX 审计工具，量化评估 KPI 卡片数、图表曲线总数、竞争性主操作按钮、表格列宽与留白率，输出渐进式披露优化建议与零外部 CDN 的 SVG 拥挤度仪表图。

## MCP Tools / 工具列表

1. **`audit_screen_density`**: Evaluates a dashboard widget specification against ergonomic thresholds (KPIs <= 6, primary CTAs <= 1, series/chart <= 5, table cols <= 8, whitespace >= 25%).
   按人机工效阈值全面评估仪表盘屏面拥挤度与视觉负荷。
2. **`compare_density_variants`**: Compares multiple layout drafts (e.g. before vs after refactor) showing density score delta and clutter reductions.
   对比多个布局方案的拥挤度得分变化与降噪收益。
3. **`suggest_progressive_disclosure`**: Classifies widgets into `above_fold`, `tab_or_section`, and `drawer_or_modal` tiers based on priority and cognitive weight.
   按优先级与认知权重将组件分层为首屏保留、二级页签与抽屉按需展开。
4. **`render_density_gauge_svg`**: Generates a zero-CDN inline SVG gauge chart visualizing the screen density score across balanced, busy, and overloaded bands.
   生成零外部 CDN 的 SVG 密度评分仪表图。

## CLI Usage / 命令行用法

```bash
python -m src.ui_density_audit --list-tools
python -m src.ui_density_audit --tool audit_screen_density --args '{"screen_name":"Overview","widgets":[{"type":"kpi","label":"MRR","priority":"high"},{"type":"chart","label":"Trend","series":3}]}'
python -m src.ui_density_audit --tool suggest_progressive_disclosure --args '{"widgets":[{"type":"kpi","label":"A","priority":"high"},{"type":"table","label":"Logs","priority":"low","columns":12}]}'
python -m src.ui_density_audit --tool render_density_gauge_svg --args '{"screen_name":"Exec","widgets":[{"type":"kpi","label":"Rev"}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
