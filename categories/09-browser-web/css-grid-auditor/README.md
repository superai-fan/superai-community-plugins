# CSS Grid Layout Auditor / CSS 网格布局审计器

Pure-Python 3.12 stdlib CSS Grid parser, `grid-template-areas` validator, overlap detector, and scaffold generator.
纯 Python 3.12 标准库 CSS Grid 布局解析、区域矩形性校验、重叠检测与模板生成插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **`grid-template-areas` Rectangularity Verification**: Checks equal row column counts and confirms every named area forms a valid connected rectangle without L-shapes or splits.
  **命名区域矩形性校验**：检查各行轨道数一致性并验证每个命名区域均为合法矩形。
- **Track & `minmax()` Auditing**: Flags inverted `minmax(min, max)` bounds, fixed-px overflow risks, `auto-fit`/`auto-fill` pitfalls, and missing `gap` spacing.
  **轨道与 `minmax()` 审计**：识别倒置 `minmax()` 边界、固定像素溢出风险与 `auto-fit` 常见陷阱。
- **Cell Overlap Detection**: Computes explicit `grid-column`/`grid-row` placement rectangles and pinpoints unintended overlaps.
  **显式单元重叠检测**：计算 `grid-column`/`grid-row` 占位矩形并定位重叠冲突。
- **Grid Scaffold Generation**: Emits clean CSS Grid rules from named area rows, tracks, and gaps.
  **网格脚手架生成**：根据区域矩阵、轨道定义与间距生成规范 CSS Grid 代码。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_grid_areas` | Validate `grid-template-areas` strings for row length and rectangular named regions. |
| `audit_grid_css` | Audit CSS Grid rules for areas, tracks, `minmax()`, and placement traps. |
| `detect_grid_overlaps` | Detect overlapping explicit `grid-column`/`grid-row` placements. |
| `parse_grid_tracks` | Inspect `grid-template-columns`/`rows` track definitions and units. |
| `generate_grid_scaffold` | Generate clean CSS Grid declarations from area matrix and track specs. |

## CLI Usage / 命令行用法

```bash
python -m src.css_grid_auditor --list-tools
python -m src.css_grid_auditor --tool validate_grid_areas --args '{"rows": ["head head", "nav main"]}'
```

## Python API Example / Python 调用示例

```python
from src.css_grid_auditor import handle_tool

out = handle_tool("validate_grid_areas", {"rows": ["a a", "b c"]})
print(out["ok"], out["result"]["valid"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
