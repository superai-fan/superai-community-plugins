# Registry SLA Planner / 注册表SLA容量规划器

Marketplace SLA uptime, mirror failover, CDN cache TTL, and incident-response capacity planner. Pure Python 3.12 standard library, zero network calls.

插件市场注册表可用性 SLA、镜像容灾切换、CDN 缓存 TTL 与应急值班容量规划器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Compute composite serial/parallel SLA availability and monthly/yearly downtime error budgets.
- Plan multi-region mirror failover verifying survivor capacity under single-region outages.
- Evaluate CDN cache TTL candidates balancing origin offload, staleness window, and purge frequency.
- Size on-call incident-response rotations against weekly page-load ceilings.
- Render structured Markdown SLA and resilience capacity reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_composite_sla` | Calculate serial/parallel availability and error budgets. | 计算串并联综合可用性与月度/年度停机预算。 |
| `plan_mirror_failover` | Model single-region loss survivor load and RTO/RPO checks. | 评估单区故障后的存活镜像负载与 RTO/RPO 达标情况。 |
| `optimize_cdn_ttl` | Score candidate CDN TTL values for origin load and freshness. | 权衡源站负载与时效性以优选 CDN 缓存 TTL。 |
| `size_incident_rotation` | Size on-call engineers to keep page load sustainable. | 按告警负荷上限测算值班轮换团队规模。 |
| `render_sla_plan_report` | Render a Markdown SLA and resilience summary report. | 输出 Markdown 格式的 SLA 与容灾规划报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.registry_sla_plan --list-tools
python -m src.registry_sla_plan --tool compute_composite_sla --args '{"components": [{"name": "api", "availability_pct": 99.95, "replicas": 2}]}'
```

## Python API / Python 调用示例

```python
from src.registry_sla_plan import handle_tool

res = handle_tool(
    "compute_composite_sla",
    {"components": [{"name": "cdn", "availability_pct": 99.99}, {"name": "origin", "availability_pct": 99.5, "replicas": 2}]},
)
print(res["ok"], res["result"]["composite_availability_pct"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
