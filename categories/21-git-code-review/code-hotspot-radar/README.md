# Code Hotspot Radar / 代码热点雷达

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-code-hotspot-radar`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/code-hotspot-radar](https://superai.fan/plugins/code-hotspot-radar)

## Overview / 概述

**Code Hotspot Radar** combines Git commit churn logs (structured JSON or `--numstat` text) with pure Python `ast` cyclomatic complexity, nesting depth, and function length analysis to rank high-risk refactoring hotspots (`P0`–`P3`).

**代码热点雷达**是一款纯 Python 3.12 标准库分析工具，融合 Git 提交变更日志（结构化 JSON 或 `--numstat` 文本）与 Python AST 圈复杂度、嵌套深度和函数长度指标，自动计算综合风险评分并排定 `P0`–`P3` 重构优先级。

## Features / 核心功能

- Commit churn analyzer computing touch count, additions/deletions, unique authors, and co-change coupling pairs.
- Python AST complexity analyzer reporting per-function cyclomatic complexity, line length, max nesting depth, and parameter count.
- Composite hotspot ranker (`0..100`) with priority tiers (`P0`–`P3`), refactoring recommendations, and Markdown table export.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `analyze_commit_churn` | Parse JSON commits or numstat logs into per-file churn and coupling metrics. |
| `analyze_python_complexity` | Measure Python AST cyclomatic complexity, function length, and nesting depth. |
| `rank_hotspots` | Combine churn and complexity into ranked refactoring priorities and Markdown. |

## CLI Usage / 命令行用法

```bash
python src/code_hotspot_radar.py --list-tools
python src/code_hotspot_radar.py --tool analyze_python_complexity --args '{"sources":{"app.py":"def check(flag):\n    if flag:\n        return 1\n    return 0\n"}}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
