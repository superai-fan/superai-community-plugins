# Plugin Docs Index / 插件文档全文索引器

Multi-plugin README/SKILL cross-catalog full-text indexer. Pure Python 3.12 standard library, zero network calls.

跨目录多插件 README 与 SKILL 文档全文索引器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Build a bilingual (English + CJK) inverted full-text index across multiple plugin README/SKILL Markdown documents.
- Search indexed documents with TF-IDF ranking and highlighted match snippets.
- Audit documentation coverage for required sections (features, tools table, CLI usage, API example, license, bilingual headings).
- Generate a unified Markdown documentation sitemap with section anchors.
- Detect broken internal `#anchor` links and missing cross-plugin references.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_docs_index` | Build an inverted full-text index from plugin Markdown docs. | 为多插件 Markdown 文档构建倒排全文索引。 |
| `search_docs_index` | Search indexed docs with ranked results and highlighted snippets. | 检索文档索引并返回排序结果与高亮片段。 |
| `audit_doc_coverage` | Score plugin docs for required sections and bilingual coverage. | 评估插件文档必需章节与双语覆盖完整度。 |
| `generate_doc_sitemap` | Generate a unified Markdown sitemap with headings and anchors. | 生成含标题锚点的统一 Markdown 文档站点地图。 |
| `find_broken_doc_refs` | Flag broken `#anchor` links and unresolved cross-doc references. | 检测失效的内部锚点链接与跨文档引用。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_docs_index --list-tools
python -m src.plugin_docs_index --tool audit_doc_coverage --args '{"documents": [{"plugin_id": "demo", "content": "# Demo\n## Features\n## Tools\n## CLI\n## Python API\n## License\nMIT"}]}'
```

## Python API / Python 调用示例

```python
from src.plugin_docs_index import handle_tool

docs = [
    {"plugin_id": "alpha", "category": "market", "content": "# Alpha\n## Features\nFast ledger audit.\n## License\nMIT"},
]
idx = handle_tool("build_docs_index", {"documents": docs})["result"]
hits = handle_tool("search_docs_index", {"index": idx, "query": "ledger audit"})
print(hits["ok"], hits["result"]["hits"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
