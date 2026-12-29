# Multi-Document RAG Prompt Budget Slicer (`superai-prompt-token-pack`)

**English** | Pure Python 3.12 stdlib MCP plugin that allocates fixed context budgets across system prompts, user queries, chat history, and multi-document RAG snippets using proportional and water-filling allocation with exact truncation receipts.

**中文** | 纯 Python 3.12 标准库 MCP 插件，采用比例分配与注水均衡算法在系统指令、查询、对话历史与多篇 RAG 检索文档间动态分配 Token 预算，并生成完整裁剪回执。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `allocate_waterfill_budget` | Distribute token budget evenly via water-filling with unused spillover / 采用注水法分配各段预算并回收富余配额 |
| `allocate_proportional_budget` | Split token budget proportionally by relevance/priority weights / 按相关性或优先级权重比例分配预算 |
| `pack_rag_prompt` | Slice system, query, history, and docs into one packed prompt / 将系统、问题、历史与文档按预算打包为完整提示词 |
| `audit_budget_utilization` | Report slack, truncation loss, and per-slot utilization / 审计各槽位预算利用率、闲置余量与截断损失 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_token_pack --list-tools
python -m src.prompt_token_pack --tool allocate_waterfill_budget --args '{"demands":{"doc1":500,"doc2":100,"doc3":400},"total_budget":600}'
```
