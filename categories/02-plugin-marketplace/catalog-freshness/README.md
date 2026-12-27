# Catalog Freshness Tracker / 插件目录新鲜度追踪器

Plugin staleness and maintenance-health tracker. Pure Python 3.12 standard library, zero network calls.

插件陈旧度与维护健康度追踪器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Evaluate single-plugin maintenance health from release age, SemVer cadence, open-issue risk, and maintainer bus factor.
- Scan entire catalogs to classify plugins as `active`, `aging`, `stale`, `abandoned`, or `deprecated`.
- Rank archive candidates with cooling-off notice dates and replacement recommendations.
- Quantify weighted maintenance debt across marketplace categories.
- Render structured Markdown freshness and archive-planning reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_plugin_freshness` | Score one plugin's freshness and maintenance risk. | 评估单个插件的新鲜度得分与维护风险。 |
| `scan_catalog_staleness` | Classify a batch of plugins by staleness tier. | 按陈旧等级批量扫描并分类插件目录。 |
| `plan_archive_candidates` | Recommend archive candidates with notice windows. | 输出含冷静期通知窗口的归档候选清单。 |
| `compute_maintenance_debt` | Aggregate weighted maintenance debt by category. | 按分类统计加权维护债务并定位热点。 |
| `render_freshness_report` | Render a Markdown staleness and archive summary. | 输出 Markdown 格式的新鲜度与归档建议报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_freshness --list-tools
python -m src.catalog_freshness --tool evaluate_plugin_freshness --args '{"plugin": {"id": "demo", "last_release_date": "2026-10-01", "open_issues": 2}, "as_of_date": "2026-12-26"}'
```

## Python API / Python 调用示例

```python
from src.catalog_freshness import handle_tool

result = handle_tool(
    "scan_catalog_staleness",
    {
        "plugins": [{"id": "demo-old", "last_release_date": "2024-11-01", "open_issues": 14, "maintainers": 1}],
        "as_of_date": "2026-12-26",
    },
)
print(result["ok"], result["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
