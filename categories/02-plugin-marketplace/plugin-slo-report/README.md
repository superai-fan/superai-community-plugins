# Plugin SLO Report / 插件可靠性与 SLO 报告器

Pure-Python 3.12 stdlib plugin reliability scorecard computing availability nines, error-budget burn rates, tiers, and Markdown reports.
纯 Python 3.12 标准库离线插件可靠性评估插件，支持可用性 Nines 计算、错误预算消耗速率、分级徽章与报告导出。

- Homepage: <https://superai.fan/plugins/plugin-slo-report>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Availability & Nines**: Calculate success rate, error rate, timeout rate, and availability nines from invocation aggregates.
  **可用性与 Nines**：基于调用计数计算成功率、错误率、超时率与可用性位数。
- **Error-Budget Burn**: Track consumed error budget, remaining share, and fast/slow burn alert thresholds.
  **错误预算消耗**：评估预算剩余占比与快慢燃烧告警。
- **Reliability Tiers & Badges**: Classify plugins into `tier_1` / `tier_2` / `tier_3` / `at_risk` with listing badge labels.
  **可靠性分层与徽章**：综合可用性、超时与 p99 延迟输出分层结果。
- **Fleet Ranking & Scorecard**: Rank multiple plugins and render clean Markdown SLO summary tables.
  **集群排序与评分表**：横向排序多个插件并生成 Markdown 报告。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_availability_sli` | Compute availability percentage, nines, error rate, and timeout rate. |
| `compute_error_budget_burn` | Compute error-budget remaining percentage and burn-rate alert status. |
| `evaluate_plugin_reliability` | Evaluate one plugin's reliability score, tier, and badge metadata. |
| `rank_fleet_reliability` | Rank multiple plugins and count SLA breaches across a fleet. |
| `render_slo_scorecard` | Render a Markdown SLO reliability scorecard table. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_slo_report --list-tools
python -m src.plugin_slo_report --tool compute_availability_sli --args '{"total": 10000, "errors": 5, "timeouts": 2, "target_pct": 99.9}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_slo_report import handle_tool

out = handle_tool("compute_error_budget_burn", {"total": 10000, "errors": 8, "target_pct": 99.9, "elapsed_fraction": 0.5})
print(out["ok"], out["result"]["burn_rate"], out["result"]["alert"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
