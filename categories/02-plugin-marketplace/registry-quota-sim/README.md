# Registry Quota Simulator / 注册表容量配额模拟器

Marketplace storage, egress, and indexing capacity planner. Pure Python 3.12 standard library, zero network calls.

插件市场存储、出网流量与索引内存容量规划器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Project monthly plugin count growth, artifact tarball storage, and multi-region mirror footprint.
- Estimate search-index RAM (inverted postings, metadata docs, trigram index, and query cache) with headroom factor.
- Model monthly egress bandwidth, cache-offload savings, and peak requests per second.
- Evaluate projected usage against storage/RAM/egress tier limits with ok/warning/critical alerts and exhaustion month.
- Render structured Markdown capacity planning reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `project_storage_growth` | Forecast plugin counts, bundle storage, and mirror footprints over time. | 预测未来各月的插件数量、包存储与多区镜像占用。 |
| `estimate_search_index_ram` | Estimate RAM needed for inverted, trigram, metadata, and cache layers. | 估算倒排、三元组、元数据与缓存层的检索索引内存。 |
| `model_egress_bandwidth` | Compute monthly CDN/origin egress GB and peak burst RPS. | 计算月度 CDN/源站出网流量与峰值并发 RPS。 |
| `evaluate_tier_headroom` | Check projected resource usage against tier limits and alert thresholds. | 评估预测资源使用相对档位上限的余量与告警。 |
| `render_capacity_plan` | Render a Markdown capacity plan combining storage, RAM, egress, and alerts. | 输出汇总存储、内存、流量与告警的 Markdown 容量报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.registry_quota_sim --list-tools
python -m src.registry_quota_sim --tool estimate_search_index_ram --args '{"plugin_count": 600, "avg_doc_kb": 4.0}'
```

## Python API / Python 调用示例

```python
from src.registry_quota_sim import handle_tool

res = handle_tool(
    "project_storage_growth",
    {"current_plugins": 540, "monthly_growth_rate": 0.1, "months": 6, "mirror_regions": 3},
)
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
