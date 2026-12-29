# Baseline-Grid Vertical Rhythm Calculator (`superai-type-rhythm-grid`)

Pure Python 3.12 stdlib calculator snapping typography sizes, line-heights, and margins to strict `4px` or `8px` baseline grids.

纯 Python 3.12 标准库实现的基线网格与垂直排版韵律计算器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `snap_to_baseline` | Snap a single font size and margins onto a strict `4px` or `8px` baseline grid unit. |
| `build_rhythm_scale` | Generate a complete baseline-snapped typography scale (`caption` through `display`). |
| `audit_rhythm_alignment` | Check whether a list of element metrics aligns strictly to the chosen baseline grid unit. |
| `export_rhythm_css` | Export CSS `:root` tokens, prose rules, and an optional visual debug baseline grid overlay. |

## CLI Usage / 命令行用法

```bash
python -m src.type_rhythm_grid --list-tools

python -m src.type_rhythm_grid --tool build_rhythm_scale --args '{"baseline_px": 8, "body_px": 16}'

python -m src.type_rhythm_grid --tool export_rhythm_css --args '{"baseline_px": 4, "include_debug_grid": true}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
