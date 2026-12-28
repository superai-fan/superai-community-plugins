# Cross-OS Dotenv Template & Schema Auditor (`win-env-dotenv-qa`)

跨平台环境变量模板与规范审计器 — pure Python 3.12 stdlib MCP plugin for WSL / Windows dotenv template hygiene.

## Overview / 简介

`win-env-dotenv-qa` audits `env.example` and `env.template` text offline with zero filesystem reads or writes. It flags UTF-8 BOM markers, CRLF line endings, duplicate or lowercase keys, unquoted spaces, mismatched quotes, suspiciously real-looking secret values inside templates, missing documentation comments, and schema drift across environments, and outputs clean normalized LF templates.

本插件纯离线运行（零文件读写、零子进程），审计 `env.example` 与 `env.template` 模板文本中的 UTF-8 BOM、CRLF 换行、重复键、大小写不规范、未加引号空格、引号不匹配、疑似真实凭据值、缺失说明注释及跨环境键漂移，并输出 LF 规范化模板。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_env_template` | Audit template text for BOM, CRLF, duplicate keys, invalid names, quoting errors, missing comments, and risky placeholder values. | 审计模板文本中的 BOM、CRLF、重复键、非法键名、引号错误、缺失注释及风险占位符。 |
| `compare_template_parity` | Diff two env template texts (e.g., `env.example` vs `env.template.prod`) for missing, extra, and type-drifted keys. | 比对两份环境模板（如 `env.example` 与 `env.template.prod`）的缺失键、多余键与值类型漂移。 |
| `validate_against_schema` | Validate parsed template entries against a required-key/type/pattern schema spec. | 按必填键、类型与正则规则校验解析后的模板条目。 |
| `normalize_env_template` | Strip BOM/CRLF, deduplicate keys, sort or preserve sections, and emit a clean LF `env.template`. | 去除 BOM/CRLF、去重键并输出干净的 LF 规范化 `env.template`。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_env_dotenv_qa --list-tools

python -m src.win_env_dotenv_qa --tool audit_env_template --args '{"content": "# App port\nAPP_PORT=3000\n# API token placeholder\nAPI_TOKEN=<your_token_here>\n"}'

python -m src.win_env_dotenv_qa --tool compare_template_parity --args '{"base_content": "APP_PORT=3000\nLOG_LEVEL=info\n", "target_content": "APP_PORT=3000\nEXTRA_FLAG=true\n"}'

python -m src.win_env_dotenv_qa --tool validate_against_schema --args '{"content": "APP_PORT=3000\n", "schema": {"APP_PORT": {"required": true, "type": "int"}}}'

python -m src.win_env_dotenv_qa --tool normalize_env_template --args '{"content": "\ufeff# Port\r\nAPP_PORT=3000\r\nAPP_PORT=3001\r\n"}'
```
