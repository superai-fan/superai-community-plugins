# Parent-Child Hierarchical Document Chunker / 父子层级文档切片与索引映射器

`superai-rag-hybrid-split` is a pure-stdlib MCP plugin for building linked parent/child hierarchical document chunks with heading breadcrumbs, exact character offsets, integrity checks, and hit expansion.

本插件为纯 Python 3.12 标准库实现的父子层级文档切片器，为检索小块保留完整标题路径与字符偏移，并支持命中子块后安全去重扩展至父级上下文。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `split_hierarchical` | Splits Markdown documents into linked parent context blocks and child retrieval chunks with heading paths and char offsets. | 将 Markdown 文档切分为关联的父级上下文块与子级检索块，保留标题路径与字符偏移。 |
| `expand_child_hits` | Expands matched child chunk IDs back to unique parent chunks respecting an optional `max_tokens` context cap. | 将命中的子块 ID 扩展还原为去重后的父块上下文，并遵守 Token 上限。 |
| `audit_hierarchy` | Verifies every child links to an existing parent, offsets lie in range, and no orphan parents exist. | 校验每个子块均有有效父块引用、字符偏移合法且无孤立父块。 |
| `render_index_outline` | Renders a concise Markdown tree outline showing parent sections, heading paths, and child chunk counts. | 生成展示父级章节、标题路径与子块数量的 Markdown 索引大纲。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_hybrid_split --list-tools
python -m src.rag_hybrid_split --tool split_hierarchical --args '{"text":"# Guide\nFirst sentence. Second sentence.","parent_tokens":60,"child_tokens":20}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
