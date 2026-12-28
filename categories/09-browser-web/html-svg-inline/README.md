# HTML Inline SVG Auditor (`superai-html-svg-inline`)

Offline accessibility, ID-collision, and byte-weight auditor for inline `<svg>` elements inside HTML documents.
离线审计 HTML 文档内联 `<svg>` 的无障碍语义、ID 冲突、安全风险与路径体积。

## Features / 核心功能

- Extract every inline `<svg>` block with its byte length, `viewBox`, dimensions, path count, `<defs>` IDs, and nesting depth.
- Flag missing `role="img"`, `aria-hidden="true"`, `<title>`, and broken `aria-labelledby` references.
- Detect duplicate `id` attributes across inline `<svg>` elements and `<defs>` blocks that cause rendering collisions.
- Identify bloated inline `<svg>` payloads, excessive path node counts, and risky embedded tags or event handler attributes.
- Summarize document-wide SVG byte budgets and actionable optimization guidance.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_inline_svgs` | Extract inline `<svg>` blocks with structural metrics, accessibility attributes, and byte sizes. |
| `audit_svg_a11y` | Audit inline `<svg>` accessibility semantics (`role`, `aria-hidden`, `<title>`, `aria-labelledby`). |
| `find_svg_id_collisions` | Detect duplicate `id` attributes across `<defs>`, gradients, clipPaths, and inline SVGs. |
| `audit_svg_weight` | Flag heavy inline SVG payloads, long `d` path strings, high node counts, and embedded unsafe elements. |
| `svg_inline_summary` | Combine accessibility, ID-collision, and byte-weight audits into a single score and report. |

## CLI Usage / 命令行用法

```bash
python -m src.html_svg_inline --list-tools
python -m src.html_svg_inline --tool extract_inline_svgs --args '{"html": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M0 0h24v24H0z\"/></svg>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<svg role="img" aria-labelledby="icon-t"><title id="icon-t">Star</title><path d="M12 2l3 7h7l-6 5 2 7-6-4-6 4 2-7-6-5h7z"/></svg>'
res = handle_tool("svg_inline_summary", {"html": html})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
