# Mermaid Diagram Syntax & Layout Linter / Mermaid 图表语法校验与精修器

**Plugin ID:** `superai-mermaid-lint-fix`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library linter and autofixer for Mermaid diagrams (`flowchart`/`graph`, `sequenceDiagram`, `stateDiagram-v2`, `erDiagram`): detects unquoted special characters in node labels, inline HTML tags, reserved IDs (`end`), unclosed `subgraph`/`alt`/`loop` blocks, unreachable nodes, and cycles; deterministically fixes common quoting and HTML issues; and batch-audits fenced Mermaid blocks inside Markdown documents.

纯 Python 3.12 标准库实现的 Mermaid 图表语法校验与精修工具，支持流程图、时序图、状态图与 ER 图，检测节点标签未加引号的特殊字符、内联 HTML 标签、保留字节点 ID、未闭合块与不可达节点，提供确定性自动修复，并支持批量检查 Markdown 文档中的所有 Mermaid 代码块。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_mermaid` | Validate Mermaid syntax, quoting, block balance, and reserved IDs. | 校验 Mermaid 图表类型、引号规范、块闭合与保留字 ID。 |
| `autofix_mermaid` | Deterministically quote unsafe labels, strip HTML tags, and fix reserved IDs. | 自动给含特殊字符标签加引号、清除 HTML 标签并修复保留字 ID。 |
| `analyze_mermaid_graph` | Compute node/edge metrics, roots, leaves, unreachable nodes, and cycles. | 分析节点/边数量、根节点、叶节点、不可达节点与循环依赖。 |
| `extract_and_lint_markdown` | Extract and lint every fenced `mermaid` code block inside Markdown. | 提取并批量校验 Markdown 文档中的全部 Mermaid 代码块。 |

## CLI Usage / 命令行用法

```bash
python -m src.mermaid_lint_fix --list-tools

python -m src.mermaid_lint_fix --tool autofix_mermaid --args '{"diagram":"flowchart LR\n  A[Start (Init)] --> B[Done]"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
