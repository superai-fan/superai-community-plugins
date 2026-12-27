# Dataset Schema & Data Dictionary Compiler / 数据集字典与字段说明书编译器

**Plugin ID:** `superai-codebook-doc-gen`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library compiler that generates bilingual EN/ZH data dictionaries (codebooks) from CSV or JSONL sample data: infers field types (`integer`, `float`, `boolean`, `date`, `datetime`, `email`, `string`), computes null rates, cardinality, and numeric quantiles (`min`/`p50`/`p90`/`max`), flags potential PII risks with masking recommendations, and outputs Markdown or zero-CDN self-contained HTML documentation.

纯 Python 3.12 标准库实现的数据集字典编译器，从 CSV 或 JSONL 样本自动推断字段类型、计算缺失率/唯一基数与数值分位数（最小值/中位数/P90/最大值），识别潜在 PII 隐私风险并自动脱敏示例值，输出双语 Markdown 与零外链 HTML 字段说明书。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `infer_codebook` | Infer types, null rates, cardinality, quantiles, and PII risks from CSV/JSONL. | 自动推断字段类型、缺失率、基数、分位数与隐私风险标识。 |
| `detect_pii_risks` | Audit field names and sample patterns for potential PII exposure. | 审计字段名与样本格式中的潜在 PII 隐私风险与脱敏建议。 |
| `render_codebook_markdown` | Render a bilingual EN/ZH data dictionary as Markdown tables. | 输出中英文双语 Markdown 数据字典字段说明表格。 |
| `render_codebook_html` | Render a zero-CDN self-contained HTML data dictionary page. | 渲染含 KPI 卡片与类型/隐私徽章的零外链 HTML 数据字典页。 |

## CLI Usage / 命令行用法

```bash
python -m src.codebook_doc_gen --list-tools

python -m src.codebook_doc_gen --tool infer_codebook --args '{"source_format":"csv","data":"id,age,email\n1,28,alice@example.com\n2,34,bob@example.com"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
