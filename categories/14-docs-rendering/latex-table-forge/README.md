# Data-to-LaTeX Booktabs Table Forge / 数据转 LaTeX 学术三线表工坊

**Plugin ID:** `superai-latex-table-forge`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library generator for publication-quality LaTeX academic tables: parses CSV, JSON, or Markdown pipe tables, infers numeric vs text columns, emits `booktabs`, `longtable`, or `tabularx` environments with `\toprule`/`\midrule`/`\bottomrule`, supports `\textbf{}` best and `\underline{}` second-best highlighting per metric column, escapes special LaTeX characters safely, and lints raw LaTeX table snippets.

纯 Python 3.12 标准库实现的学术 LaTeX 三线表转换工具，支持解析 CSV、JSON 与 Markdown 表格，自动推断数值列并右对齐，输出 `booktabs` / `longtable` / `tabularx` 三线表，内置按列最优值加粗与次优值下划线标记、特殊字符安全转义以及 LaTeX 表格静态检查。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_tabular_data` | Parse CSV, JSON, or Markdown tables and infer column types. | 解析 CSV、JSON 或 Markdown 表格并推断每列数值/文本类型。 |
| `escape_latex_text` | Safely escape LaTeX special characters and normalize labels. | 安全转义 LaTeX 特殊字符并生成合规的 `\label` 标识符。 |
| `build_latex_table` | Convert tabular data into `booktabs`, `longtable`, or `tabularx` LaTeX code. | 将表格数据编译为带最优高亮与安全转义的 LaTeX 三线表代码。 |
| `lint_latex_table` | Audit LaTeX table code for missing captions, labels, or unescaped symbols. | 检查 LaTeX 表格的标题/标签缺失、列数不匹配及未转义特殊符号。 |

## CLI Usage / 命令行用法

```bash
python -m src.latex_table_forge --list-tools

python -m src.latex_table_forge --tool build_latex_table --args '{"source_format":"csv","data":"Model,F1,Latency\nBase,88.2,12.5\nPro,92.4,9.8","caption":"Benchmark Results","highlight":{"F1":"max","Latency":"min"}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
