# REST Pagination & Filtering Contract QA (`api-pagination-qa`)

**REST 分页排序与过滤契约规范审计器** — Pure Python 3.12 stdlib auditor validating declarative REST list-endpoint specifications for pagination style consistency (`cursor`, `offset`, `page`), max-limit bounds, stable tie-breaker sorting, and filter parameter typing.

## MCP Tools

- `audit_list_endpoints`: checks each list endpoint for pagination bounds, cursor/offset response parity, deterministic sort tie-breakers, and typed filter enums/operators.
- `check_pagination_consistency`: audits cross-endpoint uniformity (mixed styles, inconsistent parameter names like `limit` vs `pageSize`).
- `recommend_cursor_contract`: outputs a standardized cursor-pagination query/response JSON contract snippet.
- `render_pagination_qa_markdown`: compiles endpoint findings and consistency score into a Markdown review report.

## CLI Usage

```bash
python -m src.api_pagination_qa --list-tools
python -m src.api_pagination_qa --tool recommend_cursor_contract --args '{"resource": "orders"}'
```

## 中文说明

纯 Python 标准库 REST 分页与过滤契约审计工具，检查游标/偏移混用、最大 limit 缺失、非稳定排序及过滤字段类型风险，并输出推荐游标契约。
