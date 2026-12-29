# Resource Hint & Preload Optimizer / 资源提示与 Preload 优化器

Pure-Python 3.12 stdlib HTML resource-hint auditor and LCP-safe generator.
纯 Python 3.12 标准库 HTML 资源提示审计与 LCP 安全优化插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Hint Extraction**: Parses `preload`, `prefetch`, `preconnect`, `dns-prefetch`, and `modulepreload` `<link>` tags via stdlib `html.parser`.
  **提示标签提取**：基于标准库 `html.parser` 提取全部资源提示标签与属性。
- **Quality & Budget Auditing**: Detects duplicate hints, missing `as` on `preload`, missing `crossorigin` on font preloads, excessive `preconnect` (>4) or `preload` (>5) counts, and unused preloads absent from the document.
  **质量与预算审计**：识别重复提示、缺失 `as`、字体预加载缺失 `crossorigin`、数量过多与未使用提示。
- **LCP-Safe Recommendations**: Suggests optimal `preconnect`, `preload`, and `fetchpriority="high"` tags for critical origins and hero assets.
  **LCP 安全推荐**：为关键源站与首屏关键资源生成推荐预连接与预加载标签。
- **HTML/HTTP Link Output**: Emits clean `<link>` snippets and HTTP `Link` response headers.
  **标签与响应头生成**：输出整洁的 HTML `<link>` 片段及 HTTP `Link` 响应头。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_resource_hints` | Extract all resource hint `<link>` elements from HTML. |
| `audit_resource_hints` | Audit hints for duplicates, missing `as`/`crossorigin`, unused preloads, and over-use. |
| `recommend_lcp_hints` | Recommend `preconnect`/`preload` hints from critical origins and hero assets. |
| `generate_hint_tags` | Render HTML `<link>` tags and HTTP `Link` header from structured hint specs. |
| `compare_hint_sets` | Compare before/after resource hints and report budget/score delta. |

## CLI Usage / 命令行用法

```bash
python -m src.preload_hint_lab --list-tools
python -m src.preload_hint_lab --tool recommend_lcp_hints --args '{"page_url": "https://example.com", "lcp_image": "https://cdn.example.com/hero.webp", "fonts": ["https://cdn.example.com/font.woff2"]}'
```

## Python API Example / Python 调用示例

```python
from src.preload_hint_lab import handle_tool

out = handle_tool("audit_resource_hints", {"html": '<link rel="preload" href="https://cdn.example.com/a.woff2" />'})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
