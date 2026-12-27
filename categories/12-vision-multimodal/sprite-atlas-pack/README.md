# Sprite Atlas 2D Packer / 2D 精灵图集打包与坐标映射工具

Pure-Python 3.12 stdlib 2D rectangle and sprite atlas packer with Shelf and MaxRects-lite algorithms, UV/CSS exports, and accessible SVG previews.
纯 Python 3.12 标准库 2D 矩形与精灵图集装箱插件，内置 Shelf / MaxRects-lite 算法、UV/CSS 导出与预览 SVG。

- Homepage: <https://superai.fan/plugins/sprite-atlas-pack>
- License: MIT

## Features / 核心功能

- **Shelf & MaxRects-lite Packing**: Pack icons/tiles with optional 90-degree rotation, padding, bleed extrusion, and power-of-two sheet sizing.
  **双算法装箱**：支持 Shelf 与 MaxRects-lite 装箱、90 度旋转、内边距/外扩防渗色及 2 的幂次画布尺寸。
- **Utilization Benchmarking**: Compare algorithms side by side on utilization and waste ratio.
  **利用率对比**：对比不同装箱算法的空间利用率与浪费比例。
- **CSS & JSON UV Exports**: Generate `.sprite-<name>` CSS rules and TexturePacker-style JSON frames with normalized UV coordinates.
  **CSS 与 JSON UV 导出**：输出 CSS 雪碧图样式与带归一化 UV 坐标的 JSON 映射表。
- **Accessible Preview SVG**: Emit dark/light SVG sheet previews with bleed halos, labels, and `<title>` tooltips.
  **无障碍预览图**：输出带边距高亮、标签与提示框的明暗主题 SVG 预览。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `pack_atlas` | Pack sprites using `shelf` or `maxrects` with padding, extrusion, and rotation options. |
| `compare_algorithms` | Benchmark `shelf` vs `maxrects` and select the higher-utilization layout. |
| `export_css_map` | Generate CSS sprite sheet rules for packed coordinates. |
| `export_json_map` | Generate JSON coordinate and normalized UV map for engines/UI tools. |
| `render_preview_svg` | Render an accessible dark/light SVG preview of the packed atlas. |

## CLI Usage / 命令行用法

```bash
python -m src.sprite_atlas_pack --list-tools
python -m src.sprite_atlas_pack --tool pack_atlas --args '{"sprites":[{"id":"home","width":32,"height":32},{"id":"bell","width":24,"height":24}]}'
```

## Python API Example / Python 调用示例

```python
from src.sprite_atlas_pack import handle_tool

out = handle_tool("compare_algorithms", {
    "sprites": [
        {"id": "hero", "width": 64, "height": 96},
        {"id": "coin", "width": 24, "height": 24},
        {"id": "banner", "width": 120, "height": 32},
    ]
})
print(out["ok"], out["result"]["winner"], out["result"]["best_utilization"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
