# Python AST Public-API Release Notes Gen (`py-api-changelog`)

Python AST 公共接口变更日志生成器 — Pure Python stdlib MCP plugin using `ast.parse` only to diff two Python package source snapshots and render Keep-a-Changelog-style Markdown API release notes (`Added`, `Changed`, `Deprecated`, `Removed`) with SemVer recommendation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_package_surface` | Extract public functions, classes, methods, and deprecation markers across modules. | 提取跨模块的公共函数、类、方法签名与废弃标记。 |
| `diff_package_apis` | Compare old and new package snapshots into Added/Changed/Deprecated/Removed buckets. | 对比前后包快照并归类为新增、变更、废弃与移除四类。 |
| `generate_api_release_notes` | Render Keep-a-Changelog Markdown API release notes with SemVer bump hint. | 生成带 SemVer 升级建议的 Markdown API 发版说明。 |
| `summarize_migration_risk` | Summarize breaking surface counts and migration checklist items. | 汇总破坏性变更数量与下游迁移检查清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_api_changelog --list-tools
python -m src.py_api_changelog --tool generate_api_release_notes --args '{"old_modules":{"mod.py":"def f(): pass\n"},"new_modules":{"mod.py":"def f(): pass\ndef g(x: int) -> int:\n    return x\n"},"version":"1.1.0"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; zero code execution, filesystem, or network access.
