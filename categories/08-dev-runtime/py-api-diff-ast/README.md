# Python AST API Diff Checker (`py-api-diff-ast`)

Pure-Python AST public-API surface differ and SemVer bump recommender, zero network calls, zero third-party dependencies.

纯 Python AST 公共接口差异分析与语义化版本判定工具，零网络调用，零第三方依赖。

## Features / 功能特性

- **Public Surface Extraction**: Honors `__all__` when defined; otherwise collects non-underscore top-level functions, classes, methods, and constants.
- **Breaking Change Detection**: Flags removed symbols, removed/reordered parameters, newly required parameters, removed defaults, positional-to-keyword-only shifts, and sync/async flips.
- **Compatible Addition Detection**: Tracks newly added functions, classes, methods, and optional parameters.
- **SemVer Bump Verdict**: Classifies changes into `major`, `minor`, or `patch` with optional current-version computation.
- **Markdown Changelog Generator**: Renders a crisp bilingual-friendly release-notes summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `extract_api_surface` | Extract structured public symbols, signatures, classes, and methods from Python source. |
| `diff_api_surfaces` | Compare v1 and v2 Python sources and categorize breaking vs compatible vs internal changes. |
| `recommend_semver_bump` | Compute `major`/`minor`/`patch` verdict and next version string from v1/v2 sources. |
| `check_backward_compat` | Return a concise pass/fail compatibility gate verdict for CI checks. |
| `format_api_changelog` | Render Markdown release notes summarizing API additions, removals, and signature shifts. |

## CLI Usage / 命令行用法

```bash
python -m src.py_api_diff_ast --list-tools
python -m src.py_api_diff_ast --tool recommend_semver_bump --args '{"old_source": "def run(x):\n    return x\n", "new_source": "def run(x, y=1):\n    return x + y\n", "current_version": "1.2.0"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

v1 = "def calc(a, b=1):\n    return a + b\n"
v2 = "def calc(a, *, b):\n    return a + b\n"

res = handle_tool("recommend_semver_bump", {"old_source": v1, "new_source": v2, "current_version": "1.0.0"})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["bump"], res["result"]["next_version"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
