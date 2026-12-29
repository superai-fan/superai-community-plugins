# Responsive Data Table Column Planner (`superai-table-column-plan`)

## English

Pure Python 3.12 standard-library MCP plugin for planning responsive data table column widths, priority-based breakpoint visibility, sticky column offsets, truncation behavior, and accessible zero-CDN HTML5 table markup.

### Tools

- `plan_column_widths`: Estimate pixel/percentage column widths from headers and sample rows with CJK-aware text width measurement, alignment rules, and ellipsis truncation hints.
- `compute_breakpoint_visibility`: Determine which columns remain visible or fold into a detail drawer across `xs`, `sm`, `md`, `lg`, and `xl` viewports based on column priority.
- `compute_sticky_offsets`: Calculate exact CSS `left` and `right` sticky offsets for pinned leading and trailing columns with overlap warnings.
- `render_table_html`: Generate a self-contained, zero-CDN, WCAG-accessible HTML5 `<table>` scaffold with `<caption>`, `scope="col"`, `aria-sort`, sticky CSS, and responsive hiding media queries.

### CLI Usage

```bash
python -m src.table_column_plan --list-tools
python -m src.table_column_plan --tool plan_column_widths --args '{"columns":[{"key":"id","label":"ID","priority":1,"pin":"left"},{"key":"name","label":"Name","priority":1},{"key":"amount","label":"Amount","type":"number","priority":2}],"container_width":960}'
python -m src.table_column_plan --tool compute_breakpoint_visibility --args '{"columns":[{"key":"id","label":"ID","priority":1},{"key":"notes","label":"Notes","priority":4}]}'
python -m src.table_column_plan --tool compute_sticky_offsets --args '{"columns":[{"key":"select","width_px":48,"pin":"left"},{"key":"id","width_px":110,"pin":"left"},{"key":"actions","width_px":96,"pin":"right"}]}'
python -m src.table_column_plan --tool render_table_html --args '{"caption":"Orders","columns":[{"key":"id","label":"Order ID","priority":1,"pin":"left"},{"key":"total","label":"Total","type":"number","priority":2}],"rows":[{"id":"ORD-1","total":120.5}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的响应式数据表列宽与折叠规划器，零外部依赖、零 CDN 资源。

### 工具列表

- `plan_column_widths`：结合中英文字符视觉宽度计算表头与采样数据的推荐列宽、百分比、对齐方式及截断提示。
- `compute_breakpoint_visibility`：按优先级计算各断点（`xs`–`xl`）下保留展示与折叠收起的列集合。
- `compute_sticky_offsets`：计算左右固定列（sticky）的精确 `left` / `right` 偏移量与宽度占比告警。
- `render_table_html`：导出零 CDN、自包含、符合无障碍规范的 HTML5 表格代码与响应式样式。

### 命令行用法

```bash
python -m src.table_column_plan --list-tools
python -m src.table_column_plan --tool plan_column_widths --args '{"columns":[{"key":"name","label":"名称"},{"key":"price","label":"金额","type":"number"}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
