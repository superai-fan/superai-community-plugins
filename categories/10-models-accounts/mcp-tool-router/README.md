# MCP Tool Intent Router / MCP 工具意图路由器

Pure-Python 3.12 stdlib offline natural-language-to-MCP-tool matcher and disambiguator using BM25, parameter/intent overlap, and argument-extractability checks.
纯 Python 3.12 标准库离线自然语言到 MCP 工具匹配与消歧器，结合 BM25、参数/意图重叠及参数可提取性评估，输出 top-K 排序与次优置信度告警。

- Homepage: <https://superai.fan/plugins/mcp-tool-router>
- License: MIT

## Features / 核心功能

- **Hybrid Lexical Ranking**: Combines BM25 scoring over tool name, description, tags, and parameter metadata with direct intent-tag and parameter-name overlap bonuses.
  **混合词法排序**：融合工具名、描述、标签与参数的 BM25 分数与意图/参数关键词重叠加权。
- **Arg-Extractability Check**: Detects whether required parameters (numbers, dates, quoted strings, URLs, emails, JSON blobs) can be plausibly extracted from the user query.
  **参数可提取度评估**：检查用户请求中是否包含必填参数对应的数值、日期、引用文本、URL、邮箱或 JSON 片段。
- **Margin-to-Second-Best Alerts**: Computes top-1 confidence and margin over top-2 to flag ambiguous routing decisions that merit user clarification.
  **次优差距消歧告警**：计算首选置信度及与次优工具的差距，及时标记易混淆调用。
- **Batch Accuracy Eval**: Scores top-1 and top-K routing accuracy across labeled query test suites.
  **批量准确率评测**：在标注查询集上统计 Top-1 / Top-K 命中率与歧义率。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `route_query` | Match a natural-language query to top-K MCP tools with confidence and margin alerts. |
| `extract_arg_signals` | Detect extractable typed signals (number, url, email, date, json, quoted) in a query. |
| `evaluate_routing` | Evaluate top-1 / top-K routing accuracy over a labeled query benchmark. |
| `check_ambiguity_pairs` | Surface test queries where top-1 and top-2 tool scores sit below a margin threshold. |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_tool_router --list-tools
python -m src.mcp_tool_router --tool route_query --args '{"query": "check invoice 42 status", "tools": [{"name": "get_invoice", "description": "Look up invoice status by ID", "inputSchema": {"type": "object", "properties": {"invoice_id": {"type": "integer"}}, "required": ["invoice_id"]}}]}'
```

## Python API Example / Python 调用示例

```python
from src.mcp_tool_router import handle_tool

tools = [{"name": "send_mail", "description": "Send email message to recipient."}]
out = handle_tool("route_query", {"query": "send email to alice@example.com", "tools": tools})
print(out["ok"], out["result"]["top_tool"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
