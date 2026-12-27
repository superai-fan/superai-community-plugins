# Waterfall Bridge Chart SVG / 瀑布差异桥图 SVG 生成器

Pure-Python 3.12 stdlib bridge/waterfall variance chart SVG generator with reconciliation checks, variance-driver rankings, and zero network calls.
纯 Python 3.12 标准库瀑布差异桥图 SVG 生成与勾稽校验插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/chart-waterfall-ui>
- License: MIT

## Features / 核心功能

- **Running-Total Bridge Engine**: Resolves starting anchors, positive/negative floating deltas, intermediate subtotals, and ending totals.
  **累计桥接计算**：自动计算起始柱、正负浮动增量、小计锚点与期末总计。
- **Reconciliation & Drivers**: Verifies declared ending totals match cumulative sums and ranks the top positive/negative drivers.
  **勾稽校验与驱动排行**：核对总计勾稽一致性并排行最大正向/负向因子。
- **Accessible Waterfall SVG**: Renders dark/light charts with dashed connectors, zero baseline, value labels, `<title>` tooltips, and GFM Markdown export.
  **无障碍瀑布图 SVG**：输出明暗主题 SVG 与 Markdown 差异表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_waterfall_steps` | Resolve running totals, floating bar bounds, and reconciliation status. |
| `render_waterfall_svg` | Render an accessible dark/light waterfall bridge chart SVG. |
| `find_variance_drivers` | Rank top positive and negative variance contributors. |
| `verify_bridge_reconciliation` | Verify declared ending total matches start + sum(deltas). |
| `export_waterfall_markdown` | Export a GFM Markdown waterfall variance table. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_waterfall_ui --list-tools
python -m src.chart_waterfall_ui --tool compute_waterfall_steps --args '{"steps":[{"label":"Start","value":100,"kind":"total"},{"label":"Sales","value":40},{"label":"Churn","value":-15},{"label":"End","kind":"total"}]}'
```

## Python API Example / Python 调用示例

```python
from src.chart_waterfall_ui import handle_tool

out = handle_tool("render_waterfall_svg", {
    "steps": [
        {"label": "Start", "value": 100, "kind": "total"},
        {"label": "New ARR", "value": 45},
        {"label": "Churn", "value": -20},
        {"label": "End", "kind": "total"},
    ],
    "title": "ARR Bridge",
})
print(out["ok"], out["result"]["ending_total"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
