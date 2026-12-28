# Zero-Dep SVG Path & Attribute Sanitizer (`superai-icon-svg-cleanup`)

Pure Python 3.12 stdlib SVG optimizer and security sanitizer with zero external packages.

纯 Python 3.12 标准库实现的 SVG 冗余属性清理、路径小数压缩与安全净化工具。

## Features / 核心功能

- **Safe XML Sanitization / 安全净化**: Rejects DTD/entity declarations and strips `<script>`, `<foreignObject>`, `on*` event attributes, and editor metadata.
- **Structural Cleanup / 结构瘦身**: Removes empty `<g>` wrappers recursively, drops unused `defs` comments, and strips redundant default attributes (`opacity="1"`, etc.).
- **Precision Rounding / 数值精简**: Rounds floating-point numbers inside `d`, `points`, and geometry attributes cleanly.
- **Batch Optimization / 批量压缩**: Cleans collections of icons and reports total byte savings.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `cleanup_svg` | Sanitize and optimize a single SVG markup string, returning cleaned SVG and savings telemetry. |
| `cleanup_svg_batch` | Optimize a mapping of named SVG icons and summarize cumulative byte reductions. |
| `round_path_data` | Round numeric coordinates in an SVG path `d` string to a chosen decimal precision. |
| `inspect_svg_bloat` | Audit an SVG for editor attributes, empty `<g>` nodes, comments, missing viewBox, and unsafe elements. |

## CLI Usage / 命令行用法

```bash
python -m src.icon_svg_cleanup --list-tools

python -m src.icon_svg_cleanup --tool round_path_data --args '{"d": "M 1.23456 2.78901 L 10.0000 20.5000", "precision": 2}'

python -m src.icon_svg_cleanup --tool cleanup_svg --args '{"svg": "<svg viewBox=\"0 0 24 24\"><metadata>x</metadata><g></g><path d=\"M1.234 2.567 L10.000 12.000\" opacity=\"1\"/></svg>"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
