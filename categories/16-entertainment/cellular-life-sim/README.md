# Cellular Automata & Reaction-Grid Studio (`cellular-life-sim`)

**元胞自动机与生命游戏仿真工坊** — Zero-dependency pure Python 3.12 MCP plugin for simulating Conway's Game of Life, HighLife, Seeds, Day & Night, Brian's Brain (3-state), and custom `B.../S...` rules with oscillator/still-life period detection and ASCII / zero-CDN SVG rendering.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_automaton` | Run multi-step evolution with period/extinction detection and population history. | 执行多步元胞演化，自动检测灭绝/静物/周期振荡并记录人口曲线。 |
| `load_classic_pattern` | Stamp a classic preset (`glider`, `blinker`, `toad`, `beacon`, `block`, `lwss`, `r_pentomino`) onto a grid. | 将经典图样（滑翔机、闪烁体、蟾蜍等）置入指定尺寸网格。 |
| `list_rules_and_patterns` | List built-in B/S rules, 3-state Brian's Brain, and classic pattern catalog. | 列出内置规则集与经典预设图样目录。 |
| `export_automaton_svg` | Render a cellular automaton frame as crisp standalone zero-CDN SVG. | 将演化帧导出为零外部 CDN 的高清 SVG 网格图。 |

## CLI Usage / 命令行用法

```bash
python -m src.cellular_life_sim --list-tools
python -m src.cellular_life_sim --tool load_classic_pattern --args '{"pattern": "blinker", "width": 7, "height": 7}'
python -m src.cellular_life_sim --tool simulate_automaton --args '{"rule": "life", "steps": 10, "rows": [".....", "..#..", "..#..", "..#..", "....."]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
