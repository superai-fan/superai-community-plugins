# PR Cycle-Time, Bottleneck & Review SLA Board (`review-sla-metric`)

代码评审周期与瓶颈 SLA 看板 — Pure Python stdlib MCP plugin calculating PR time-to-first-review, review rounds, p50/p90 merge latency, SLA breach rates, reviewer load Gini coefficient, and bottleneck breakdowns.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_cycle_metrics` | Calculate p50/p90/mean pickup time, merge latency, review rounds, and SLA compliance. | 计算首次响应耗时、合入周期的 p50/p90/均值、评审轮次与 SLA 达标率。 |
| `compute_reviewer_gini` | Measure reviewer workload distribution and Gini inequality coefficient (0=equal, 1=skewed). | 统计各评审人负载分布与基尼不均衡系数（0=完全均衡，1=高度集中）。 |
| `identify_review_bottlenecks` | Break down cycle time into pickup vs review-to-merge phases and flag dominant bottlenecks. | 将评审周期拆解为等待响应与往返合入阶段并定位主导瓶颈。 |
| `render_sla_dashboard` | Render a concise Markdown executive review SLA scorecard and improvement actions. | 生成简洁的 Markdown 代码评审 SLA 看板与改进建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.review_sla_metric --list-tools
python -m src.review_sla_metric --tool compute_cycle_metrics --args '{"prs":[{"id":"1","first_review_hours":2.0,"merge_hours":8.0,"rounds":1,"reviewer":"alice"}]}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `math`, `typing`).
- Pure numerical analytics over JSON inputs; zero network or subprocess access.
