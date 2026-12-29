# Survey Likert Calc / 李克特量表与信度分析

Pure Python 3.12 stdlib Likert-scale (1-5 / 1-7) survey and psychometric analyzer. Computes top-2-box / bottom-2-box percentages, Cronbach's alpha internal consistency, group-mean deltas, and straightlining response-bias flags.

纯 Python 3.12 标准库实现的李克特量表与心理测量统计插件。计算 Top-2-Box / Bottom-2-Box 占比、Cronbach Alpha 内部一致性信度、分组均值差异与直线作答偏差。

## Features / 功能特性

- **Scale Item Distributions / 量表题项分布**: Calculates mean, std dev, median, top-2-box %, bottom-2-box %, and net agreement for 1-5 or 1-7 items.
- **Cronbach's Alpha Reliability / 内部一致性信度**: Computes Cronbach's alpha with reverse-scored item support and alpha-if-item-deleted diagnostics.
- **Group-Mean Comparison / 分组均值差异**: Compares two cohorts across items with Welch-style effect size (Cohen's d) and largest shift highlights.
- **Straightlining Bias Flags / 直线作答偏差**: Detects respondents giving identical ratings across items, missing values, and extreme-only patterns.
- **Summary Report / 报告渲染**: Outputs Markdown tables or JSON payloads.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `summarize_likert_items` | Compute mean, std, top-2-box, and bottom-2-box per item / 计算各题均值、标准差与 Box 占比 |
| `compute_cronbach_alpha` | Compute Cronbach's alpha and item-deleted table / 计算 Cronbach Alpha 与删题信度 |
| `compare_likert_groups` | Compare two groups with mean deltas and Cohen's d / 对比两分组均值差异与效应量 |
| `detect_straightlining` | Flag low-variance / straightlined respondent rows / 识别直线作答与低方差异常样本 |
| `render_likert_report` | Render Markdown or JSON psychometric report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.survey_likert_calc --list-tools
python -m src.survey_likert_calc --tool summarize_likert_items --args '{"responses":[{"clarity":5,"speed":4},{"clarity":4,"speed":5}],"scale_max":5}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "compute_cronbach_alpha",
    {
        "responses": [
            {"item_one": 5, "item_two": 5, "item_three": 4},
            {"item_one": 2, "item_two": 2, "item_three": 3},
            {"item_one": 4, "item_two": 4, "item_three": 4},
        ],
        "scale_max": 5,
    },
)
print(out["result"]["alpha"], out["result"]["reliability_tier"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
