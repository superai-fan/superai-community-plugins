# Catalog Duplicate Scanner / 注册表近重复插件查重器

Pure-Python 3.12 stdlib near-duplicate plugin detector using character trigrams, token Jaccard similarity, and union-find clustering.
纯 Python 3.12 标准库离线插件目录查重插件，基于字符三元组、词元相似度与并查集聚类识别重复上架项。

- Homepage: <https://superai.fan/plugins/catalog-dupe-scan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Field Similarity**: Compare `slug`, `name_en`/`name_zh`, `summary_en`/`summary_zh`, and `intent_tags` with configurable thresholds.
  **多字段相似度**：加权评估标识、名称、简介与意图标签相似性。
- **Connected-Component Clustering**: Group overlapping plugin pairs via union-find to surface consolidation candidates.
  **重叠簇聚类**：自动归并传递性重叠插件组。
- **Pre-Publish Collision Screen**: Screen a new candidate plugin against existing catalog entries before onboarding.
  **发布前查重**：快速检测新提交插件是否与已有条目高度重合。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_duplicate_plugins` | Scan a catalog for exact, high-overlap, and moderate-overlap plugin pairs. |
| `compare_plugin_pair` | Compute field-by-field similarity breakdown between two plugin records. |
| `cluster_overlapping_plugins` | Cluster overlapping plugins into consolidation groups via union-find. |
| `check_new_plugin_collision` | Screen one candidate plugin against an existing catalog. |
| `render_dupe_scan_report` | Render a Markdown duplicate-scan report with pairs and clusters. |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_dupe_scan --list-tools
python -m src.catalog_dupe_scan --tool compare_plugin_pair --args '{"plugin_a": {"slug": "sql-lint", "intent_tags": ["sql", "lint"]}, "plugin_b": {"slug": "sql-linter", "intent_tags": ["sql", "lint"]}}'
```

## Python API Example / Python 调用示例

```python
from src.catalog_dupe_scan import handle_tool

a = {"id": "p1", "slug": "sql-fmt", "summary_en": "Format SQL queries offline.", "intent_tags": ["sql", "format"]}
b = {"id": "p2", "slug": "sql-format", "summary_en": "Format SQL queries neatly.", "intent_tags": ["sql", "format"]}
out = handle_tool("compare_plugin_pair", {"plugin_a": a, "plugin_b": b})
print(out["ok"], out["result"]["overall_similarity"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
