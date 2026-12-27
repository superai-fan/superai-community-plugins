# Cross-OS .gitattributes & EditorConfig Builder (`crlf-gitattr-gen`)

跨系统 .gitattributes 与 EditorConfig 生成器 — pure Python 3.12 stdlib MCP plugin for line-ending hygiene across Windows and WSL.

## Overview / 简介

`crlf-gitattr-gen` generates clean, deterministic `.gitattributes` and `.editorconfig` rulesets tailored to project stacks (`python`, `node`, `go`, `rust`, `web`, `docs`, `windows_scripts`). It enforces `lf` for source code, configs, and POSIX shell scripts, `crlf` for Windows batch/script extensions, and `binary` markers for media/archives, and audits existing `.gitattributes` or `.editorconfig` files for missing defaults, duplicate patterns, and CRLF corruption.

本插件纯离线运行（零文件写入、零子进程），按项目技术栈画像生成规范化的 `.gitattributes` 与 `.editorconfig` 规则集（源码与 POSIX 脚本统一 LF，Windows 脚本保持 CRLF，二进制文件标记 `binary`），并支持审计现有配置文件中的规则冲突与换行隐患。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `generate_gitattributes` | Generate a normalized `.gitattributes` ruleset from selected stack profiles and extra extensions. | 根据技术栈画像与额外扩展名生成规范化 `.gitattributes` 规则。 |
| `generate_editorconfig` | Generate a clean `.editorconfig` with LF/CRLF, indent style/size, charset, and trailing-whitespace rules. | 生成包含 LF/CRLF、缩进风格/宽度、字符集与末尾空格规则的 `.editorconfig`。 |
| `audit_gitattributes` | Audit existing `.gitattributes` text for CRLF endings, missing `* text=auto`, duplicate rules, and conflicting `eol` settings. | 审计现有 `.gitattributes` 文本中的 CRLF、缺失 `* text=auto`、重复规则与冲突 `eol`。 |
| `audit_editorconfig` | Audit `.editorconfig` text for `root = true`, valid `end_of_line`/`indent_style`, CRLF endings, and unknown values. | 审计 `.editorconfig` 文本中的 `root = true`、合法缩进与换行设置及 CRLF 问题。 |

## CLI Usage / 命令行用法

```bash
python -m src.crlf_gitattr_gen --list-tools

python -m src.crlf_gitattr_gen --tool generate_gitattributes --args '{"stacks": ["python", "node", "windows_scripts"]}'

python -m src.crlf_gitattr_gen --tool generate_editorconfig --args '{"stacks": ["python", "web", "windows_scripts"]}'

python -m src.crlf_gitattr_gen --tool audit_gitattributes --args '{"content": "* text=auto eol=lf\n*.sh text eol=lf\n"}'

python -m src.crlf_gitattr_gen --tool audit_editorconfig --args '{"content": "root = true\n[*]\nend_of_line = lf\ncharset = utf-8\n"}'
```
