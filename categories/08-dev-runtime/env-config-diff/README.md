# Env Config Diff / 配置与环境变量差异审计

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-env-config-diff`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/env-config-diff](https://superai.fan/plugins/env-config-diff)

## Overview / 概述

**Env Config Diff** is an offline Python 3.12 stdlib configuration comparator for INI, JSON, TOML, and key=value snippets. It highlights missing keys, extra keys, type mismatches, and value drift while automatically redacting secret fields and tokens.

**配置与环境变量差异审计**是一款纯 Python 3.12 标准库离线配置对比工具，支持 INI、JSON、TOML 与键值对（key=value）配置格式，自动检测缺失项、多余项、类型不一致与值漂移，并对敏感字段与令牌自动脱敏。

## Features / 核心功能

- Automatic format detection across JSON, TOML, INI, and key=value files.
- Nested flattening with dot-notation keys for cross-format comparisons.
- Missing, extra, type-mismatch, and value-drift classification.
- Automatic secret masking for credential/token/password keys and known token prefixes.
- Template readiness audit detecting blank values and unresolved placeholders (`<...>`, `CHANGE_ME`, `${VAR}`).

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `diff_configs` | Compare base and target configs with secret masking enabled by default. |
| `parse_config_text` | Parse and flatten a config snippet with optional redaction. |
| `audit_config_template` | Verify a target config has no missing, blank, or placeholder values. |

## CLI Usage / 命令行用法

```bash
python src/env_config_diff.py --list-tools
python src/env_config_diff.py --tool diff_configs --args '{"base_text":"PORT=8080\nMODE=dev","target_text":"PORT=9090\nMODE=prod"}'
```

## Python API Example / Python 调用示例

```python
from src.env_config_diff import handle_tool

res = handle_tool(
    "diff_configs",
    {
        "base_text": '{"port": 8080, "debug": false}',
        "target_text": '{"port": "8080", "debug": true}',
    },
)
print(res["result"]["summary"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
