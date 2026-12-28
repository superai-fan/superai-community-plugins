# SVG Lorenz Curve & Gini / SVG 洛伦兹曲线与基尼系数

Pure-Python Lorenz inequality curve and Gini coefficient SVG generator with zero network calls and zero third-party dependencies.
纯 Python 洛伦兹不平等曲线与基尼系数 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact Inequality Metrics / 精确不平等指标**: Computes Lorenz `(p, L(p))` curve points, Gini coefficient, Hoover (Robin Hood) index, and Palma ratio (top 10% / bottom 40%).
- **Quantile Share Breakdown / 分位数份额**: Calculates exact value shares across quintiles (or custom `bins` count).
- **Multi-Cohort Comparison / 多群组对比**: Ranks cohorts from most equal to most unequal by Gini coefficient.
- **Accessible SVG / 无障碍 SVG**: Renders equality diagonal, shaded Gini area for the primary cohort, multi-cohort curves, quantile ticks, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy inequality comparison table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_lorenz_points` | Compute Lorenz curve points, Gini coefficient, Hoover index, and Palma ratio. / 计算洛伦兹曲线坐标、基尼系数、胡佛指数与帕尔马比率。 |
| `compute_quantile_shares` | Compute exact value share held by each quantile bin. / 计算各分位数区间持有的总量占比。 |
| `compare_lorenz_cohorts` | Rank multiple cohorts by Gini coefficient and spread. / 对比多群组基尼系数并排序。 |
| `render_lorenz_svg` | Render accessible dark/light Lorenz curve SVG with shaded Gini area. / 渲染带基尼阴影面积的明暗主题无障碍洛伦兹曲线 SVG。 |
| `export_lorenz_markdown` | Export cohort inequality summary as Markdown. / 导出不平等指标汇总 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_lorenz_curve --list-tools
python -m src.svg_lorenz_curve --tool compute_lorenz_points --args '{"values":[10,12,15,20,80,120]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_lorenz_svg",
    {
        "cohorts": {
            "2025": [10, 12, 15, 18, 45, 90],
            "2026": [15, 18, 20, 22, 35, 50],
        },
        "title": "Revenue Concentration",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
