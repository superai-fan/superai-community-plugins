# HTML Data Grid & Sortable Table ARIA QA (`superai-aria-table-audit`)

## English

Pure Python 3.12 standard-library MCP plugin that parses HTML tables and ARIA data grids with `html.parser` to audit captions, header scopes, `aria-sort` semantics, cell-to-header ID associations, nested-table anti-patterns, and keyboard scroll wrappers.

### Tools

- `audit_data_table`: Check `<table>` structure for captions/names, `<thead>`, `<th scope>`, nested tables, and focusable scroll region wrappers.
- `audit_sortable_headers`: Validate `aria-sort` values, interactive `<button>` controls inside sortable `<th>` headers, and multiple active sort indicators.
- `check_cell_associations`: Verify `headers="..."` attributes on `<td>` elements point to existing `<th>` IDs and flag complex merged cells lacking associations.
- `generate_aria_grid_report`: Run all table accessibility audits together and emit a 0–100 score with bilingual EN/ZH remediation notes.

### CLI Usage

```bash
python -m src.aria_table_audit --list-tools
python -m src.aria_table_audit --tool audit_data_table --args '{"html":"<div role=\"region\" aria-label=\"Sales\" tabindex=\"0\"><table><caption>Sales</caption><thead><tr><th scope=\"col\">Region</th></tr></thead><tbody><tr><td>North</td></tr></tbody></table></div>"}'
python -m src.aria_table_audit --tool audit_sortable_headers --args '{"html":"<table><thead><tr><th scope=\"col\" aria-sort=\"ascending\"><button>Name</button></th></tr></thead></table>"}'
python -m src.aria_table_audit --tool check_cell_associations --args '{"html":"<table><tr><th id=\"c1\">Col</th></tr><tr><td headers=\"c1\">Val</td></tr></table>"}'
python -m src.aria_table_audit --tool generate_aria_grid_report --args '{"html":"<table><tr><td>A</td></tr></table>"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的 HTML 数据表格排序与无障碍 ARIA 审计器，零外部依赖、零网络请求。

### 工具列表

- `audit_data_table`：审计表格标题、`<thead>`、`<th scope>`、嵌套表格坏味道与可聚焦滚动包裹容器。
- `audit_sortable_headers`：校验 `aria-sort` 取值合法性、可排序表头内部交互按钮及多列同时激活排序问题。
- `check_cell_associations`：检查 `<td>` 的 `headers` 属性是否引用了真实存在的 `<th>` ID 以及跨行/跨列单元格关联。
- `generate_aria_grid_report`：综合输出 0–100 评分与中英双语修复建议。

### 命令行用法

```bash
python -m src.aria_table_audit --list-tools
python -m src.aria_table_audit --tool generate_aria_grid_report --args '{"html":"<table><tr><td>A</td></tr></table>"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
