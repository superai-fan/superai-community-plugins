# CSS Modern Feature & Fallback Linter (`superai-css-subgrid-lint`)

Offline modern CSS feature-compatibility and `@supports` progressive-enhancement linter.
离线检测现代 CSS 特性（`subgrid`、`:has()`、容器查询、`@layer`、`dvh`/`svh`、`oklch`）并审计 `@supports` 渐进增强回退。

## Features / 核心功能

- Detect usage of `subgrid`, `:has()`, `@container` / `container-type`, `@layer`, `dvh`/`svh`/`lvh`, `oklch()`/`color-mix()`, `text-wrap: balance`, and `@starting-style`.
- Check whether high-risk modern features are guarded by `@supports (...)` blocks or paired with baseline fallback declarations.
- Estimate progressive-enhancement coverage ratio and flag unguarded modern rules.
- Suggest concrete `@supports` wrapper templates and baseline fallbacks for each detected feature.
- Produce a compatibility readiness summary across configurable target browser tiers (`modern`, `conservative`).

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `detect_modern_features` | Scan CSS and report detected modern CSS features with line counts and `@supports` context. |
| `audit_supports_coverage` | Check whether modern CSS features are guarded by `@supports` or paired with baseline fallbacks. |
| `suggest_fallbacks` | Generate `@supports` and fallback CSS snippets for unguarded modern features. |
| `list_feature_catalog` | Return the built-in modern CSS feature catalog with baseline status and fallback guidance. |
| `subgrid_lint_summary` | Combine feature detection, `@supports` coverage, and fallback recommendations into one report. |

## CLI Usage / 命令行用法

```bash
python -m src.css_subgrid_lint --list-tools
python -m src.css_subgrid_lint --tool detect_modern_features --args '{"css": ".card { grid-template-columns: subgrid; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = ".grid { display: grid; } .child { grid-template-columns: subgrid; } .hero { height: 100dvh; }"
res = handle_tool("subgrid_lint_summary", {"css": css, "target": "conservative"})
assert res["ok"] is True
print(res["result"]["coverage_ratio"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
