# CSS Aspect-Ratio & CLS Auditor (`superai-css-aspect-ratio`)

Offline responsive media `aspect-ratio`, intrinsic sizing, and CLS (Cumulative Layout Shift) risk auditor.
离线分析 HTML 媒体标签与 CSS `aspect-ratio` 规则，识别 CLS 布局偏移风险并提供占位框修复建议。

## Features / 核心功能

- Inspect `<img>`, `<video>`, and `<iframe>` elements for explicit `width`/`height` attributes and inline `aspect-ratio` reservation.
- Parse CSS `aspect-ratio` declarations, flag malformed/zero ratios, detect fixed-dimension conflicts without `object-fit`, and flag legacy `padding-top: %` ratio hacks.
- Compute simplified ratios (e.g., `16/9`, `4/3`, `1/1`) and reserved box heights for target viewport widths.
- Suggest concrete CSS/HTML layout-box reservation fixes to eliminate CLS shifts.
- Produce a combined CLS-readiness score and prioritized remediation list.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `audit_html_media_sizing` | Audit HTML `<img>`, `<video>`, and `<iframe>` elements for missing dimensions and CLS risk. |
| `audit_css_aspect_ratios` | Parse and validate CSS `aspect-ratio` rules, `object-fit` usage, and legacy padding-hack patterns. |
| `calculate_ratio_box` | Compute simplified aspect ratio, decimal ratio, and reserved pixel height for given dimensions. |
| `suggest_cls_fixes` | Generate HTML/CSS reservation snippets for media elements and CSS rules flagged for CLS risk. |
| `aspect_ratio_summary` | Combine HTML media and CSS aspect-ratio audits into a single CLS-readiness report. |

## CLI Usage / 命令行用法

```bash
python -m src.css_aspect_ratio --list-tools
python -m src.css_aspect_ratio --tool calculate_ratio_box --args '{"width": 1280, "height": 720, "target_width": 640}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<img src="https://cdn.example.com/hero.webp" alt="Hero">'
css = ".card-media { aspect-ratio: 16 / 9; width: 100%; object-fit: cover; }"
res = handle_tool("aspect_ratio_summary", {"html": html, "css": css})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
