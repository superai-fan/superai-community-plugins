# Pixel Game Forge / 像素游戏与精灵工坊

Pure Python 3.12 stdlib plugin for generating procedural 2D pixel-art sprites, mini-tilemaps, crisp-edges inline SVG exports, and retro game loop architecture specs.

纯 Python 3.12 标准库插件，用于程序化生成 2D 像素精灵、迷你瓦片地图、锐利边缘内联 SVG 以及复古游戏循环设计规范。

## Features / 核心特性

- **Symmetrical Sprites**: Seeded sprite generation with horizontal, vertical, or quad symmetry, palette ramps, and automatic outline pass.
- **Mini-Tilemaps**: Procedural `dungeon`, `island`, and `maze` tilemaps with ASCII preview and palette legend.
- **Inline Crisp SVG**: Exports standalone `shape-rendering="crispEdges"` SVG without any external dependencies.
- **Game Loop Spec Builder**: Outputs fixed-timestep FPS config, state transitions, input bindings, and collision layers.

## Tool Specs (MCP / DSH / SuperAI)

| Tool Name | Description |
| --- | --- |
| `generate_sprite` | Generate a procedural pixel sprite with ASCII preview and crisp-edges SVG. |
| `generate_tilemap` | Generate a procedural mini-tilemap (`dungeon`, `island`, `maze`) with ASCII and SVG. |
| `build_game_loop_spec` | Build a retro fixed-timestep game loop specification JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.pixel_game_forge --list-tools
python -m src.pixel_game_forge --tool generate_sprite --args '{"size":8,"seed":42}'
```

## Links & License

- Homepage: https://superai.fan/plugins/pixel-game-forge
- Community: https://github.com/superai-fan
- License: MIT
