# Cross-OS Shell Variable Expansion Auditor (`win-env-var-lint`)

跨平台环境变量展开语法冲突审计器 — pure Python 3.12 stdlib MCP plugin for cross-OS variable expansion auditing.

## Overview / 简介

`win-env-var-lint` statically audits build scripts and config text offline for OS-specific environment variable syntax traps: Windows batch `%VAR%`, POSIX `$VAR`, braced `${VAR}`, defaulted `${VAR:-fallback}`, and unset-guarded `${VAR:?msg}`. It catches mixed syntax styles in the same file, unquoted POSIX expansions, malformed unbalanced braces, and missing fallback defaults, and converts expressions cleanly between POSIX and Windows batch notations.

本插件纯离线运行（零执行、零子进程），静态审计构建脚本与配置文本中的跨平台环境变量展开陷阱（`%VAR%`、`$VAR`、`${VAR}`、`${VAR:-fallback}`、`${VAR:?msg}`），检测混合语法、未加引号展开、未闭合花括号与缺失默认值保护，并支持在 POSIX 与批处理风格间转换。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_var_expansions` | Scan text for mixed `%VAR%`/`$VAR` styles, unquoted vars, unbalanced `${`, and unset-var risks. | 扫描文本中的混合展开风格、未加引号变量、未闭合 `${` 与未设值风险。 |
| `extract_referenced_vars` | Extract deduplicated variable names grouped by expansion syntax style. | 提取按展开语法风格分组的去重变量名集合。 |
| `convert_var_syntax` | Convert variable expansions inside text between `posix_braced`, `posix_default`, and `win_percent`. | 在 `posix_braced`、`posix_default` 与 `win_percent` 三种变量展开风格间转换。 |
| `check_declared_vars` | Compare referenced variable names against a declared allowlist to flag undeclared references. | 对比引用变量与已声明白名单，识别未声明引用。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_env_var_lint --list-tools

python -m src.win_env_var_lint --tool audit_var_expansions --args '{"content": "echo %APP_ROOT% $BUILD_OUT\n"}'

python -m src.win_env_var_lint --tool extract_referenced_vars --args '{"content": "echo ${APP_MODE:-dev} %LOG_DIR%\n"}'

python -m src.win_env_var_lint --tool convert_var_syntax --args '{"content": "echo %APP_ROOT%/bin\n", "target_style": "posix_braced"}'

python -m src.win_env_var_lint --tool check_declared_vars --args '{"content": "echo ${APP_MODE} ${MISSING_VAR}\n", "declared": ["APP_MODE"]}'
```
