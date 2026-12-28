# Executive KPI Metric Card SVG/HTML Studio (`superai-kpi-card-composer`)

## English

Pure Python 3.12 standard-library MCP plugin for rendering accessible zero-CDN KPI metric cards and dashboards with inline SVG sparklines, polarity-aware delta badges, target progress bars, and light/dark theme palettes.

### Tools

- `compute_kpi_stats`: Compute delta, percentage change, target attainment, trend direction, and series statistics.
- `build_sparkline_svg`: Render a crisp standalone inline SVG sparkline (`line`, `area`, or `bar`) with accessible `<title>` summary.
- `render_kpi_card`: Render a single KPI metric card in both HTML and inline SVG with light/dark theme support.
- `render_kpi_dashboard`: Compose multiple KPI cards into a self-contained zero-CDN responsive HTML5 dashboard page.

### CLI Usage

```bash
python -m src.kpi_card_composer --list-tools
python -m src.kpi_card_composer --tool compute_kpi_stats --args '{"label":"MRR","value":124000,"previous":112000,"target":150000,"history":[98,105,112,119,124]}'
python -m src.kpi_card_composer --tool build_sparkline_svg --args '{"values":[10,14,12,19,24],"style":"area"}'
python -m src.kpi_card_composer --tool render_kpi_card --args '{"label":"Latency p95","value":180,"previous":240,"unit":"ms","polarity":"lower_is_better","history":[260,240,210,195,180]}'
python -m src.kpi_card_composer --tool render_kpi_dashboard --args '{"title":"Executive Summary","cards":[{"label":"ARR","value":1.4,"previous":1.2,"prefix":"$","unit":"M","history":[1.0,1.1,1.2,1.4]}],"theme":"dark"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的高管 KPI 指标卡片与趋势迷你图工坊，零外部依赖、零 CDN 资源。

### 工具列表

- `compute_kpi_stats`：计算涨跌额、涨跌幅、目标达成率、趋势方向及序列统计指标。
- `build_sparkline_svg`：生成支持 `line`、`area`、`bar` 三种样式的独立内联 SVG 迷你趋势图。
- `render_kpi_card`：生成兼容无障碍与浅深双模的 HTML KPI 指标卡片。
- `render_kpi_dashboard`：组装多张 KPI 卡片为自包含、零 CDN 的响应式 HTML5 仪表盘。

### 命令行用法

```bash
python -m src.kpi_card_composer --list-tools
python -m src.kpi_card_composer --tool render_kpi_card --args '{"label":"活跃用户","value":8420,"previous":7800,"target":10000}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
