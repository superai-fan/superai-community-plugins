# CSS Media Query Lab / CSS 媒体查询实验室

Pure-Python 3.12 stdlib CSS `@media` query parser, breakpoint auditor, viewport simulator, and conflict detector.
纯 Python 3.12 标准库 CSS `@media` 媒体查询解析、断点审计、视口模拟与冲突检测插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Balanced `@media` Extraction**: Parses CSS media queries, normalizes `px`/`em`/`rem` widths to pixels, and extracts media features (`min-width`, `max-width`, `orientation`, `prefers-color-scheme`, `prefers-reduced-motion`).
  **媒体查询提取**：安全提取平衡括号 `@media` 块，统一换算 `px`/`em`/`rem` 宽度并识别常见媒体特性。
- **Breakpoint Auditing**: Flags mixed mobile-first and desktop-first strategies, duplicate breakpoints, 1px gaps, overlapping width intervals, unit mixing, and missing accessibility media queries.
  **断点健康审计**：识别移动/桌面优先混用、重复断点、1px 间隙、重叠区间、单位混用与无障碍媒体查询缺失。
- **Viewport Matrix Simulation**: Evaluates active `@media` blocks across mobile, phablet, tablet, laptop, desktop, and wide viewports.
  **视口矩阵模拟**：在多终端分辨率与偏好设置下模拟命中的媒体查询块。
- **Conflict Detection & Scaffolding**: Detects selector property conflicts across overlapping breakpoints and generates clean mobile-first scaffolds.
  **冲突检测与脚手架生成**：定位跨断点重叠覆盖的属性冲突并生成移动优先断点模板。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_media_queries` | Extract `@media` blocks, normalized width ranges, and features from CSS. |
| `audit_breakpoints` | Audit breakpoints for strategy mixing, duplicates, gaps, and accessibility features. |
| `simulate_viewports` | Simulate active `@media` queries across a matrix of viewports and preferences. |
| `detect_responsive_conflicts` | Detect selector property overrides across overlapping `@media` blocks. |
| `suggest_breakpoint_scale` | Generate a clean mobile-first `@media` CSS scaffold in `px` or `rem`. |

## CLI Usage / 命令行用法

```bash
python -m src.media_query_lab --list-tools
python -m src.media_query_lab --tool suggest_breakpoint_scale --args '{"unit": "rem"}'
```

## Python API Example / Python 调用示例

```python
from src.media_query_lab import handle_tool

out = handle_tool("audit_breakpoints", {"css": "@media (min-width: 768px) { .grid { display: grid; } }"})
print(out["ok"], out["result"]["strategy"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
