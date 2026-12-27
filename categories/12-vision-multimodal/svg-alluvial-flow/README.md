# SVG Alluvial Flow Diagram / SVG 多阶段冲击流向图

Pure-Python multi-stage categorical alluvial flow diagram SVG generator with zero network calls and zero third-party dependencies.
纯 Python 多阶段分类冲击流向图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Multi-Stage Column Layout / 多阶段列布局**: Builds 3+ column nodes, sorted vertical stacks, and exact transition ribbon totals from multi-stage cohort pathways.
- **Drop-off & Retention Metrics / 留存与流失统计**: Identifies stage-to-stage drop-offs, largest leak node, and end-to-end completion rate.
- **Cohort Path Tracing / 路径追踪**: Ranks top-K full multi-stage pathways by volume and share percentage.
- **Accessible SVG / 无障碍 SVG**: Renders sorted stage columns, smooth cubic Bezier ribbons, drop-off callout badges, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs pathway and transition summary tables.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `build_alluvial_layout` | Build multi-stage column nodes and sorted transition ribbons. / 构建多阶段列节点与排序过渡丝带。 |
| `compute_dropoff_metrics` | Compute stage retention, drop-off counts, and top leak. / 计算各阶段留存、流失数与最大流失节点。 |
| `trace_cohort_paths` | Rank top-K multi-stage pathways by flow volume. / 按流量排序前 K 条完整路径。 |
| `render_alluvial_svg` | Render accessible dark/light alluvial flow SVG. / 渲染明暗主题无障碍多阶段冲击流向图 SVG。 |
| `export_alluvial_markdown` | Export top pathways and stage totals as Markdown. / 导出主要路径与阶段统计 Markdown 表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_alluvial_flow --list-tools
python -m src.svg_alluvial_flow --tool compute_dropoff_metrics --args '{"stages":["Acquire","Activate","Retain"],"flows":[{"path":["Ads","Trial","Paid"],"value":40},{"path":["Ads","Drop","Drop"],"value":60}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_alluvial_svg",
    {
        "stages": ["Source", "Trial", "Outcome"],
        "flows": [
            {"path": ["Organic", "Active", "Paid"], "value": 55},
            {"path": ["Organic", "Idle", "Churned"], "value": 25},
            {"path": ["Ads", "Active", "Paid"], "value": 30},
            {"path": ["Ads", "Idle", "Churned"], "value": 40},
        ],
        "title": "User Journey Flow",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
