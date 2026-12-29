# Lost-in-the-Middle Context Reorderer (`superai-rag-context-order`)

**English** | Pure Python 3.12 stdlib MCP plugin that reorders ranked RAG chunks into U-shaped edge-heavy layouts (high-relevance items at start and end) to mitigate lost-in-the-middle attention decay, tracking rank provenance and comparing weighted attention exposure.

**中文** | 纯 Python 3.12 标准库 MCP 插件，将检索切片重排为首尾高相关的 U 型布局以缓解大模型“中间遗忘”现象，同时保留原始排名溯源并量化注意力暴露度提升。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `reorder_u_shaped` | Place top-ranked chunks alternately at edges vs middle / 按 U 型规则将高相关切片交替置放于首尾 |
| `reorder_grouped_by_doc` | Group chunks by source document placing best groups at edges / 按来源文档分组并将高分文档组放于首尾 |
| `score_position_exposure` | Model U-shaped attention exposure for any chunk ordering / 按 U 型注意力曲线评估任意排列的暴露分 |
| `compare_context_layouts` | Compare linear, reverse, and U-shaped layout scores / 横向对比顺序、逆序与 U 型布局的暴露度 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_context_order --list-tools
python -m src.rag_context_order --tool reorder_u_shaped --args '{"chunks":[{"id":"c1","score":0.9},{"id":"c2","score":0.8},{"id":"c3","score":0.5},{"id":"c4","score":0.2}]}'
```
