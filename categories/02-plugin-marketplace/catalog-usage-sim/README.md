# Catalog Usage Simulator / 市场发现漏斗模拟器

Marketplace discovery-funnel and retention simulator. Pure Python 3.12 standard library, zero network calls.

插件市场发现漏斗与留存模拟器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Simulate impression -> click -> install -> D1/D7/D30 retention funnels and highlight the biggest drop-off stage.
- Compare shelf placements (search list vs curated shelf vs hero banner) for incremental install and retention lift.
- Plan fair featured-slot rotations balancing expected retained installs with exposure caps.
- Project multi-month active installed base from recurring installs and cohort decay curves.
- Render structured Markdown funnel and rotation summary reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_discovery_funnel` | Model full funnel counts and stage conversion bottlenecks. | 建模全漏斗转化数量并定位流失瓶颈阶段。 |
| `compare_shelf_placement` | Compute lift from baseline vs featured shelf placements. | 对比普通列表与精选展位的转化及留存增益。 |
| `plan_featured_rotation` | Schedule fair featured-slot rotations across plugins. | 按增益与公平上限规划精选展位轮换排期。 |
| `model_retention_cohort` | Project active installed base across months using decay. | 基于留存衰减曲线预测多月活跃安装基数。 |
| `render_usage_sim_report` | Render a Markdown discovery-funnel and rotation report. | 输出 Markdown 格式的漏斗与轮换规划报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_usage_sim --list-tools
python -m src.catalog_usage_sim --tool simulate_discovery_funnel --args '{"impressions": 10000, "ctr_pct": 6.0, "install_pct": 25.0, "d30_pct": 35.0}'
```

## Python API / Python 调用示例

```python
from src.catalog_usage_sim import handle_tool

res = handle_tool(
    "simulate_discovery_funnel",
    {"impressions": 20000, "ctr_pct": 5.5, "install_pct": 28.0, "d1_pct": 70.0, "d7_pct": 48.0, "d30_pct": 32.0},
)
print(res["ok"], res["result"]["stages"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
