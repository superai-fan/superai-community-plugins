# Python Imports vs Requirements Drift QA (`py-unused-deps`)

Python 源码导入与依赖清单对齐审计器 — Pure Python stdlib MCP plugin using `ast.parse` and `sys.stdlib_module_names` to extract third-party imports, normalize common distribution-to-import aliases (e.g. `PIL` -> `pillow`, `yaml` -> `pyyaml`), and flag missing or unused packages against `requirements.txt` or `pyproject.toml`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `extract_third_party_imports` | AST-scan Python source modules and separate stdlib/local imports from third-party packages. | 通过 AST 扫描源码，分离标准库/本地模块与第三方依赖导入。 |
| `parse_requirements_manifest` | Parse `requirements.txt` or `pyproject.toml` dependency lists into normalized package names. | 解析 `requirements.txt` 或 `pyproject.toml` 中的依赖包列表。 |
| `audit_dependency_drift` | Diff imported third-party packages against declared manifests flagging missing and unused deps. | 比对代码导入与清单声明，识别缺失依赖与冗余未用依赖。 |
| `render_dep_audit_report` | Render a Markdown dependency-drift audit report with pass/fail status. | 生成含通过状态与修复建议的 Markdown 依赖对齐报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.py_unused_deps --list-tools
python -m src.py_unused_deps --tool audit_dependency_drift --args '{"modules":{"app.py":"import yaml\n"},"requirements_text":"pyyaml>=6.0\nclick>=8.0\n"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `ast`, `json`, `re`, `sys`, `typing`).
- Strictly parses text via `ast.parse`; zero network, filesystem, or subprocess access.
