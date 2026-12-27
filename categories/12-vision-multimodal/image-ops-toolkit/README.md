# Image Ops Toolkit / 图像操作工具箱

Pure-Python 3.12 standard-library toolkit for inspecting BMP/PPM/PNG image headers, processing uncompressed 24-bit BMP and binary P6 PPM images, and generating clean SVG status badges.

纯 Python 3.12 标准库实现的轻量图像工具箱：支持 BMP/PPM/PNG 文件头检测、未压缩 24 位 BMP 与 P6 PPM 像素级处理，以及矢量 SVG 徽章导出。

## Features / 核心特性

- **Header Inspection (`inspect_image`)**: Parses BMP, PPM (P3/P6), and PNG (IHDR + chunk summary + CRC verification) metadata with zero external dependencies.
- **Pixel Processing (`process_image`)**: Supports `crop`, `resize` (nearest-neighbor), `grayscale`, `invert`, `brightness`, and diagonal tiled `watermark` overlay on uncompressed BMP/PPM files.
- **SVG Badge Export (`export_svg_badge`)**: Generates standalone vector SVG metadata/label badges.
- **Zero Dependencies**: Built strictly with `struct`, `zlib`, `pathlib`, `json`, and `html`.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `inspect_image` | Inspect BMP, PPM, or PNG dimensions, bit depth, format, and metadata. |
| `process_image` | Run a sequence of pixel operations on an uncompressed BMP/PPM image and save to an output path. |
| `export_svg_badge` | Render a standalone SVG badge summarizing label, value, and color. |

## CLI Usage / 命令行用法

```bash
python src/image_ops_toolkit.py --list-tools
python src/image_ops_toolkit.py --tool inspect_image --args '{"path": "sample.png"}'
python src/image_ops_toolkit.py --tool export_svg_badge --args '{"label": "format", "value": "PNG 64x64"}'
```

## Python API Example / Python 调用示例

```python
from image_ops_toolkit import handle_tool

res = handle_tool("export_svg_badge", {"label": "status", "value": "ok", "color": "#2f855a"})
assert res["ok"]
print(res["result"]["svg"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
