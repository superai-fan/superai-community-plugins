# Pre-commit Gatekeeper / 预提交门禁检查器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-precommit-gatekeeper`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/precommit-gatekeeper](https://superai.fan/plugins/precommit-gatekeeper)

## Overview / 概述

**Pre-commit Gatekeeper** is an offline pure Python 3.12 stdlib gatekeeper for staged Git diffs and file metadata. It blocks oversized files, sensitive filenames, binary extensions, merge conflict markers, trailing whitespace, and synthetic credential-like token patterns, returning a deterministic `pass` or `block` JSON verdict.

**预提交门禁检查器**是一款纯 Python 3.12 标准库实现的离线预提交检查工具，面向暂存区 Diff 与文件元数据检测超大文件、敏感文件名、二进制扩展名、合并冲突标记、行尾空白与模拟密钥特征，并输出结构化 `pass` / `block` JSON 裁决结果。

## Features / 核心功能

- Staged unified diff scanner for conflict markers, trailing whitespace, secret-like token patterns, and sensitive file paths.
- Staged file metadata checker for max file size, disallowed binary extensions, and inline content inspection.
- Combined `evaluate_precommit_gate` verdict with blocker/warning counts, exit code (`0` / `1`), and remediation hints.

## MCP / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `scan_staged_diff` | Scan staged unified diff text for secrets, conflicts, and whitespace issues. |
| `check_staged_files` | Validate staged file list for size limits, binary extensions, and sensitive names. |
| `evaluate_precommit_gate` | Run combined diff + file checks and return `pass`/`block` verdict JSON. |

## CLI Usage / 命令行用法

```bash
python src/precommit_gatekeeper.py --list-tools
python src/precommit_gatekeeper.py --tool evaluate_precommit_gate --args '{"files":[{"path":"src/app.py","size_bytes":512}]}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
