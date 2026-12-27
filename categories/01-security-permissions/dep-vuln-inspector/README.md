# Dependency Vulnerability Inspector / 离线依赖安全检查器

Pure-Python 3.12 stdlib offline dependency auditor for Python and JavaScript manifests.
纯 Python 3.12 标准库离线依赖安全检查插件，面向 Python 与 JavaScript 供应链防护。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Pinning Checks**: Detects unpinned dependencies, open ranges (`>=`, `^`, `~`, `*`), and direct VCS/URL sources.
  **版本锁定检查**：识别未锁定版本、宽泛范围与直接 URL/VCS 来源。
- **Typosquatting Detection**: Uses Levenshtein edit distance against curated popular PyPI and npm package names.
  **仿冒包检测**：使用 Levenshtein 编辑距离比对常见 PyPI / npm 包名。
- **Offline Advisory Matching**: Compares parsed SemVer/PEP 440 version tuples against built-in historical advisories with zero network calls.
  **离线通告匹配**：零联网比对内置历史安全通告并给出修复版本建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_requirements` | Audit `requirements.txt` content offline. |
| `audit_pyproject` | Audit `pyproject.toml` content via stdlib `tomllib`. |
| `audit_package_json` | Audit `package.json` dependencies offline. |
| `check_typosquat` | Run Levenshtein typosquat detection on a list of package names. |

## CLI Usage / 命令行用法

```bash
python -m src.dep_vuln_inspector --list-tools
python -m src.dep_vuln_inspector --tool check_typosquat --args '{"packages": ["reqeusts"], "ecosystem": "pypi"}'
```

## Python API Example / Python 调用示例

```python
from src.dep_vuln_inspector import handle_tool

out = handle_tool("audit_requirements", {"content": "flask==3.0.0\n"})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
