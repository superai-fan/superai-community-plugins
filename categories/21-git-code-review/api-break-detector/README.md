# Python Public API Breaking-Change Detector (`api-break-detector`)

Python 公共 API 破坏性变更检测器 — Pure Python stdlib MCP plugin using `ast.parse` only to extract public API surfaces from two Python module snapshots, detect breaking vs compatible changes, recommend a SemVer bump, and render a Markdown compatibility report.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_public_api` | Extract public functions, classes, methods, signatures, defaults, and annotations (honoring `__all__`). | 提取模块的公共函数、类、方法、签名、默认值与类型注解（支持 `__all__`）。 |
| `compare_api_snapshots` | Compare old and new module source to classify breaking, minor, and patch API changes. | 对比前后源码快照，区分破坏性变更、向后兼容新增与内部变更。 |
| `recommend_semver_bump` | Derive the recommended SemVer bump (`major`/`minor`/`patch`/`none`) and migration notes. | 推导建议的 SemVer 版本号升级级别并生成迁移说明摘要。 |
| `render_api_diff_report` | Render a Markdown API compatibility report with grouped findings and migration guidance. | 生成结构化的 Markdown API 兼容性评审报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.api_break_detector --list-tools
python -m src.api_break_detector --tool compare_api_snapshots --args '{"old_source":"def foo(a: int) -> str:\n    return str(a)\n","new_source":"def foo(a: int, b: int) -> str:\n    return str(a + b)\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `typing`).
- Strictly parses text via `ast.parse`; never imports or runs analyzed code.
