# L-System & Mathematical Fractal SVG Studio (`fractal-svg-craft`)

**L-系统与分形几何纯 SVG 艺术工坊** — Zero-dependency pure Python 3.12 MCP plugin expanding Lindenmayer L-system grammars (Koch Snowflake, Dragon Curve, Sierpinski Triangle, Hilbert Curve, Fractal Tree, Botanical Plant) into crisp, bounding-box-normalized, zero-CDN standalone SVG artwork.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `render_fractal_preset` | Expand a classic L-system preset and render it to standalone zero-CDN SVG with geometry stats. | 展开内置经典 L-系统预设并渲染零外部 CDN 的 SVG 分形图。 |
| `render_custom_lsystem` | Expand a custom axiom/rules L-system grammar safely and render turtle geometry SVG. | 对自定义公理与产生式规则执行安全展开并导出 SVG。 |
| `expand_lsystem_string` | Inspect step-by-step string growth, symbol distribution, and expansion caps. | 查看 L-系统字符串逐步展开结果与符号分布统计。 |
| `list_fractal_presets` | List all built-in fractal presets with default angles, axioms, rules, and Hausdorff dimensions. | 列出内置分形预设、角度、规则与参考分形维数。 |

## CLI Usage / 命令行用法

```bash
python -m src.fractal_svg_craft --list-tools
python -m src.fractal_svg_craft --tool render_fractal_preset --args '{"preset": "koch_snowflake", "iterations": 2}'
python -m src.fractal_svg_craft --tool expand_lsystem_string --args '{"axiom": "F", "rules": {"F": "F+F-F"}, "iterations": 2}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
