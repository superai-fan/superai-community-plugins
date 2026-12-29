# SVG Q-Q & P-P Normality Plot / SVG Q-Q 与 P-P 正态概率图

Pure-Python statistical Q-Q and P-P normality probability-plot SVG generator with zero network calls and zero third-party dependencies.
纯 Python 统计 Q-Q 与 P-P 正态概率图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact Normal Quantiles / 理论正态分位数**: Solves inverse standard normal CDF via bisection on `math.erf` for zero-dependency precision.
- **Q-Q & P-P Probability Pairs / 双模式概率点对**: Generates fitted OLS reference line, 95% confidence envelope, and empirical-vs-theoretical CDF deviations.
- **Normality Diagnostics / 正态性诊断**: Computes mean, stdev, skewness, excess kurtosis, Q-Q `R²`, KS-style max deviation `D`, and a concise heuristic verdict.
- **Accessible SVG / 无障碍 SVG**: Renders shaded 95% envelope, reference line, scatter markers, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a tidy normality summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_qq_points` | Compute theoretical vs. sample quantiles, OLS line, and 95% envelope. / 计算理论与样本分位数、拟合线与置信带。 |
| `compute_pp_points` | Compute empirical vs. theoretical CDF pairs and max deviation. / 计算经验与理论累积分布点对及最大偏差。 |
| `assess_normality_stats` | Compute skewness, excess kurtosis, Q-Q `R²`, and normality verdict. / 计算偏度、超额峰度、拟合优度与正态判定。 |
| `render_qq_svg` | Render accessible dark/light Q-Q or P-P probability-plot SVG. / 渲染明暗主题无障碍 Q-Q 或 P-P 概率图 SVG。 |
| `export_qq_markdown` | Export sample quantile diagnostics as Markdown. / 导出分位数诊断 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_qq_plot --list-tools
python -m src.svg_qq_plot --tool assess_normality_stats --args '{"values":[1.2,1.8,2.0,2.1,2.3,2.5,2.9,3.1]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

vals = [8.2, 9.1, 9.5, 9.8, 10.0, 10.2, 10.5, 10.9, 11.8]
result = handle_tool("render_qq_svg", {"values": vals, "mode": "qq", "title": "Residual Normality", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
