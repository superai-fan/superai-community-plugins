# Markdown Table Formatter, Sorter & Linter / Markdown 表格对齐排序与规范整理器

**Plugin ID:** `superai-md-table-beautify`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library GFM Markdown table formatter powered by `unicodedata.east_asian_width` for crisp CJK + Latin column alignment: parses pipe tables (respecting escaped `\|`), flags ragged rows and malformed delimiter rows, beautifies and pads columns, sorts numerically or alphabetically by any column, and converts tables to CSV or JSON.

纯 Python 3.12 标准库实现的 GFM Markdown 表格排版工具，基于 `unicodedata.east_asian_width` 精确对齐中英文宽字符列宽，支持转义竖线 `\|`、检测行列数不一致与非法分隔行、按数值或字典序排序，以及无损转换为 CSV 或 JSON。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_markdown_table` | Detect ragged rows, missing separators, and malformed alignment cells. | 检测参差不齐的行、缺失分隔行与非法对齐语法。 |
| `format_markdown_table` | Align and pad GFM table columns using CJK-aware display widths. | 按中英文宽字符显示宽度对齐补齐 GFM 表格列。 |
| `sort_markdown_table` | Sort table rows numerically or lexicographically by column name/index. | 按列名或列索引对表格执行数值或文本排序并重新对齐。 |
| `convert_markdown_table` | Convert a GFM Markdown table to normalized CSV or JSON. | 将 Markdown 表格转换为标准 CSV 或 JSON 数组。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_table_beautify --list-tools

python -m src.md_table_beautify --tool format_markdown_table --args '{"markdown":"|Name|Score|\n|---|---:|\n|Alpha|9|\n|Beta|100|"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
