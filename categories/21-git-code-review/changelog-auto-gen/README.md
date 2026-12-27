# Changelog Auto Generator / 变更日志自动生成器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-changelog-auto-gen`
- **Category**: `Git 与代码评审`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/changelog-auto-gen](https://superai.fan/plugins/changelog-auto-gen)

## Overview / 概述

**Changelog Auto Generator** parses Conventional Commits, computes the next Semantic Version (`major`, `minor`, `patch`, or `none`), and generates Keep-a-Changelog Markdown plus release notes grouped by breaking changes, features, fixes, performance improvements, and documentation updates.

**变更日志自动生成器**是一款纯 Python 3.12 标准库实现的 Conventional Commits 解析、语义化版本号递增计算与 Keep-a-Changelog Markdown 生成工具，可自动按破坏性变更、新特性、修复、性能优化与文档等分类输出发布说明。

## Features / 核心功能

- Full Conventional Commits header parsing (`type(scope)!: subject`), breaking footers (`BREAKING CHANGE:`), and issue reference extraction (`#123`).
- SemVer bump calculator supporting both standard `1.x+` rules and `0.x` pre-1.0 compatibility mode.
- Keep-a-Changelog Markdown generator with grouped sections and concise release-notes summary.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `parse_conventional_commits` | Parse commit records or raw lines into structured Conventional Commit objects. |
| `calculate_semver_bump` | Calculate recommended SemVer bump and next version string from commits. |
| `generate_changelog` | Render Keep-a-Changelog Markdown and release-notes summary grouped by type. |

## CLI Usage / 命令行用法

```bash
python src/changelog_auto_gen.py --list-tools
python src/changelog_auto_gen.py --tool calculate_semver_bump --args '{"current_version":"1.2.3","commits":["feat(ui): add dark toggle"]}'
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
