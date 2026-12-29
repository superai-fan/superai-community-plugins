# Pagination & Facet SEO Lab / 分页与筛选 SEO 审计器

Pure-Python 3.12 stdlib pagination and faceted-filter crawl-budget auditor and link-header generator.
纯 Python 3.12 标准库网页分页与分面筛选抓取预算审计及规范链接生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Pagination Series Validation**: Audits paginated page specs for self-referencing canonicals (flagging page-2 -> page-1 anti-pattern), `rel="prev"`/`next` continuity, out-of-range page numbers, and `noindex` traps.
  **分页序列校验**：检查自引用 canonical（警惕第 2 页指向第 1 页）、`prev`/`next` 连续性、越界页码与 `noindex` 误配。
- **Facet Explosion Estimator**: Computes theoretical combinatorial URL counts across filter facets and flags crawl-budget waste and non-canonical parameter ordering.
  **分面组合爆炸测算**：估算多筛选维度笛卡尔积 URL 总量，识别抓取预算黑洞与无序参数重复。
- **Crawl Policy Simulation**: Classifies sample URLs as `index`, `canonicalize`, or `noindex_nofollow` based on parameter depth and allowlisted facets.
  **抓取策略模拟**：按参数深度与白名单规则模拟 URL 索引与阻断决策。
- **Clean Header & Tag Generation**: Generates matching HTML `<link>` tags and HTTP `Link` headers for any paginated series page.
  **规范标签与响应头生成**：生成对应分页的 HTML `<link>` 标签及 HTTP `Link` 响应头。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_pagination_page` | Audit a single paginated page's canonical, prev/next, and robots settings. |
| `audit_pagination_series` | Audit a full sequence of paginated pages for continuity and canonical errors. |
| `estimate_facet_explosion` | Compute combinatorial URL growth across faceted filter definitions. |
| `simulate_facet_crawl_policy` | Classify faceted URLs into index, canonicalize, or block actions. |
| `generate_pagination_links` | Generate clean HTML `<link>` tags and HTTP `Link` header for a page. |

## CLI Usage / 命令行用法

```bash
python -m src.pagination_seo_lab --list-tools
python -m src.pagination_seo_lab --tool generate_pagination_links --args '{"base_url": "https://example.com/blog", "page": 2, "total_pages": 5}'
```

## Python API Example / Python 调用示例

```python
from src.pagination_seo_lab import handle_tool

out = handle_tool("estimate_facet_explosion", {"facets": [{"name": "color", "values": 10}, {"name": "size", "values": 8}]})
print(out["ok"], out["result"]["total_combinations"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
