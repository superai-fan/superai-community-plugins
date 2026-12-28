# Git Diff Reviewer / Git Diff 自动评审器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-git-diff-reviewer`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/git-diff-reviewer](https://superai.fan/plugins/git-diff-reviewer)

## Overview / 概述

**Git Diff Reviewer** is a pure Python 3.12 stdlib unified diff parser and automated pull-request reviewer. It operates completely offline on unified diff text, flagging risky code patterns, bare exception handlers, missing docstrings on added public Python symbols, missing test updates, oversized hunks, debug prints, long lines, and TODO/FIXME markers.

**Git Diff 自动评审器**是一款纯 Python 3.12 标准库实现的 Unified Diff 解析与自动 PR 评审工具，完全离线运行，能够检测风险代码模式、宽泛异常捕获、新增公共 Python 符号缺失 docstring、缺失测试变更、过大代码段、调试输出、超长行与 TODO/FIXME 标记，并生成结构化行级评审建议。

## Features / 核心功能

- Unified diff parsing with per-file hunk offsets, additions, deletions, and rename/new/deleted status tracking.
- Automated line-level review rules with configurable thresholds (`max_hunk_lines`, `max_line_length`, `require_tests`, `require_docstrings`).
- Overall PR verdict calculation (`approve`, `comment`, `request_changes`) and severity breakdown.
- Structured summary and Markdown review comment export grouped by file and severity.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `parse_unified_diff` | Parse unified Git diff text into files, hunks, line numbers, and churn counts. |
| `review_git_diff` | Run automated review rules and return line-level comments plus verdict. |
| `summarize_review_comments` | Group review comments by file/severity/rule and render a Markdown report. |

## CLI Usage / 命令行用法

```bash
python src/git_diff_reviewer.py --list-tools
python src/git_diff_reviewer.py --tool parse_unified_diff --args '{"diff":"diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
