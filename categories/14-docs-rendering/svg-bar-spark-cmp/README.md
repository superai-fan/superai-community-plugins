# Bullet Chart & Target-Benchmark SVG Lab (`svg-bar-spark-cmp`)

**子弹图与目标达成对比纯 SVG 工坊** — Pure Python 3.12 stdlib engine rendering Stephen-Few bullet charts (qualitative bands, actual value bar, and comparative target marker) as standalone zero-CDN SVGs alongside KPI attainment tables.

## MCP Tools

- `score_bullet_metrics`: computes target attainment %, gap-to-target, qualitative rating (`poor`, `satisfactory`, `good`), and pass/fail flags.
- `render_bullet_svg`: renders a multi-row horizontal bullet chart SVG in `light` or `dark` theme with legends and zero external assets.
- `render_bullet_markdown`: emits a Markdown KPI attainment and benchmark status table.
- `compare_bullet_periods`: compares previous vs current KPI bullet metrics reporting delta and momentum status.

## CLI Usage

```bash
python -m src.svg_bar_spark_cmp --list-tools
python -m src.svg_bar_spark_cmp --tool score_bullet_metrics --args '{"metrics": [{"label": "SLA", "actual": 99.4, "target": 99.5, "ranges": [95, 99, 100]}]}'
```

## 中文说明

纯 Python 标准库子弹图引擎，支持三档背景区间（差/良/优）、实际值柱条、目标刻度线渲染，输出零外部依赖暗亮双主题 SVG 及 KPI 达成报告。
