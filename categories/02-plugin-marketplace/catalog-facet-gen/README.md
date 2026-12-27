# Catalog Facet Generator / 插件市场分面导航生成器

Marketplace navigation shelf and search-facet generator. Pure Python 3.12 standard library, zero network calls.

插件市场导航货架与检索分面生成器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Build structured category trees, `execution_mode`, `compat`, and `intent_tags` facet counts from `INDEX.json` entries.
- Generate curated starter shelves (Local-First Utilities, Cloud MCP Planners, Verified Security, High-Coverage Toolkits).
- Produce bilingual search synonym packs from tag stems and curated mappings.
- Run multi-facet filtering queries returning matching plugins and updated drill-down facet counts.
- Render structured Markdown marketplace navigation and shelf summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_facet_taxonomy` | Build category trees and mode/compat/tag facet counts. | 构建分类树与模式、宿主及标签分面统计。 |
| `generate_starter_shelves` | Curate themed starter shelves from catalog entries. | 从目录条目生成主题精选新手货架。 |
| `build_synonym_packs` | Generate bilingual search synonym expansion packs. | 生成双语检索同义词扩展词包。 |
| `filter_by_facets` | Filter entries by facets and return updated counts. | 按多维分面筛选插件并返回下钻计数。 |
| `render_navigation_report` | Render a Markdown navigation tree and shelf report. | 输出 Markdown 格式的导航树与货架报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_facet_gen --list-tools
python -m src.catalog_facet_gen --tool build_facet_taxonomy --args '{"entries": [{"slug": "demo", "category": "插件市场与管理", "execution_mode": "cloud_mcp", "compat": ["superai", "mcp"], "intent_tags": ["facets"]}]}'
```

## Python API / Python 调用示例

```python
from src.catalog_facet_gen import handle_tool

entries = [
    {"slug": "a", "category": "插件市场与管理", "execution_mode": "local_bridge", "compat": ["superai", "mcp"], "intent_tags": ["audit", "lint"], "zero_trust_verified": True},
    {"slug": "b", "category": "安全与权限", "execution_mode": "cloud_mcp", "compat": ["superai", "mcp"], "intent_tags": ["security", "policy"], "zero_trust_verified": True},
]
res = handle_tool("generate_starter_shelves", {"entries": entries})
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
