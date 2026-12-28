# Observability Design-Review Kit / 可观测性设计评审技能包

Offline OpenTelemetry, RED, and USE observability design-review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线可观测性设计评审技能包，零网络调用，覆盖指标高基数审计、RED/USE 覆盖率、结构化日志、链路采样预算与告警路由手册检查。

## Features / 核心特性
- **Metric cardinality audit**: Estimate active time-series counts (including histogram buckets) and flag unbounded label names.
- **RED/USE & structured log check**: Score endpoint and resource telemetry coverage plus mandatory correlation fields (`trace_id`, `span_id`, `service`, `level`, `timestamp`).
- **Trace sampling planner**: Project daily spans, storage cost units, and error/tail-latency retention adequacy.
- **Alert routing & runbook linter**: Verify page alerts include owner, channel, cooldown, and runbook links.
- **Markdown sign-off report**: Combine findings into an executive-ready review report with `READY` / `CONDITIONAL` / `BLOCKED` gate status.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_metric_cardinality` | Compute active series counts and flag high-cardinality or forbidden labels. |
| `audit_signal_coverage` | Validate RED/USE signal coverage and structured log correlation fields. |
| `evaluate_trace_sampling` | Check head/tail trace sampling rules, error retention, and daily span budget. |
| `audit_alert_routing` | Audit paging/ticket alerts for owner, routing channel, dedup window, and runbook links. |
| `render_observability_report` | Render a bilingual-ready Markdown observability design-review report. |

## CLI Usage / 命令行用法
```text
python -m src.observability_kit --list-tools
python -m src.observability_kit --tool audit_metric_cardinality --args '{"metrics":[{"name":"api_latency_ms","type":"histogram","labels":[{"name":"route","distinct_values":20}],"buckets":8}]}'
```

## Python API / Python 调用示例
```python
from src.observability_kit import handle_tool

res = handle_tool(
    "evaluate_trace_sampling",
    {
        "daily_spans": 50000000,
        "head_sample_rate": 0.05,
        "tail_sampling": True,
        "capture_errors": True,
        "slow_trace_ms": 1500,
        "span_budget": 10000000,
    },
)
print(res["result"]["verdict"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
