# HTML Image Perf & CLS Auditor / HTML 图片性能与 CLS 审计器

Pure-Python 3.12 stdlib HTML `<img>`, `<picture>`, and `<source>` performance and CLS auditor.
纯 Python 3.12 标准库 HTML `<img>`、`<picture>` 与 `<source>` 性能及 CLS 审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **CLS & Dimension Checks**: Flags images missing explicit `width` and `height` attributes that cause layout shifts.
  **CLS 与尺寸校验**：检测缺失显式 `width`/`height` 导致的布局偏移风险。
- **Hero LCP Anti-Pattern Detection**: Catches above-the-fold/hero images mistakenly marked `loading="lazy"` and recommends `fetchpriority="high"`.
  **首屏 LCP 反模式识别**：发现误设 `loading="lazy"` 的首屏主图并建议补充 `fetchpriority="high"`。
- **Responsive & Modern Formats**: Audits `srcset`/`sizes` pairing, `decoding="async"`, `alt` coverage, and modern AVIF/WebP adoption.
  **响应式与现代格式**：审计 `srcset`/`sizes` 配对、`decoding="async"`、`alt` 覆盖率及 AVIF/WebP 占比。
- **Optimized Tag Generator**: Emits clean, CLS-safe `<img>` markup tailored for hero or below-the-fold placement.
  **优化标签生成**：按首屏或非首屏场景生成规范的 `<img>` 标签。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_image_elements` | Extract `<img>` and `<picture>`/`<source>` elements from raw HTML. |
| `audit_image_perf` | Audit images for CLS dimensions, hero lazy-loading, `srcset`, `decoding`, and `alt`. |
| `check_modern_formats` | Measure modern image format (AVIF/WebP/SVG) coverage vs legacy PNG/JPEG/GIF. |
| `generate_optimized_img` | Render a CLS-safe, performance-tuned HTML `<img>` element. |
| `summarize_image_metrics` | Return compact coverage ratios for dimensions, lazy-loading, srcset, and alt. |

## CLI Usage / 命令行用法

```bash
python -m src.html_img_perf_qa --list-tools
python -m src.html_img_perf_qa --tool audit_image_perf --args '{"html": "<img src=\"/hero.jpg\" loading=\"lazy\" />"}'
```

## Python API Example / Python 调用示例

```python
from src.html_img_perf_qa import handle_tool

out = handle_tool("audit_image_perf", {"html": '<img src="https://cdn.example.com/h.webp" width="1200" height="630" alt="Hero" fetchpriority="high" />'})
print(out["ok"], out["result"]["grade"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
