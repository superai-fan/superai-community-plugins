# Tender & Bid Document Typesetter / 标书精排与合规校验器

**Plugin ID:** `superai-bid-doc-typesetter`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for tender/RFP compliance verification, cross-section consistency auditing (currency amounts, dates, durations, warranty terms), hierarchical clause numbering, and zero-CDN print-ready HTML document rendering with automatic table of contents.

纯 Python 3.12 标准库实现的标书与招标文件处理工具集，支持响应合规矩阵校验、跨章节金额/日期/工期/质保期一致性审计、多级条款自动编号以及零外链可打印 HTML（含封面与自动目录）渲染。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_compliance_matrix` | Verify mandatory and scored RFP requirements against bidder responses and compute risk/coverage. | 校验强制条款与评分条款的响应状态，输出覆盖率、缺失项与风险等级。 |
| `audit_cross_section_consistency` | Detect conflicting amounts, dates, durations, and warranty periods across bid sections. | 抽取跨章节金额、日期、交付周期与质保条款并标记冲突值。 |
| `number_clauses` | Apply `numeric`, `chinese`, or `legal` hierarchical numbering and generate an anchored TOC. | 按数字式、中式或法务式生成多级条款编号与带锚点目录。 |
| `render_print_html` | Render a zero-CDN print-ready HTML bid document with cover page, TOC, sections, and compliance table. | 渲染零外链、支持 `@media print` 分页的 HTML 标书成品（含封面、目录与合规表）。 |

## CLI Usage / 命令行用法

```bash
python -m src.bid_doc_typesetter --list-tools

python -m src.bid_doc_typesetter --tool check_compliance_matrix --args '{"requirements":[{"id":"REQ-1","title":"ISO 27001","mandatory":true,"weight":10}],"responses":[{"req_id":"REQ-1","status":"comply","section":"3.1","note":"Attached"}]}'

python -m src.bid_doc_typesetter --tool number_clauses --args '{"style":"chinese","markdown":"# Technical Plan\n## Architecture\n### Security"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
