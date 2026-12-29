# Conversion Funnel & Cohort Flow SVG Lab (`svg-funnel-chart`)

**转化漏斗与阶段流失纯 SVG 渲染工坊** — Pure Python 3.12 stdlib engine computing step-to-step conversion, drop-off, and cohort deltas, rendering crisp zero-CDN SVG funnel charts in light or dark theme.

## MCP Tools

- `compute_funnel_metrics`: calculates overall conversion rate, step-to-step retention, drop-off counts/percentages, and identifies the biggest leak stage.
- `render_funnel_svg`: generates a self-contained SVG funnel chart (`stepped` trapezoid or `horizontal` bars) with light/dark themes.
- `compare_funnel_cohorts`: compares baseline vs candidate funnels reporting per-stage conversion lift in percentage points.
- `render_funnel_markdown`: produces a compact Markdown funnel conversion and drop-off summary table.

## CLI Usage

```bash
python -m src.svg_funnel_chart --list-tools
python -m src.svg_funnel_chart --tool compute_funnel_metrics --args '{"stages": [{"label": "Visit", "value": 1000}, {"label": "Signup", "value": 250}]}'
```

## 中文说明

纯 Python 标准库转化漏斗图引擎，支持阶梯梯形与水平条形两种零依赖 SVG 布局，自动标出最大流失环节并提供双人群转化率对比分析。
