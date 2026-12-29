# Multi-Column Table Query & Facet Engine (`superai-table-sort-filter`)

## English

Pure Python 3.12 standard-library MCP plugin providing UI data-grid filtering, multi-column typed sorting (nulls last), full-text search, categorical facet counts, column summaries, and pagination windows.

### Tools

- `query_table_rows`: Filter (`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `contains`, `in`), full-text search, multi-column sort, and paginate row arrays.
- `compute_table_facets`: Compute top-N categorical value counts and missing-value counts for filter sidebars.
- `summarize_table_columns`: Infer column types and compute min, max, mean, distinct, and null stats.
- `build_pagination_window`: Compute UI pagination buttons (with ellipsis gaps), range text, and navigation flags.

### CLI Usage

```bash
python -m src.table_sort_filter --list-tools
python -m src.table_sort_filter --tool query_table_rows --args '{"rows":[{"name":"Ada","dept":"Eng","score":98},{"name":"Bob","dept":"Ops","score":82}],"filters":[{"column":"dept","op":"eq","value":"Eng"}],"sort":[{"column":"score","dir":"desc"}]}'
python -m src.table_sort_filter --tool compute_table_facets --args '{"rows":[{"dept":"Eng"},{"dept":"Eng"},{"dept":"Ops"}],"columns":["dept"]}'
python -m src.table_sort_filter --tool summarize_table_columns --args '{"rows":[{"qty":10},{"qty":20}]}'
python -m src.table_sort_filter --tool build_pagination_window --args '{"total_items":137,"page":4,"page_size":20}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的多列数据表排序、筛选与分面统计引擎，零外部依赖、零网络请求。

### 工具列表

- `query_table_rows`：支持多条件筛选、全文搜索、多列类型化排序（空值置底）与分页切片。
- `compute_table_facets`：统计分类列的高频取值计数与空值数量，用于侧边筛选栏。
- `summarize_table_columns`：推断列类型并计算最小/最大/均值/去重数/空值数。
- `build_pagination_window`：生成带省略号窗口的 UI 分页页码序列与区间摘要。

### 命令行用法

```bash
python -m src.table_sort_filter --list-tools
python -m src.table_sort_filter --tool build_pagination_window --args '{"total_items":240,"page":5,"page_size":20}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
