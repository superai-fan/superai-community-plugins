# git-release-cad — Release Frequency, Lead-Time & DORA KPI / 发版频率交付前置时间 DORA 指标引擎

Pure Python 3.12 stdlib MCP plugin that calculates DORA delivery performance metrics—deployment frequency, commit-to-release lead time (p50/p90), change failure rate, and MTTR—from release and incident JSON records.

纯 Python 3.12 标准库实现的 MCP 插件，从发版与故障事件 JSON 计算 DORA 四项关键效能指标（部署频率、p50/p90 交付前置时间、变更失败率与平均恢复时长 MTTR），并自动评估效能等级。

## Tools / 工具列表

| Tool | Description | 说明 |
|---|---|---|
| `compute_dora_metrics` | Compute deployment frequency, p50/p90 lead time, CFR, MTTR, and tier ratings | 计算四大 DORA 指标并评定 Elite/High/Medium/Low 等级 |
| `compare_dora_periods` | Diff baseline vs current DORA metrics to quantify delivery trend deltas | 对比两个周期的 DORA 指标变化与改进方向 |
| `analyze_release_cadence` | Compute inter-release intervals, longest freeze gap, and cadence regularity | 分析发版间隔分布、最长冻结期与节奏稳定性 |
| `render_dora_report` | Generate a Markdown DORA executive scorecard and improvement priorities | 生成包含效能评级与短板建议的 Markdown 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.git_release_cad --list-tools
python -m src.git_release_cad --tool compute_dora_metrics --args '{"window_days":30,"releases":[{"version":"v1.0","released_at":"2026-10-01T10:00:00Z","lead_time_hours":8.0,"failed":false}]}'
```
