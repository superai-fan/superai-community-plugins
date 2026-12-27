# CSV/JSON Dataset to Executive Markdown Report / 数据表转高管摘要报表编译器

**Plugin ID:** `superai-csv-to-md-report`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library reporting engine turning CSV or JSON datasets into executive summaries: computes descriptive statistics (`min`, `max`, `mean`, `median`, `p90`, `p95`, `std_dev`), missing/unique counts, IQR outliers, and top-N/bottom-N rankings with share-of-total percentages, rendering both bilingual Markdown and zero-CDN self-contained HTML reports with inline CSS bar indicators.

纯 Python 3.12 标准库实现的数据摘要报表编译器，支持解析 CSV 或 JSON 数组并计算均值、中位数、P90/P95 分位数、标准差、缺失率、IQR 异常值与 Top-N 占比排名，输出双语高管摘要 Markdown 与零外链自包含 HTML 报表。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `profile_dataset` | Compute summary stats, percentiles, missing values, and IQR anomalies. | 计算字段统计摘要、分位数、缺失率与 IQR 异常值。 |
| `rank_top_n` | Rank top-N and bottom-N records by a numeric metric with share percentages. | 按指定数值指标输出 Top-N 与 Bottom-N 排名及占比。 |
| `render_executive_markdown` | Render a bilingual executive summary report as Markdown. | 生成双语高管摘要 Markdown 报表（含统计表与异常提醒）。 |
| `render_executive_html` | Render a zero-CDN self-contained HTML executive report with bar charts. | 渲染含 KPI 卡片与内联条形占比的零外链 HTML 报表。 |

## CLI Usage / 命令行用法

```bash
python -m src.csv_to_md_report --list-tools

python -m src.csv_to_md_report --tool render_executive_markdown --args '{"source_format":"csv","data":"Region,Revenue\nNorth,120\nSouth,95\nWest,180","metric_column":"Revenue","label_column":"Region"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
