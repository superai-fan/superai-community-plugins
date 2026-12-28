# SVG Matrix Plot / SVG 相关与混淆矩阵图

Pure-Python pairwise correlation and confusion matrix SVG generator with zero network calls and zero third-party dependencies.
纯 Python 成对相关性与混淆矩阵 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Confusion Metrics / 混淆矩阵评估**: Computes overall accuracy, macro/weighted precision, recall, F1, and per-class support from square confusion matrices.
- **Correlation Matrix / 相关系数矩阵**: Computes pairwise Pearson correlations from column dicts or validates precomputed matrices.
- **Extreme Pairs / 极值配对识别**: Surfaces strongest positive/negative correlations or top off-diagonal misclassifications.
- **Accessible SVG / 无障碍 SVG**: Renders diverging (`correlation`) or sequential (`confusion`) heatmaps with diagonal framing, numeric labels, precision/recall marginals, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a neatly aligned Markdown matrix table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_confusion_metrics` | Compute accuracy, precision, recall, F1, and support from confusion matrix. / 计算混淆矩阵准确率、精确率、召回率与 F1。 |
| `compute_correlation_matrix` | Compute pairwise Pearson correlation matrix from numeric columns. / 从数值列计算成对皮尔逊相关系数矩阵。 |
| `find_matrix_extremes` | Rank top off-diagonal pairs by magnitude. / 按绝对值或数值排序非对角极值项。 |
| `render_matrix_svg` | Render accessible dark/light correlation or confusion matrix SVG. / 渲染明暗主题无障碍相关或混淆矩阵 SVG。 |
| `export_matrix_markdown` | Export matrix as a Markdown table. / 将矩阵导出为 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_matrix_plot --list-tools
python -m src.svg_matrix_plot --tool compute_confusion_metrics --args '{"labels":["Cat","Dog"],"matrix":[[18,2],[3,17]]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_matrix_svg",
    {
        "mode": "confusion",
        "labels": ["Spam", "Ham", "Promo"],
        "matrix": [[42, 3, 2], [4, 51, 1], [3, 2, 28]],
        "title": "Classifier Evaluation",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
