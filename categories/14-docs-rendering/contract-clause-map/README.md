# Contract Clause Map & Diff Checklist / 合同条款结构映射与比对清单

**Plugin ID:** `superai-contract-clause-map`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library toolkit for structured contract review: parses Markdown, numeric, or Chinese legal clause hierarchies (`1.`, `1.1`, `第一条`, `Article 1`), checks coverage against built-in or custom contract template profiles (`saas`, `nda`, `procurement`), extracts obligations and deadline triggers, and generates zero-CDN side-by-side clause diff HTML reports.

纯 Python 3.12 标准库实现的合同结构化审查工具集，支持解析多级条款树（数字编号、中式“第X条”或英文 Article）、对照内置或自定义模板清单（SaaS/NDA/采购）检查缺失条款、提取履约义务与关键期限，并渲染零外链的并排条款差异 HTML 报告。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_clause_tree` | Parse raw contract text into a hierarchical clause tree and flat index. | 将合同文本解析为层级条款树与扁平条款索引。 |
| `check_clause_checklist` | Verify clause coverage against built-in (`saas`, `nda`, `procurement`) or custom checklists. | 按内置或自定义条款模板清单检查覆盖率、缺失项与风险等级。 |
| `extract_obligations_deadlines` | Extract mandatory obligations, durations, notice windows, and explicit dates. | 提取合同中的义务语句、通知期限、交付周期与明确日期。 |
| `render_clause_diff_html` | Compare baseline and revised contract texts into zero-CDN side-by-side diff HTML. | 对比基线与修订版合同文本，生成零外链并排条款差异 HTML。 |

## CLI Usage / 命令行用法

```bash
python -m src.contract_clause_map --list-tools

python -m src.contract_clause_map --tool check_clause_checklist --args '{"profile":"nda","text":"1. Confidentiality\nBoth parties shall protect info.\n2. Term\nThis agreement lasts 2 years."}'
```

## Testing / 测试

```bash
python -m pytest -q
```
