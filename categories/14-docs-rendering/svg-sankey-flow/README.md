# Proportional Sankey Flow SVG Engine (`svg-sankey-flow`)

**比例桑基流向图纯 SVG 渲染引擎** — Pure Python 3.12 stdlib engine validating weighted DAG flows for conservation balance and rendering multi-stage Sankey flow diagrams with smooth cubic-Bezier ribbons as zero-CDN standalone SVGs.

## MCP Tools

- `validate_sankey_flows`: detects negative/zero weights, cycles, self-loops, and intermediate-node inflow/outflow conservation mismatches.
- `render_sankey_svg`: renders a multi-layer Sankey diagram as standalone light/dark SVG with proportional nodes, Bezier ribbons, and `<title>` tooltips.
- `summarize_sankey_metrics`: computes total flow volume, source/sink nodes, biggest ribbons, and per-node throughput.
- `render_sankey_markdown`: emits a Markdown summary table of all directed flow edges and share percentages.

## CLI Usage

```bash
python -m src.svg_sankey_flow --list-tools
python -m src.svg_sankey_flow --tool summarize_sankey_metrics --args '{"links": [{"source": "Web", "target": "API", "value": 80}, {"source": "API", "target": "DB", "value": 80}]}'
```

## 中文说明

纯 Python 标准库桑基图引擎，校验流网络无环与中间节点流量守恒，生成带平滑三次贝塞尔流带、暗亮双主题和 `<title>` 提示的零依赖 SVG。
