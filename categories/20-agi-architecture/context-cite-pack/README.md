# Chunk Provenance ID & Citation Packer / 检索片段溯源编号与引用上下文装包器

`superai-context-cite-pack` is a pure-stdlib MCP plugin for cleaning retrieved RAG passages, deduplicating overlapping spans, assigning stable short citation IDs, and packing grounding context blocks under strict token budgets.

本插件为纯 Python 3.12 标准库实现的检索片段溯源与引用装包器，支持样板行清理、重叠文本去重、稳定短引用 ID 映射与紧凑 XML/Markdown 证据块生成。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `pack_cited_context` | Strips boilerplate, deduplicates overlapping spans, assigns short IDs (`c1`, `c2` or hash IDs), and packs passages within `max_tokens`. | 清理样板文本、去除重叠片段、分配短引用 ID 并在 Token 预算内打包证据上下文。 |
| `strip_boilerplate` | Removes common navigation, cookie-banner, copyright, and repeated header/footer boilerplate lines from passages. | 识别并移除常见的导航栏、版权声明与重复页眉页脚样板行。 |
| `dedup_overlapping_spans` | Detects exact and high-overlap passage spans using Jaccard token overlap and merges/drops redundant passages. | 使用 Jaccard 词法重叠度检测并去重冗余的检索文本跨度。 |
| `resolve_citation_map` | Resolves short citation tags back to full document provenance metadata (source URI, title, offset, hash). | 将短引用编号还原为完整文档溯源元数据（标题、来源标识、指纹哈希）。 |

## CLI Usage / 命令行用法

```bash
python -m src.context_cite_pack --list-tools
python -m src.context_cite_pack --tool pack_cited_context --args '{"passages":[{"title":"Guide","text":"Zero trust rules apply to every plugin."}],"max_tokens":200}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
