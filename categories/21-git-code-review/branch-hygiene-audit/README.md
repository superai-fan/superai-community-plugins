# Branch Hygiene Audit / 分支与提交卫生审计器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-branch-hygiene-audit`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/branch-hygiene-audit](https://superai.fan/plugins/branch-hygiene-audit)

## Overview / 概述

**Branch Hygiene Audit** analyzes branch and commit metadata JSON completely offline to flag stale branches, merged-but-undeleted branches, orphan/gone-upstream branches, naming-convention violations, heavily diverged branches, oversized commits, and WIP/fixup commits. All cleanup commands are emitted strictly as **text suggestions**—never executed.

**分支与提交卫生审计器**是一款纯 Python 3.12 标准库实现的离线仓库治理工具，基于分支与提交元数据 JSON 检测过期分支、已合并未清理分支、孤立分支、命名不规范分支、超大提交与 WIP/fixup 提交，并仅以文本建议形式输出清理命令。

## Features / 核心功能

- Branch staleness, merged, orphan, upstream-gone, divergence, and naming-convention auditing.
- Commit size, WIP/fixup/squash, and subject-quality auditing.
- Combined repository hygiene health score (`0..100`, grade `A`–`F`) with Markdown report and text-only cleanup plan.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `audit_branches` | Audit branch metadata JSON and emit findings plus text-only cleanup suggestions. |
| `audit_commits` | Audit commit metadata JSON for oversized changes, WIP markers, and weak messages. |
| `generate_hygiene_report` | Produce a combined health score, grade, and Markdown hygiene report. |

## CLI Usage / 命令行用法

```bash
python src/branch_hygiene_audit.py --list-tools
python src/branch_hygiene_audit.py --tool audit_branches --args '{"branches":[{"name":"feat/demo","merged":true,"last_commit_date":"2026-01-01"}],"reference_date":"2026-12-26"}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
