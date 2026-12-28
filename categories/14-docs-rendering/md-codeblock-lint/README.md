# Markdown Code-Fence Syntax & Info Auditor / Markdown 代码块语法与语言标注审计器

**Plugin ID:** `superai-md-codeblock-lint`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library auditor for fenced code blocks inside Markdown documents: extracts every ` ``` ` / `~~~` block with line numbers and language tags, validates embedded `json` (`json.loads`), `python` (`ast.parse`), and `ini` (`configparser`) snippets safely without executing code, flags missing language tags, unclosed fences, and line-width overflow, and computes language distribution summaries.

纯 Python 3.12 标准库实现的 Markdown 代码块静态质检器，提取文档中的全部围栏代码块及其行号/语言标识，零执行风险地校验 `json`、`python`（AST）与 `ini` 语法正确性，检测缺失语言标识、未闭合围栏及超宽行溢出风险，并统计语言分布。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_code_blocks` | Extract all fenced code blocks with language tags, lines, and widths. | 提取 Markdown 中的全部围栏代码块、语言标识与最大行宽。 |
| `audit_code_blocks` | Validate JSON/Python-AST/INI syntax, missing tags, unclosed fences, and widths. | 校验代码块语法、缺失语言标识、未闭合围栏与超宽行。 |
| `summarize_code_languages` | Report block counts and total line shares grouped by language tag. | 按语言标识统计代码块数量与代码行数占比。 |
| `render_codeblock_report_markdown` | Render a concise Markdown audit report for code-block hygiene. | 输出简洁的 Markdown 代码块质检报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.md_codeblock_lint --list-tools

python -m src.md_codeblock_lint --tool audit_code_blocks --args '{"markdown":"```json\n{\"ok\": true}\n```"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
