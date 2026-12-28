# Makefile / Justfile Cross-OS Portability Linter (`make-task-bridge`)

Makefile 与任务脚本跨平台兼容性审计器 — pure Python 3.12 stdlib MCP plugin for portable task runners across WSL, Linux, macOS, and Windows.

## Overview / 简介

`make-task-bridge` statically audits `Makefile` and taskfile text offline with zero execution. It detects CRLF line endings, space-indented recipe lines instead of tabs, missing `.PHONY` declarations, undefined `$(VAR)` references, duplicate targets, missing `help` targets, and non-portable shell constructs (`sed -i`, `rm -rf`, `cp --parents`, `export` quirks, backslash paths), then renders portable target graphs and clean `.PHONY` + `help` scaffolding.

本插件纯离线运行（零执行、零子进程），静态审计 `Makefile` 与任务脚本中的 CRLF 换行、空格替代 Tab 的配方行、遗漏 `.PHONY`、未定义 `$(VAR)` 变量、重复目标、缺失 `help` 目标以及非可移植命令，并可生成 `.PHONY` 与 `help` 脚手架及依赖摘要。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_makefile` | Audit Makefile text for CRLF, space-indented recipes, missing `.PHONY`, duplicate targets, undefined vars, and non-portable recipes. | 审计 Makefile 文本中的 CRLF、空格缩进、遗漏 `.PHONY`、重复目标、未定义变量与非可移植配方。 |
| `extract_target_graph` | Parse targets, prerequisites, PHONY flags, doc comments, and undefined dependencies into a structured graph. | 解析目标、依赖关系、PHONY 标记、说明注释与未定义依赖，生成结构化依赖图。 |
| `check_var_references` | Compare declared variables against `$(VAR)` / `${VAR}` references (excluding standard Make builtins). | 对比已声明变量与 `$(VAR)` / `${VAR}` 引用（排除标准 Make 内置变量）。 |
| `render_phony_help` | Generate normalized `.PHONY` declarations and a portable `help` target listing documented tasks. | 生成规范化的 `.PHONY` 声明与可移植的 `help` 目标清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.make_task_bridge --list-tools

python -m src.make_task_bridge --tool audit_makefile --args '{"content": "test: \n    python3 -m pytest -q\n"}'

python -m src.make_task_bridge --tool extract_target_graph --args '{"content": ".PHONY: all test\nall: test ## Run checks\ntest: \n\tpython3 -m pytest -q\n"}'

python -m src.make_task_bridge --tool check_var_references --args '{"content": "PY := python3\ntest: \n\t$(PY) -m pytest $(FLAGS)\n"}'

python -m src.make_task_bridge --tool render_phony_help --args '{"content": "build: ## Build project\n\t@echo building\ntest: ## Run tests\n\t@echo testing\n"}'
```
