# Context Anchor Idx / 长文档锚点跳转索引器

Pure-Python 3.12 stdlib long-document landmark, section, and entity anchor index builder.
纯 Python 3.12 标准库离线长文档章节与实体锚点跳转索引插件。

- Homepage: <https://superai.fan/plugins/context-anchor-idx>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Compact Jump-Table Skeleton**: Extracts Markdown headings, line ranges, character offsets, token counts, and first-line previews into a lightweight index.
  **紧凑跳转表骨架**：提取标题层级、行号区间、字符偏移、token 数与首行预览。
- **Entity & Code Landmarks**: Indexes capitalized terms, inline code identifiers, and fenced code blocks per section for fast symbol lookup.
  **实体与代码地标**：为每个章节自动提取关键术语、行内代码符号与代码块标记。
- **Targeted Section Retrieval**: Fetches only matching sections under a strict token budget and reports exact savings vs reading the full document.
  **预算约束精准取段**：在 token 预算内按查询或锚点 ID 拉取目标章节并统计节省率。
- **Anchor Lookup**: Resolves queries against anchor IDs, slugs, headings, and entities with explainable match reasons.
  **锚点快速定位**：支持按锚点 ID、标题、关键词与符号精准定位。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_anchor_index` | Build a structured jump-table index of sections, line ranges, entities, and previews. |
| `render_skeleton` | Render a compact indented jump-table outline with token savings ratio. |
| `fetch_section` | Retrieve one section by anchor ID or slug with exact line range and body. |
| `selective_read` | Retrieve top matching sections for a query within a strict token budget. |
| `find_entity_anchors` | Locate all section anchors mentioning a target entity or code symbol. |

## CLI Usage / 命令行用法

```bash
python -m src.context_anchor_idx --list-tools
python -m src.context_anchor_idx --tool render_skeleton --args '{"text": "# Intro\nHello world.\n## Details\nMore details here."}'
```

## Python API Example / Python 调用示例

```python
from src.context_anchor_idx import handle_tool

doc = "# Overview\nMemory index design.\n\n## Sharding\nConsistent hashing rings balance shards."
out = handle_tool("selective_read", {"text": doc, "query": "hashing shards", "token_budget": 40})
print(out["ok"], out["result"]["token_savings_ratio"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
