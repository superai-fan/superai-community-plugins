# Dynamic Tool-Subset Shortlist Selector (`superai-agent-tool-rank`)

**English** | Pure Python 3.12 stdlib MCP plugin that uses BM25 lexical scoring plus intent-tag boosts to select the top-K relevant tools for a user query, measuring exact schema token savings and fallback recall.

**中文** | 纯 Python 3.12 标准库 MCP 插件，利用 BM25 词法匹配与意图标签加权，为用户查询动态筛选 Top-K 相关 MCP 工具子集，并量化工具 Schema Token 节省率与召回质量。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `select_tool_shortlist` | Rank catalog tools via BM25 + intent tags for a query / 按 BM25 与意图标签为查询筛选工具子集 |
| `estimate_schema_savings` | Compare full catalog vs shortlisted schema token cost / 对比全量与精简后工具 Schema 的 Token 成本 |
| `batch_route_queries` | Batch-test top-K routing recall and MRR on labeled queries / 在标注查询集上批量检验召回率与 MRR |
| `audit_catalog_ambiguity` | Flag overlapping tool descriptions with high lexical collision / 审计描述高度重叠、易误路由的工具对 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_rank --list-tools
python -m src.agent_tool_rank --tool select_tool_shortlist --args '{"query":"parse csv table","tools":[{"name":"csv_parse","description":"Parse CSV rows into JSON"},{"name":"wav_trim","description":"Trim silent WAV audio"}],"top_k":1}'
```
