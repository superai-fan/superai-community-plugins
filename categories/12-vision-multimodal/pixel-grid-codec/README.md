# Pixel Grid & Sprite Codec / 像素网格与精灵编解码工坊

Pure-Python 3.12 stdlib pixel-art and bitmap grid encoder/decoder with SVG sprite rendering, transforms, RLE compression, histograms, and CSS `box-shadow` export.
纯 Python 3.12 标准库像素画与位图网格编解码插件，支持 SVG 渲染、几何变换、RLE 压缩、颜色直方图与 CSS `box-shadow` 导出。

- Homepage: <https://superai.fan/plugins/pixel-grid-codec>
- License: MIT

## Features / 核心功能

- **SVG Sprite Rendering**: Converts ASCII/symbol pixel grids with a color palette into crisp SVG sprites with optional horizontal run-merging to reduce element count.
  **SVG 精灵渲染**：将字符像素网格与调色板转为矢量 SVG，支持水平游程合并减少节点数。
- **Grid Transforms**: Supports `mirror_h`, `mirror_v`, `rotate_90`, `rotate_180`, `rotate_270`, `upscale`, and `crop_trim`.
  **网格变换**：支持水平/垂直镜像、90/180/270 度旋转、整数放大与空白裁边。
- **RLE Compression & Histograms**: Compresses/decompresses rows via run-length encoding and reports color frequency, bounding box, and symmetry flags.
  **RLE 压缩与直方图**：支持行级游程编解码以及颜色频次、包围盒与对称性分析。
- **CSS `box-shadow` Export**: Emits single-element CSS pixel-art snippets.
  **CSS 导出**：生成单元素 CSS `box-shadow` 像素样式。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `render_pixel_svg` | Render an ASCII pixel grid and palette to an accessible crisp SVG sprite. |
| `transform_grid` | Mirror, rotate, upscale, or crop-trim a pixel grid. |
| `rle_codec` | Encode or decode pixel grid rows with run-length encoding. |
| `extract_histogram` | Compute symbol/color frequency, opaque count, bounding box, and symmetry. |
| `export_css_box_shadow` | Export a single-element CSS `box-shadow` pixel-art snippet. |

## CLI Usage / 命令行用法

```bash
python -m src.pixel_grid_codec --list-tools
python -m src.pixel_grid_codec --tool rle_codec --args '{"mode":"encode","rows":["..##..","######"]}'
```

## Python API Example / Python 调用示例

```python
from src.pixel_grid_codec import handle_tool

out = handle_tool("render_pixel_svg", {
    "rows": [".#.#.", "#####", ".###.", "..#.."],
    "palette": {"#": "#ef4444"},
    "pixel_size": 12,
})
print(out["ok"], out["result"]["rect_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
