# Runtime Env Doctor / 运行时环境诊断医生

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-runtime-env-doctor`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/runtime-env-doctor](https://superai.fan/plugins/runtime-env-doctor)

## Overview / 概述

**Runtime Env Doctor** is an offline Python 3.12 stdlib diagnostic engine for developer runtime snapshots. It validates tool versions against a compatibility matrix, analyzes PATH ordering for duplicates or missing entries, and checks locale/encoding settings for UTF-8 readiness.

**运行时环境诊断医生**是一款离线运行的纯 Python 3.12 标准库环境体检工具，用于校验运行时版本兼容矩阵、分析 PATH 中的重复/缺失/相对路径条目，并检查区域设置与字符编码是否满足 UTF-8 要求。

## Features / 核心功能

- Version compatibility checks for Python, Node, npm, pip, Git, pytest, Go, and Rust (plus custom constraints).
- Weighted health scoring (`healthy` / `degraded` / `critical`) with targeted remediation advice.
- PATH analyzer detecting duplicate segments, empty segments, relative entries, missing expected tools, and stale paths.
- Locale and encoding audit flagging ASCII/`C`/`POSIX`/legacy codepages.

## MCP / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `diagnose_runtime_snapshot` | Score runtime version health against default or custom compatibility constraints. |
| `analyze_path_order` | Inspect PATH entries for duplicates, empties, relative entries, and missing items. |
| `check_encoding_locale` | Verify UTF-8 readiness of encoding, locale, `LANG`, and timezone settings. |

## CLI Usage / 命令行用法

```bash
python src/runtime_env_doctor.py --list-tools
python src/runtime_env_doctor.py --tool diagnose_runtime_snapshot --args '{"runtimes":{"python":"3.12.4","node":"20.11.0"}}'
python src/runtime_env_doctor.py --tool check_encoding_locale --args '{"snapshot":{"encoding":"utf-8","lang":"C.UTF-8"}}'
```

## Python API Example / Python 调用示例

```python
from src.runtime_env_doctor import handle_tool

report = handle_tool(
    "diagnose_runtime_snapshot",
    {"runtimes": {"python": "3.12.4", "node": "16.20.0", "git": "2.44.0"}},
)
print(report["result"]["overall_status"], report["result"]["health_score"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
