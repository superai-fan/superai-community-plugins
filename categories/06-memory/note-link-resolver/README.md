# Note Link Resolver / Markdown 双向链接解析器

Pure-Python 3.12 stdlib Markdown wiki-link (`[[note]]`) and backlink index builder.
纯 Python 3.12 标准库离线 Markdown 双链 (`[[note]]`) 与反向链接索引工具。

- Homepage: <https://superai.fan/plugins/note-link-resolver>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Wiki-Link & Tag Extraction**: Parses `[[target]]`, `[[target#anchor|alias]]`, embeds `![[note]]`, Markdown headings, and `#tags` while skipping fenced code blocks.
  **双链与标签提取**：解析双链、锚点、别名、嵌入与行内标签，并自动跳过代码块。
- **Backlink Index**: Resolves note titles/aliases to canonical IDs and constructs complete outgoing and incoming backlink maps.
  **反向链接索引**：将标题与别名解析为规范笔记 ID 并构建双向链接映射。
- **Health & Issue Audit**: Detects broken links, missing heading anchors, orphan notes, self-links, and ambiguous duplicate titles.
  **健康与断链审计**：检测断链、缺失锚点、孤立笔记、自环与重名歧义。
- **Auto-Link Suggestions**: Scans unlinked plain-text mentions of other note titles/aliases and recommends exact `[[target]]` insertions.
  **自动补链推荐**：识别正文中未加双链的实体标题/别名并给出补链建议。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_links` | Extract wiki-links, anchors, aliases, embeds, headings, and inline tags from one note. |
| `build_backlinks` | Build outgoing link and backlink indexes across a vault of Markdown notes. |
| `audit_vault` | Report broken links, missing anchors, orphan notes, self-links, and ambiguous titles. |
| `suggest_autolinks` | Suggest unlinked mentions matching existing note titles or aliases. |
| `graph_stats` | Compute link density, top linked notes, tag counts, and connected components. |

## CLI Usage / 命令行用法

```bash
python -m src.note_link_resolver --list-tools
python -m src.note_link_resolver --tool extract_links --args '{"content": "See [[BM25 Guide#Tuning|tuning]] #memory"}'
```

## Python API Example / Python 调用示例

```python
from src.note_link_resolver import handle_tool

notes = [
    {"id": "n1", "title": "BM25", "content": "See [[RRF]] for fusion."},
    {"id": "n2", "title": "RRF", "content": "Combines rankings with BM25 scores."},
]
out = handle_tool("build_backlinks", {"notes": notes})
print(out["ok"], out["result"]["backlinks"]["n2"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
