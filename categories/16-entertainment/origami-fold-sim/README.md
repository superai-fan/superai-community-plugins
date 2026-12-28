# 2D Paper-Fold Crease Pattern & Geometry Lab (`origami-fold-sim`)

**折纸折痕几何与平折校验工坊** — Zero-dependency pure Python 3.12 MCP plugin verifying flat-foldability of origami crease patterns via **Kawasaki's theorem** (alternating sector angles sum to 180°) and **Maekawa's theorem** (`|M - V| = 2`), generating classic crease presets, and exporting standalone zero-CDN mountain/valley SVG diagrams.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `check_vertex_flat_fold` | Verify Kawasaki & Maekawa theorems on a single interior vertex given edge angles and M/V assignments. | 校验单个内顶点的川崎定理与前川定理平折条件。 |
| `audit_crease_pattern` | Audit a full 2D crease pattern (vertices + M/V/B edges) for flat-foldability and boundary integrity. | 全面检查 2D 折痕图的内顶点平折性与边线完整性。 |
| `generate_crease_preset` | Generate a preset crease pattern (`waterbomb`, `preliminary`, `miura_ori`, `pinwheel`). | 生成经典折纸折痕图预设（水雷基、基础方形、三浦折等）。 |
| `export_crease_svg` | Render a crease pattern with Mountain (red solid), Valley (blue dashed), and Boundary lines as zero-CDN SVG. | 导出零外部 CDN 的山线/谷线/边界 SVG 折痕图。 |

## CLI Usage / 命令行用法

```bash
python -m src.origami_fold_sim --list-tools
python -m src.origami_fold_sim --tool generate_crease_preset --args '{"preset": "waterbomb"}'
python -m src.origami_fold_sim --tool generate_crease_preset --args '{"preset": "miura_ori", "cols": 4, "rows": 3}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
