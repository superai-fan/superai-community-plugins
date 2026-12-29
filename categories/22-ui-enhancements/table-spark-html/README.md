# Data Table with Inline SVG Sparklines (`table-spark-html`)

内嵌迷你趋势图的高密数据表渲染器。

Pure Python 3.12 stdlib generator that turns multi-row numeric series into accessible, self-contained, zero-CDN HTML tables complete with crisp inline SVG sparklines (line/area/bar), period-over-period delta stats, min/max markers, and conditional status badges.

纯 Python 3.12 标准库实现的零依赖渲染器，将多行时序指标编译为可访问、零外部 CDN 的 HTML 数据表，内嵌折线/面积/柱状 SVG 迷你趋势图、环比涨跌、极值标记与条件状态徽章。

## MCP Tools / 工具列表

1. **`render_sparkline_svg`**: Builds a standalone accessible inline SVG sparkline (`line`, `area`, or `bar` variant) with trend color, min/max dots, and ARIA summary label.
   生成独立的内嵌 SVG 迷你趋势图（支持 `line`/`area`/`bar`），包含趋势色、极值端点及 ARIA 摘要标签。
2. **`compute_series_stats`**: Computes latest, start, min, max, mean, absolute delta, percentage change, and trend direction for each metric row.
   计算每行指标的最新值、起始值、极值、均值、变化量、百分比变动与趋势方向。
3. **`evaluate_status_badge`**: Evaluates conditional badge rules (`gte`, `lte`, `gt`, `lt`, `eq`) against a numeric value to return label and semantic tone (`ok`, `warn`, `danger`, `info`).
   按条件阈值规则为指标生成语义化状态徽章标签与色调（`ok`/`warn`/`danger`/`info`）。
4. **`render_spark_table_html`**: Compiles rows into a full semantic HTML5 `<table>` (with `<caption>`, `<th scope="col|row">`, responsive scroll wrapper, embedded CSS, light/dark parity, inline SVG sparklines, and status badges). Zero external CDNs.
   将多行指标与可选阈值规则渲染为完整的语义化 HTML5 数据表，自带响应式滚动容器、明暗主题样式、内嵌 SVG 趋势图与徽章，零外部 CDN。

## CLI Usage / 命令行用法

```bash
python -m src.table_spark_html --list-tools
python -m src.table_spark_html --tool render_sparkline_svg --args '{"values":[12,18,15,24,30],"variant":"area"}'
python -m src.table_spark_html --tool compute_series_stats --args '{"rows":[{"label":"API","values":[10,12,15]}]}'
python -m src.table_spark_html --tool evaluate_status_badge --args '{"value":98.5,"rules":[{"op":"gte","threshold":99,"label":"Healthy","tone":"ok"},{"op":"lt","threshold":99,"label":"Watch","tone":"warn"}]}'
python -m src.table_spark_html --tool render_spark_table_html --args '{"title":"Metrics","rows":[{"label":"Latency","unit":"ms","values":[120,115,110,98]}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
