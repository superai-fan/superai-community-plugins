# CSS Animation Perf Auditor / CSS 动画与合成性能审计器

Pure-Python 3.12 stdlib CSS `@keyframes` and `transition` GPU-compositing performance linter.
纯 Python 3.12 标准库 CSS `@keyframes` 与 `transition` GPU 合成层性能审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Compositing Tier Classification**: Classifies animated properties into `compositor` (`transform`, `opacity`, `clip-path`), `paint` (`box-shadow`, `background`, `filter`), or `layout` (`width`, `height`, `top`, `left`, `margin`, `padding`).
  **合成层分级**：将动画属性划分为 `compositor`（仅合成）、`paint`（重绘）与 `layout`（重排）。
- **`@keyframes` & `transition` Auditing**: Flags layout-thrashing keyframes, `transition: all`, excessive durations (>1s for UI transitions), heavy `will-change` abuse, and large `blur()` filters.
  **动画与过渡审计**：识别重排关键帧、`transition: all`、过长过渡、`will-change` 滥用及高开销模糊滤镜。
- **Reduced-Motion Accessibility Check**: Verifies `@media (prefers-reduced-motion: reduce)` guards are present when animations exist.
  **减少动效检查**：确保存在动画时提供 `prefers-reduced-motion` 无障碍兜底。
- **Fix Suggestions & Scoring**: Suggests GPU-friendly `transform`/`opacity` alternatives and outputs a 0-100 score.
  **优化建议与评分**：输出 `transform`/`opacity` 替代方案及 0-100 综合评分。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_animations` | Extract `@keyframes`, `transition`, `animation`, and `will-change` declarations from CSS. |
| `classify_animated_property` | Classify a CSS property as `compositor`, `paint`, or `layout` with rewrite advice. |
| `audit_animation_perf` | Audit CSS animations for layout thrashing, `transition: all`, duration, and reduced-motion. |
| `suggest_gpu_rewrites` | Return concrete GPU-friendly `transform`/`opacity` alternatives for flagged props. |
| `generate_reduced_motion_css` | Generate a safe `@media (prefers-reduced-motion: reduce)` CSS fallback block. |

## CLI Usage / 命令行用法

```bash
python -m src.css_anim_perf_qa --list-tools
python -m src.css_anim_perf_qa --tool classify_animated_property --args '{"property": "left"}'
```

## Python API Example / Python 调用示例

```python
from src.css_anim_perf_qa import handle_tool

out = handle_tool("audit_animation_perf", {"css": ".btn { transition: all 0.3s ease; }"})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
