# PR Summary Writer / PR 摘要生成器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-pr-summary-writer`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `cloud_mcp`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/pr-summary-writer](https://superai.fan/plugins/pr-summary-writer)

## Overview / 概述

**PR Summary Writer** converts unified Git diffs into structured pull-request descriptions in pure Python 3.12 stdlib. It extracts changed modules and language symbols, estimates change risk and blast radius across architectural layers, and generates a tailored reviewer checklist plus test-plan Markdown.

**PR 摘要生成器**基于纯 Python 3.12 标准库将 Unified Git Diff 转换为结构化 PR 描述，自动提取变更模块与代码符号，评估风险等级与跨层影响半径，并生成可执行的评审检查清单和测试计划 Markdown。

## Features / 核心功能

- Multi-language symbol extraction (Python, JavaScript/TypeScript, Go, Rust, and Markdown headings).
- Heuristic risk scoring (`0..100`) and level (`low` / `medium` / `high` / `critical`) with blast-radius layer detection.
- Full PR description synthesis with Summary, Changes by Module, Changed Symbols, Checklist, and Test Plan.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `extract_diff_symbols` | Extract changed modules, file statuses, churn, and added/removed symbols from a diff. |
| `estimate_change_risk` | Calculate risk score, risk level, blast radius layers, and rationale bullets. |
| `generate_pr_description` | Synthesize complete Markdown PR description with checklist and test plan. |

## CLI Usage / 命令行用法

```bash
python src/pr_summary_writer.py --list-tools
python src/pr_summary_writer.py --tool generate_pr_description --args '{"title":"feat: add parser","diff":"diff --git a/app.py b/app.py\n+++ b/app.py\n@@ -1,0 +1,2 @@\n+def run():\n+    return 1\n"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
