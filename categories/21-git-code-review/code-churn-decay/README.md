# code-churn-decay — Code Survival, Rewrite Rate & Stability / 代码存活率返工率与模块稳定性分析器

Pure Python 3.12 stdlib MCP plugin that analyzes commit/line-rewrite history JSON to measure 14-day and 30-day code self-churn, survival rates, refactor hotspots, and stability decay curves.

纯 Python 3.12 标准库实现的 MCP 插件，基于提交与行级重写记录计算 14/30 天自返工率与代码存活率，定位不稳定模块与重构热点并生成稳定性分析报告。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compute_module_churn` | Compute added lines, 14/30-day self-churn, rewrite ratio, and survival rate per module | 计算各模块新增行数、14/30 天返工率与代码存活率 |
| `identify_refactor_hotspots` | Rank unstable modules by composite churn, frequency, and rewrite severity score | 综合返工率、修改频次与影响行数定位重构热点 |
| `compute_survival_curve` | Build survival-rate decay checkpoints across day windows (e.g., 7/14/30/60/90d) | 生成多时间窗口（7/14/30/60/90 天）的代码存活衰减曲线 |
| `render_stability_report` | Generate a Markdown code stability and refactor hotspot report | 生成包含模块稳定性评级、热点清单与衰减曲线的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.code_churn_decay --list-tools
python -m src.code_churn_decay --tool compute_module_churn --args '{"events":[{"module":"auth","lines_added":100,"rewritten_lines":35,"days_until_rewrite":5}]}'
```
