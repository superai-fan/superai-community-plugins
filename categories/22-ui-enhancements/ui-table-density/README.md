# Data Table Row-Height & Scannability QA (`ui-table-density`)

数据表格行高列数与可读性密度审计器。

Pure Python 3.12 stdlib table UX auditor evaluating declarative table column/row specs for horizontal scan fatigue, right-aligned numeric consistency, `font-variant-numeric: tabular-nums`, row-height density tiers (`compact` 36px, `comfortable` 48px, `spacious` 56px), touch-target safety, and sticky-column mobile plans.

纯 Python 3.12 标准库表格可读性审计工具，评估列数过载、行高密度、数值列右对齐与等宽数字规范，并输出响应式固定列规划与三档密度 CSS 变量。

## MCP Tools / 工具列表

1. **`audit_table_spec`**: Validates table column specs (column count, numeric right-alignment, `tabular_nums`, row height vs font size, header wrapping, sticky primary column).
   全面审计数据表规格中的列数、数值右对齐、`tabular-nums`、行高舒适度及固定列策略。
2. **`plan_sticky_columns`**: Generates a responsive column visibility and sticky-left/sticky-right pinning plan for mobile, tablet, and desktop viewports.
   为移动、平板与桌面视口规划列显示优先级及左右固定列方案。
3. **`estimate_table_viewport`**: Computes visible rows above the fold and horizontal overflow width across viewport sizes given density preset and column widths.
   按密度预设与列宽计算首屏可见行数与横向溢出宽度。
4. **`export_density_css`**: Emits CSS custom properties and utility classes for `compact`, `comfortable`, and `spacious` table density modes plus `tabular-nums` and sticky helpers.
   导出三档密度模式与等宽数字/固定列 CSS 样式代码。

## CLI Usage / 命令行用法

```bash
python -m src.ui_table_density --list-tools
python -m src.ui_table_density --tool audit_table_spec --args '{"columns":[{"name":"Name","type":"text"},{"name":"Amount","type":"currency","align":"left"}],"row_height_px":44}'
python -m src.ui_table_density --tool plan_sticky_columns --args '{"columns":[{"name":"ID","priority":1,"width_px":100},{"name":"Status","priority":1,"width_px":120},{"name":"Notes","priority":3,"width_px":260}]}'
python -m src.ui_table_density --tool export_density_css --args '{}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
