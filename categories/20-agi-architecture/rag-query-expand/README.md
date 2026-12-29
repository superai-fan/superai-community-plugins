# Offline Query Decomposition & HyDE Spec (`superai-rag-query-expand`)

**English** | Pure Python 3.12 stdlib MCP plugin that decomposes multi-hop user queries into atomic sub-queries, expands domain synonyms from lexicons, builds offline HyDE prompt specs, and compiles merged retrieval execution plans.

**中文** | 纯 Python 3.12 标准库 MCP 插件，可将多跳问题拆解为原子子查询、基于领域词典执行同义扩展、生成离线 HyDE 假设文档模板并编译合并检索执行计划。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `decompose_query` | Split compound/multi-hop questions into atomic sub-queries / 将复合或多跳查询拆解为原子子问题 |
| `expand_synonyms` | Expand query terms using built-in + custom domain lexicons / 使用内置与自定义词库扩展查询同义词 |
| `build_hyde_spec` | Generate structured offline HyDE hypothetical-doc templates / 生成结构化离线 HyDE 假设文档提示模板 |
| `compile_retrieval_plan` | Merge sub-queries, expansions, and fusion weights into a plan / 将子查询、扩展词与融合权重编排为检索计划 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_query_expand --list-tools
python -m src.rag_query_expand --tool decompose_query --args '{"query":"Compare RAG latency vs accuracy and explain caching impact"}'
```
