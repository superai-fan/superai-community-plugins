# Web Font Budget (`superai-web-font-budget`)

Offline CSS `@font-face` and HTML typography asset budget auditor for SuperAI and MCP workflows.
离线 CSS `@font-face` 与 HTML 字体资源预算审计工具，零网络依赖、纯标准库实现。

## Features / 核心功能

- Parse `@font-face` rules with `font-family`, `font-weight`, `font-style`, `font-display`, `unicode-range`, `size-adjust`, and `src` format lists.
- Audit WOFF2 preference, legacy formats (`eot`, `svg`, `ttf`, `otf`), `font-display` policy, and `unicode-range` subsetting.
- Inspect HTML `<link rel="preload" as="font">` hints for missing `crossorigin`, excessive preload count, non-WOFF2 preloads, and unreferenced assets.
- Score FOIT/FOUT risk and compute typography byte budgets against configurable weight/file limits.
- Generate recommended CSS `@font-face` snippets with `font-display: swap` and WOFF2-first ordering.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_font_faces` | Extract structured `@font-face` rules, formats, weights, and `unicode-range` metadata from CSS. |
| `audit_font_faces` | Flag missing `font-display`, non-WOFF2 sources, unsubsetted families, duplicate rules, and FOIT/FOUT risk. |
| `audit_font_preloads` | Validate HTML font preload hints against declared `@font-face` sources and count limits. |
| `evaluate_font_budget` | Check declared font count, family count, preload count, and asset sizes against a performance budget. |
| `font_budget_summary` | Produce a combined readiness score, risk level, metrics, and prioritized remediation advice. |

## CLI Usage / 命令行用法

```bash
python -m src.web_font_budget --list-tools
python -m src.web_font_budget --tool parse_font_faces --args '{"css": "@font-face { font-family: Inter; src: url(inter.woff2) format(\"woff2\"); font-display: swap; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = """
@font-face {
  font-family: "Inter";
  font-weight: 400;
  font-display: swap;
  src: url("https://cdn.example.com/fonts/inter-400.woff2") format("woff2");
  unicode-range: U+0000-00FF;
}
"""
res = handle_tool("audit_font_faces", {"css": css})
assert res["ok"] is True
print(res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
