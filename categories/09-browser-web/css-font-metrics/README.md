# CSS Font Metrics & CLS Adjuster (`superai-css-font-metrics`)

Offline typography metric calculator, fallback-font CLS adjuster, and readability auditor.
离线计算回退字体 CLS 度量校准参数（`size-adjust` / `*-override`）并审计 CSS 排版可读性。

## Features / 核心功能

- Compute `size-adjust`, `ascent-override`, `descent-override`, and `line-gap-override` from web-font vs fallback-font metrics (units-per-em, ascent, descent, line-gap, x-height or average char width).
- Generate ready-to-use `@font-face` fallback rules that minimize font-swap Cumulative Layout Shift (CLS).
- Audit CSS body typography for tight/loose `line-height`, wide `max-width` line measure (`ch`), and tiny `font-size`.
- Estimate swap line-box height delta before and after applying metric overrides.
- Include built-in reference metrics for common system fallbacks (`Arial`, `Helvetica`, `Georgia`, `Times New Roman`).

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `compute_font_overrides` | Calculate `size-adjust`, `ascent-override`, `descent-override`, and `line-gap-override` for a web/fallback font pair. |
| `generate_fallback_face` | Emit a complete `@font-face` CSS fallback rule aligned to a target web font's metrics. |
| `estimate_swap_cls_delta` | Compare unadjusted vs adjusted fallback line-box height and horizontal advance deltas. |
| `audit_typography_readability` | Audit CSS `font-size`, `line-height`, and `max-width` measure (`ch`) against readability guidelines. |
| `list_fallback_baselines` | Return built-in system fallback font metric baselines for offline calibration. |

## CLI Usage / 命令行用法

```bash
python -m src.css_font_metrics --list-tools
python -m src.css_font_metrics --tool compute_font_overrides --args '{"webfont": {"units_per_em": 2048, "ascent": 1984, "descent": -494, "line_gap": 0, "avg_width": 980}, "fallback": "arial"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

wf = {"units_per_em": 2048, "ascent": 1984, "descent": -494, "line_gap": 0, "avg_width": 980}
res = handle_tool("generate_fallback_face", {"family": "Inter Fallback", "webfont": wf, "fallback": "arial"})
assert res["ok"] is True
print(res["result"]["css"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
