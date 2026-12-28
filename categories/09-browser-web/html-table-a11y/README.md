# HTML Table Accessibility Auditor / HTML 表格无障碍审计器

Pure-Python 3.12 stdlib HTML `<table>` accessibility and semantic-structure auditor.
纯 Python 3.12 标准库 HTML `<table>` 无障碍与语义结构审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Structural Extraction**: Safely parses HTML tables via `html.parser`, capturing `<caption>`, `<thead>`/`<tbody>`/`<tfoot>`, `<th>`/`<td>`, `scope`, `headers`, `id`, `role`, and `colspan`/`rowspan`.
  **结构提取**：基于标准库 `html.parser` 提取表格标题、分区标签、表头/单元格属性及行列跨度。
- **WCAG Table Audit**: Flags missing `<caption>`, missing `<thead>`/`<tbody>`, missing `th[scope]`, broken `td[headers]` references, empty header cells, and inconsistent row column counts.
  **WCAG 审计**：检测缺失 `<caption>`、`<thead>`/`<tbody>`、`th[scope]`、无效 `headers` 引用、空表头及列数不一致问题。
- **Layout-Table Detection**: Distinguishes data tables from suspected layout tables (`role="presentation"`, single-column, no headers, nested tables).
  **布局表格识别**：区分数据表与疑似布局表（`role="presentation"`、单列、无表头或嵌套表）。
- **Accessible Table Generator**: Renders clean WCAG-compliant HTML data tables from headers and row matrices.
  **无障碍表格生成**：从表头与数据矩阵生成规范的 HTML 无障碍数据表。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_tables` | Extract structural details for all `<table>` elements in HTML. |
| `audit_table_a11y` | Audit HTML tables for captions, sections, scope, headers/id refs, and empty cells. |
| `detect_layout_tables` | Identify tables likely used for visual layout rather than tabular data. |
| `verify_headers_id_map` | Verify all `td[headers]` tokens resolve to existing `th[id]` elements. |
| `generate_accessible_table` | Generate a clean, accessible HTML `<table>` snippet from headers and rows. |

## CLI Usage / 命令行用法

```bash
python -m src.html_table_a11y --list-tools
python -m src.html_table_a11y --tool generate_accessible_table --args '{"caption": "Scores", "headers": ["Name", "Score"], "rows": [["Alice", "95"]]}'
```

## Python API Example / Python 调用示例

```python
from src.html_table_a11y import handle_tool

out = handle_tool("audit_table_a11y", {"html": "<table><tr><td>A</td></tr></table>"})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
