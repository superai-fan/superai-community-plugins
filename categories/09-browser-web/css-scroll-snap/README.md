# CSS Scroll-Snap & Sticky Auditor (`superai-css-scroll-snap`)

Offline CSS Scroll-Snap, `position: sticky`, and `overscroll-behavior` ergonomics linter.
离线审计 CSS Scroll-Snap、`position: sticky` 与 `overscroll-behavior` 的滚动交互陷阱与修复建议。

## Features / 核心功能

- Extract `scroll-snap-type`, `scroll-snap-align`, `scroll-snap-stop`, `scroll-padding-*`, `position: sticky`, and `overscroll-behavior` declarations.
- Flag `mandatory` scroll-snap traps without `scroll-padding-*`, missing `scroll-snap-align` children, and `scroll-snap-type` containers lacking overflow scrolling.
- Audit `position: sticky` rules missing offset edges (`top`/`bottom`/`left`/`right`) and potential `overflow: hidden` traps.
- Spot modal/drawer scroll containers lacking `overscroll-behavior: contain` and deprecated `-webkit-overflow-scrolling` notices.
- Produce a combined scroll-UX score and concrete CSS fix patches.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_scroll_rules` | Extract CSS rules controlling scroll-snap, sticky positioning, scroll padding, and overscroll. |
| `audit_scroll_snap` | Validate `scroll-snap-type` containers, snap children, overflow coupling, and `scroll-padding`. |
| `audit_sticky_traps` | Detect `position: sticky` missing inset offsets and stylesheets with `overflow: hidden` hazards. |
| `audit_overscroll_behavior` | Check nested/modal containers for `overscroll-behavior: contain` and scroll-lock risks. |
| `scroll_snap_summary` | Combine scroll-snap, sticky, and overscroll audits into a single ergonomics report and score. |

## CLI Usage / 命令行用法

```bash
python -m src.css_scroll_snap --list-tools
python -m src.css_scroll_snap --tool audit_scroll_snap --args '{"css": ".carousel { scroll-snap-type: x mandatory; overflow-x: auto; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = ".nav { position: sticky; top: 0; } .carousel { scroll-snap-type: x mandatory; overflow-x: auto; } .slide { scroll-snap-align: start; }"
res = handle_tool("scroll_snap_summary", {"css": css})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
