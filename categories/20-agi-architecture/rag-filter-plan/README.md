# RAG Metadata Filter & Pushdown Planner (`superai-rag-filter-plan`)

**English** | Pure Python 3.12 stdlib MCP plugin that validates structured RAG metadata filter ASTs (`eq`, `ne`, `in`, `gt`, `gte`, `lt`, `lte`, `and`, `or`, `not`), estimates filter selectivity from corpus cardinality stats, and recommends pre-filter, post-filter, or exact-scan pushdown plans.

**中文** | 纯 Python 3.12 标准库 MCP 插件，校验结构化 RAG 元数据过滤条件 AST，结合语料字段基数统计估算选择率，并推荐预过滤、后过滤、精确扫描或混合下推执行计划。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_filter_ast` | Validate filter AST operators, fields, and nesting depth / 校验过滤条件 AST 操作符、字段与嵌套深度 |
| `estimate_selectivity` | Estimate matching document fraction and count from stats / 基于字段统计估算过滤条件选择率与命中数 |
| `plan_filter_execution` | Choose pre-filter, post-filter, or exact brute-force scan / 选择预过滤、后过滤或精确扫描执行策略 |
| `apply_filter_in_memory` | Execute a validated filter AST over sample record arrays / 在样本记录集上运行确定性过滤筛选 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_filter_plan --list-tools
python -m src.rag_filter_plan --tool plan_filter_execution --args '{"filter":{"op":"eq","field":"tenant","value":"acme"},"corpus_size":100000,"field_stats":{"tenant":{"cardinality":100}}}'
```
