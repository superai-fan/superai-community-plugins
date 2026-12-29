# Cross-OS CI Script Path & Quote Auditor (`wsl-path-lint-ci`)

跨平台 CI 脚本路径与引号安全审计器 — pure Python 3.12 stdlib MCP plugin for portable CI command auditing across WSL, Linux, macOS, and Windows.

## Overview / 简介

`wsl-path-lint-ci` statically audits CI shell script lines offline with zero execution. It detects CRLF endings, unquoted `$VAR` path expansions, hardcoded `/mnt` or drive-prefixed paths, backslash path separators, bare `cd` without failure guards, risky `rm -rf $VAR` expansions, and non-portable home prefixes, and produces rewrite hints plus aggregate batch CI reports.

本插件纯离线运行（零执行、零子进程），静态审计 CI Shell 脚本中的 CRLF 换行、未加引号路径变量、硬编码 `/mnt` 或盘符路径、反斜杠路径拼接、缺少错误保护的 `cd`、危险的 `rm -rf` 变量展开以及不可移植路径，并输出修复建议与批量 CI 汇总报告。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_ci_script` | Audit shell/CI script text for quoting, `/mnt` traps, backslashes, CRLF, and unsafe path operations. | 审计 CI Shell 脚本中的引号安全、`/mnt` 性能陷阱、反斜杠、CRLF 与危险路径操作。 |
| `audit_ci_jobs` | Run batch audits across named CI job definitions (`name`, `script`, `os`). | 批量审计多个命名 CI 任务定义（名称、脚本、操作系统）。 |
| `check_path_literals` | Extract and classify path literals from script text (native, `/mnt`, drive, relative, variable). | 从脚本文本中提取并分类路径字面量（原生、`/mnt`、盘符、相对、变量）。 |
| `suggest_ci_fixes` | Emit deterministic quoting and portability fix suggestions for flagged lines. | 为命中问题的脚本行生成确定性引号与可移植性修复建议。 |

## CLI Usage / 命令行用法

```bash
python -m src.wsl_path_lint_ci --list-tools

python -m src.wsl_path_lint_ci --tool audit_ci_script --args '{"script": "cp $SRC $DST\n"}'

python -m src.wsl_path_lint_ci --tool audit_ci_jobs --args '{"jobs": [{"name": "build", "script": "python3 -m pytest -q\n"}]}'

python -m src.wsl_path_lint_ci --tool check_path_literals --args '{"script": "cd /mnt/e/workspace/app\n"}'

python -m src.wsl_path_lint_ci --tool suggest_ci_fixes --args '{"script": "rm -rf $BUILD_DIR\n"}'
```
