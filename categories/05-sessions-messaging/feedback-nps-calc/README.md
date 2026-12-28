# Feedback NPS Calculator / NPS/CSAT 满意度分析器

Pure-Python 3.12 stdlib NPS, CSAT, and CES survey analyzer with margin-of-error bounds and promoter-vs-detractor driver insights.
纯 Python 3.12 标准库 NPS/CSAT/CES 满意度指标计算、置信误差及推荐者与贬损者驱动因子分析插件。

- Homepage: <https://superai.fan/plugins/feedback-nps-calc>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **NPS / CSAT / CES Calculation**: Computes exact NPS (`%Promoters - %Detractors`), CSAT top-box %, CES mean/low-effort %, and 95% confidence margins of error.
  **三大指标核算**：计算 NPS、CSAT、CES 分布与 95% 置信误差区间。
- **Driver-Theme Analysis**: Tags EN/ZH verbatims into themes (`speed`, `reliability`, `pricing`, `support`, `usability`, `features`) and measures promoter vs detractor lifts.
  **驱动因子对比**：按速度、稳定性、价格、客服、易用性与功能等主题对比推荐者与贬损者差异。
- **Cohort & Period Comparison**: Compares baseline vs candidate survey batches for statistically meaningful NPS delta checks.
  **周期对比分析**：对比两期问卷数据并判定变化是否显著。
- **Markdown & JSON Reports**: Formats executive survey scorecards cleanly.
  **报告导出**：输出 Markdown 或 JSON 满意度简报。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_nps` | Calculate NPS, promoter/passive/detractor breakdown, and 95% margin of error. |
| `compute_csat_ces` | Calculate CSAT top-box % and CES effort statistics from 1-5 or 1-7 scales. |
| `analyze_driver_deltas` | Compare theme frequencies across promoters vs detractors in verbatims. |
| `compare_nps_cohorts` | Compare baseline vs candidate NPS runs and check overlap significance. |
| `render_survey_report` | Format an NPS/CSAT/driver result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.feedback_nps_calc --list-tools
python -m src.feedback_nps_calc --tool compute_nps --args '{"responses": [{"score": 10}, {"score": 9}, {"score": 7}, {"score": 4}]}'
```

## Python API Example / Python 调用示例

```python
from src.feedback_nps_calc import handle_tool

out = handle_tool(
    "compute_nps",
    {"responses": [{"score": 10, "comment": "Very fast!"}, {"score": 3, "comment": "Too slow and buggy."}]},
)
print(out["ok"], out["result"]["nps"], out["result"]["margin_of_error_95"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
