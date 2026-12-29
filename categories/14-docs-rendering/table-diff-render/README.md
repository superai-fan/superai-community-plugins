# Tabular Dataset Row/Cell Diff HTML Renderer / 表格数据行列级差异高亮渲染器

**Plugin ID:** `superai-table-diff-render`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library row-and-cell diff engine for CSV and JSON tables: matches records by single or composite primary key, detects schema changes (added/removed columns), computes cell-level changes with numeric deltas, and renders concise Markdown tables or zero-CDN self-contained HTML diff reports with color-coded highlighting.

纯 Python 3.12 标准库实现的表格数据行列级差异比对工具，支持按单列或复合主键匹配 CSV/JSON 行，识别新增/删除列与单元格变更（含数值差额），并渲染 Markdown 变更表与零外链自包含 HTML 差异高亮报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `diff_tables` | Match CSV/JSON rows by primary key and compute row/column/cell diffs. | 按主键对比新旧表格，输出新增、删除、修改行及单元格差异。 |
| `summarize_numeric_deltas` | Aggregate numeric changes across modified rows for quick reconciliation. | 汇总修改行中数值字段的变化总额与最大增减幅度。 |
| `render_table_diff_markdown` | Render the row/cell diff and counts as concise Markdown. | 将表格差异统计与变更明细渲染为简洁 Markdown。 |
| `render_table_diff_html` | Render a zero-CDN self-contained HTML diff report with inline highlights. | 渲染含 KPI 卡片与行内差异高亮的零外链 HTML 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.table_diff_render --list-tools

python -m src.table_diff_render --tool diff_tables --args '{"old_data":"id,price\nA,10\nB,20","new_data":"id,price\nA,12\nC,30","key_columns":["id"]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
