# SVG Resource Utilization Heatmap / SVG 资源负载热力甘特图

Pure-Python multi-team resource-utilization heatmap + allocation bar SVG generator with zero network calls and zero third-party dependencies.
纯 Python 多团队资源利用率热力图与容量柱状图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Utilization Matrix / 负载矩阵计算**: Converts team capacities and per-period allocations into utilization percentages, headroom, and overload flags.
- **Overallocation Alerts / 超载识别**: Ranks overloaded `(team, period)` cells by excess load and pinpoints peak bottlenecks.
- **Rebalance Suggestions / 再平衡建议**: Proposes concrete shifts from overloaded teams to underutilized teams in the same period.
- **Accessible SVG / 无障碍 SVG**: Renders color-scaled team × period heatmap tiles, bold overallocation borders, a bottom allocation-vs-capacity bar strip, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a crisp utilization percentage table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_utilization_matrix` | Compute utilization %, headroom, and overload flags per team/period. / 计算各团队与周期的利用率、余量与超载标记。 |
| `find_overallocations` | Rank overloaded team-period cells and bottleneck summary. / 排序超载单元格并汇总瓶颈团队与周期。 |
| `suggest_load_rebalance` | Suggest unit shifts from overloaded to underutilized teams. / 生成同周期负载均衡转移建议。 |
| `render_resource_heat_svg` | Render accessible dark/light utilization heatmap + capacity bar SVG. / 渲染明暗主题无障碍负载热力与容量对比 SVG。 |
| `export_utilization_markdown` | Export utilization matrix as Markdown table. / 导出资源利用率 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_gantt_heat --list-tools
python -m src.svg_gantt_heat --tool find_overallocations --args '{"periods":["W1","W2"],"teams":[{"name":"Core","capacity":40,"alloc":[36,48]},{"name":"Data","capacity":40,"alloc":[20,24]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

payload = {
    "periods": ["W1", "W2", "W3", "W4"],
    "teams": [
        {"name": "Platform", "capacity": 40, "alloc": [32, 46, 38, 28]},
        {"name": "Design", "capacity": 30, "alloc": [20, 22, 34, 26]},
        {"name": "QA", "capacity": 25, "alloc": [12, 18, 20, 29]},
    ],
    "title": "Sprint Capacity",
    "theme": "dark",
}
result = handle_tool("render_resource_heat_svg", payload)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
