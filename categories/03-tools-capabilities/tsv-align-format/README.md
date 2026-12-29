# CJK-Aware Table Formatter / CJK 对齐表格格式化与转换器

Pure-Python 3.12 stdlib tabular formatter and converter with accurate East-Asian double-width alignment across JSON, CSV, TSV, and Markdown tables.
纯 Python 3.12 标准库表格格式化与转换插件，精确计算中日韩双宽字符显示宽度，支持 JSON/CSV/TSV/Markdown 互转与多种终端排版样式。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **CJK Double-Width Alignment**: Uses `unicodedata.east_asian_width` so mixed Chinese/English columns align pixel-perfectly in monospace terminals and Markdown.
  **宽字符精准对齐**：正确处理全角与中日韩字符宽度，解决中英混排错位。
- **Multiple Output Styles**: Renders `markdown`, Unicode `box`, `compact`, `csv`, and `tsv` tables with numeric right-alignment and optional sorting.
  **多种输出样式**：支持 Markdown、线框、紧凑、CSV 与 TSV，自动右对齐数值列。
- **Cross-Format Conversion & Transposition**: Converts between formats, selects/reorders columns, and transposes wide tables into vertical views.
  **格式互转与行列转置**：支持列裁剪、重排与转置。
- **Width-Aware Cell Wrapping & Truncation**: Truncates with ellipsis or wraps long mixed-width cells cleanly into multi-line boxed rows.
  **宽字符安全折行与截断**：防止半个宽字符被切断导致乱码或错位。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `format_table` | Render JSON/CSV/TSV/Markdown tables with CJK alignment, sorting, and chosen style. |
| `convert_table` | Convert tables across `json`, `csv`, `tsv`, and `markdown` with column selection. |
| `measure_display_widths` | Compute East-Asian display widths and optimal column budgets. |
| `transpose_table` | Transpose rows and columns of a table and format output. |
| `wrap_table_cells` | Render a multi-line boxed table wrapping long cells at CJK-aware widths. |

## CLI Usage / 命令行用法

```bash
python -m src.tsv_align_format --list-tools
python -m src.tsv_align_format --tool format_table --args '{"data": [{"项目": "引擎", "分数": 98}, {"项目": "API", "分数": 92}], "style": "box"}'
```

## Python API Example / Python 调用示例

```python
from src.tsv_align_format import handle_tool

out = handle_tool("format_table", {"text": "name\tscore\n阿尔法\t95\nBeta\t100\n", "input_format": "tsv", "style": "markdown"})
print(out["ok"])
print(out["result"]["formatted"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
